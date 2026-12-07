package dev.fieldlink.connector.application

import dev.fieldlink.connector.core.Ticket

/** What the connector needs from the ingest API. */
interface IngestPort {
    /** The report's current status, or null when the report does not exist. */
    fun status(reportId: String): String?

    fun recordTicket(reportId: String, ticket: Ticket)

    fun recordFailure(reportId: String, error: String)
}
