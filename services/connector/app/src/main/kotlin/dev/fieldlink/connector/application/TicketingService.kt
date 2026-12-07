package dev.fieldlink.connector.application

import dev.fieldlink.connector.core.IdempotentTicketWriter
import dev.fieldlink.connector.core.IntegrationFailure
import dev.fieldlink.connector.core.RetryPolicy
import org.slf4j.LoggerFactory

enum class Outcome { CREATED, LINKED_EXISTING, ALREADY_TICKETED, UNKNOWN_REPORT }

/**
 * Turns one queued report into one ticket and records the result in the ingest API.
 * Safe to run twice for the same report (queue redelivery): it checks the report's status
 * and the ticketing system before creating anything.
 */
class TicketingService(
    private val ingest: IngestPort,
    private val writer: IdempotentTicketWriter,
    private val retry: RetryPolicy,
) {
    private val log = LoggerFactory.getLogger(javaClass)

    fun process(report: ReportQueued): Outcome {
        try {
            val status = retry.execute("ingest.status") { ingest.status(report.reportId) }
            if (status == null) {
                log.warn("report {} no longer exists; dropping message", report.reportId)
                return Outcome.UNKNOWN_REPORT
            }
            if (status in DONE) return Outcome.ALREADY_TICKETED

            val result = writer.createOnce(report.toTicketRequest())
            retry.execute("ingest.recordTicket") { ingest.recordTicket(report.reportId, result.ticket) }
            return if (result.created) Outcome.CREATED else Outcome.LINKED_EXISTING
        } catch (failure: IntegrationFailure) {
            reportFailure(report.reportId, failure)
            throw failure
        }
    }

    private fun reportFailure(reportId: String, failure: IntegrationFailure) {
        try {
            retry.execute("ingest.recordFailure") { ingest.recordFailure(reportId, failure.message ?: failure.javaClass.simpleName) }
        } catch (secondary: IntegrationFailure) {
            log.error("could not record failure for report {}: {}", reportId, secondary.message)
        }
    }

    private companion object {
        val DONE = setOf("ticketed", "resolved")
    }
}
