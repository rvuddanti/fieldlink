package dev.fieldlink.connector.application

import com.fasterxml.jackson.annotation.JsonIgnoreProperties
import com.fasterxml.jackson.databind.PropertyNamingStrategies
import com.fasterxml.jackson.databind.annotation.JsonNaming
import dev.fieldlink.connector.core.TicketRequest

/** contracts/report-queued.v1.schema.json */
@JsonIgnoreProperties(ignoreUnknown = true)
@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy::class)
data class ReportQueued(
    val schema: String,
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

    companion object {
        const val SCHEMA_V1 = "fieldlink.report-queued.v1"
    }
}
