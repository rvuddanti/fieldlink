package dev.fieldlink.connector.messaging

/** Names and arguments must match ingest-api (fieldlink_ingest/adapters/rabbitmq.py). */
object Topology {
    const val EXCHANGE = "fieldlink.reports"
    const val DEAD_LETTER_EXCHANGE = "fieldlink.reports.dlx"
    const val QUEUE = "reports.ticketing"
    const val DEAD_LETTER_QUEUE = "reports.ticketing.dlq"
    const val ROUTING_KEY = "report.queued"
    const val DEAD_ROUTING_KEY = "report.dead"
}
