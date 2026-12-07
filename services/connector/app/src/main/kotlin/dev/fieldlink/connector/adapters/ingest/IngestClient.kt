package dev.fieldlink.connector.adapters.ingest

import com.fasterxml.jackson.annotation.JsonIgnoreProperties
import dev.fieldlink.connector.adapters.networkCall
import dev.fieldlink.connector.adapters.snippet
import dev.fieldlink.connector.application.IngestPort
import dev.fieldlink.connector.core.IntegrationFailure
import dev.fieldlink.connector.core.PermanentFailure
import dev.fieldlink.connector.core.Ticket
import dev.fieldlink.connector.core.TransientFailure
import org.springframework.http.MediaType
import org.springframework.http.client.ClientHttpResponse
import org.springframework.web.client.RestClient

class IngestClient(
    private val rest: RestClient,
    private val onUnauthorized: () -> Unit,
) : IngestPort {

    @JsonIgnoreProperties(ignoreUnknown = true)
    data class ReportView(val id: String, val status: String)

    override fun status(reportId: String): String? = networkCall("ingest-api") {
        rest.get().uri("/v1/reports/{id}", reportId).exchange { _, response ->
            when {
                response.statusCode.value() == 404 -> null
                response.statusCode.is2xxSuccessful -> response.bodyTo(ReportView::class.java)?.status
                else -> throw failure(response)
            }
        }
    }

    override fun recordTicket(reportId: String, ticket: Ticket) =
        put(reportId, mapOf("outcome" to "created", "ticket_number" to ticket.number, "ticket_url" to ticket.url))

    override fun recordFailure(reportId: String, error: String) =
        put(reportId, mapOf("outcome" to "failed", "error" to error.take(500)))

    private fun put(reportId: String, body: Map<String, Any>) {
        networkCall("ingest-api") {
            rest.put().uri("/v1/reports/{id}/ticket", reportId)
                .contentType(MediaType.APPLICATION_JSON)
                .body(body)
                .exchange { _, response ->
                    if (!response.statusCode.is2xxSuccessful) throw failure(response)
                    true
                }
        }
    }

    private fun failure(response: ClientHttpResponse): IntegrationFailure {
        val status = response.statusCode.value()
        val message = "ingest-api returned $status: ${response.snippet()}"
        return when {
            status == 401 -> {
                onUnauthorized()
                TransientFailure(message)
            }
            status == 429 || status >= 500 -> TransientFailure(message)
            else -> PermanentFailure(message)
        }
    }
}
