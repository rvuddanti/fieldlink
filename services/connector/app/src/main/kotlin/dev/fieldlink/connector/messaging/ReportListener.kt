package dev.fieldlink.connector.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import dev.fieldlink.connector.application.ReportQueued
import dev.fieldlink.connector.application.TicketingService
import dev.fieldlink.connector.config.Topology
import dev.fieldlink.connector.core.IntegrationFailure
import org.slf4j.LoggerFactory
import org.springframework.amqp.AmqpRejectAndDontRequeueException
import org.springframework.amqp.core.Message
import org.springframework.amqp.rabbit.annotation.RabbitListener
import org.springframework.stereotype.Component

/**
 * Consumes ReportQueued messages. Retries happen inside the service (RetryPolicy); a message
 * that still fails, or cannot be read, is rejected without requeue and lands in the DLQ.
 */
@Component
class ReportListener(private val service: TicketingService, private val mapper: ObjectMapper) {
    private val log = LoggerFactory.getLogger(javaClass)

    @RabbitListener(queues = [Topology.QUEUE])
    fun onMessage(message: Message) {
        val report = try {
            mapper.readValue(message.body, ReportQueued::class.java)
        } catch (e: Exception) {
            log.error("unreadable message {}: {}", message.messageProperties.messageId, e.message)
            throw AmqpRejectAndDontRequeueException("unreadable message", e)
        }
        if (report.schema != ReportQueued.SCHEMA_V1) {
            throw AmqpRejectAndDontRequeueException("unsupported schema ${report.schema}")
        }
        try {
            val outcome = service.process(report)
            log.info("report {} -> {}", report.reportId, outcome)
        } catch (failure: IntegrationFailure) {
            log.error("report {} dead-lettered: {}", report.reportId, failure.message)
            throw AmqpRejectAndDontRequeueException("ticketing failed for ${report.reportId}", failure)
        }
    }
}
