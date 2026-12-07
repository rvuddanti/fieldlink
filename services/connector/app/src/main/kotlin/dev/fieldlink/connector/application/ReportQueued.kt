package dev.fieldlink.connector.application

import dev.fieldlink.connector.core.TicketRequest

/**
 * A report waiting for a ticket, as the use case sees it. Plain Kotlin: how it arrives
 * (RabbitMQ, JSON, schema versions) is the messaging adapter's business (ReportQueuedMessage).
 */
data class ReportQueued(
    val reportId: String,
    val deviceId: String,
    val firmwareVersion: String,
    val category: String,
    val severity: String,
    val summary: String,
    val details: String = "",
    val attributes: Map<String, String> = emptyMap(),
    val occurredAt: String,
    val submittedBy: String,
) {
    val idempotencyKey: String get() = "fieldlink-report:$reportId"

    fun toTicketRequest(): TicketRequest {
        val attributeRows = attributes.entries.sortedBy { it.key }.joinToString("\n") { "| ${it.key} | ${it.value} |" }
        val body = buildString {
            appendLine("Reported by **$deviceId** on firmware **$firmwareVersion** at $occurredAt.")
            appendLine()
            if (details.isNotBlank()) {
                appendLine(details)
                appendLine()
            }
            appendLine("| Field | Value |")
            appendLine("| --- | --- |")
            appendLine("| Category | $category |")
            appendLine("| Severity | $severity |")
            appendLine("| Submitted by | $submittedBy |")
            if (attributeRows.isNotEmpty()) appendLine(attributeRows)
            appendLine()
            append("FieldLink reference: `$idempotencyKey`")
        }
        return TicketRequest(
            idempotencyKey = idempotencyKey,
            title = "[${severity.uppercase()}] $category: $summary".take(256),
            body = body,
            labels = listOf("fieldlink", "severity:$severity", "category:$category"),
        )
    }
}
