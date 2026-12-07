package dev.fieldlink.connector.config

import dev.fieldlink.connector.messaging.Topology
import org.springframework.amqp.core.Binding
import org.springframework.amqp.core.BindingBuilder
import org.springframework.amqp.core.DirectExchange
import org.springframework.amqp.core.Queue
import org.springframework.amqp.core.QueueBuilder
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration

/** Declares the RabbitMQ topology named in messaging/Topology.kt. */
@Configuration
class AmqpConfig {
    @Bean
    fun reportsExchange() = DirectExchange(Topology.EXCHANGE, true, false)

    @Bean
    fun deadLetterExchange() = DirectExchange(Topology.DEAD_LETTER_EXCHANGE, true, false)

    @Bean
    fun ticketingQueue(): Queue = QueueBuilder.durable(Topology.QUEUE)
        .withArgument("x-dead-letter-exchange", Topology.DEAD_LETTER_EXCHANGE)
        .withArgument("x-dead-letter-routing-key", Topology.DEAD_ROUTING_KEY)
        .build()

    @Bean
    fun deadLetterQueue(): Queue = QueueBuilder.durable(Topology.DEAD_LETTER_QUEUE).build()

    @Bean
    fun ticketingBinding(): Binding =
        BindingBuilder.bind(ticketingQueue()).to(reportsExchange()).with(Topology.ROUTING_KEY)

    @Bean
    fun deadLetterBinding(): Binding =
        BindingBuilder.bind(deadLetterQueue()).to(deadLetterExchange()).with(Topology.DEAD_ROUTING_KEY)
}
