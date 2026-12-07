package dev.fieldlink.connector.messaging

import com.fasterxml.jackson.annotation.JsonIgnoreProperties
import com.fasterxml.jackson.databind.PropertyNamingStrategies
import com.fasterxml.jackson.databind.annotation.JsonNaming
import dev.fieldlink.connector.application.ReportQueued

/**
 * Wire format of the ReportQueued event: contracts/report-queued.v1.schema.json.
 * Jackson mapping and schema versioning stay here, so the use case gets a plain ReportQueued.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy::class)
data class ReportQueuedMessage(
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
    val isSupported: Boolean get() = schema == SCHEMA_V1

    fun toReport() = ReportQueued(
        reportId = reportId,
        deviceId = deviceId,
        firmwareVersion = firmwareVersion,
        category = category,
        severity = severity,
        summary = summary,
        details = details,
        attributes = attributes,
        occurredAt = occurredAt,
        submittedBy = submittedBy,
    )

    companion object {
        const val SCHEMA_V1 = "fieldlink.report-queued.v1"
    }
}
