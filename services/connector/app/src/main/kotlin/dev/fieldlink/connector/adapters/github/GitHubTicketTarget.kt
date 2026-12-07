package dev.fieldlink.connector.adapters.github

import com.fasterxml.jackson.annotation.JsonIgnoreProperties
import com.fasterxml.jackson.annotation.JsonProperty
import dev.fieldlink.connector.adapters.networkCall
import dev.fieldlink.connector.adapters.snippet
import dev.fieldlink.connector.core.IntegrationFailure
import dev.fieldlink.connector.core.PermanentFailure
import dev.fieldlink.connector.core.RateLimited
import dev.fieldlink.connector.core.Ticket
import dev.fieldlink.connector.core.TicketRequest
import dev.fieldlink.connector.core.TicketTarget
import dev.fieldlink.connector.core.TransientFailure
import org.springframework.http.HttpHeaders
import org.springframework.http.MediaType
import org.springframework.http.client.ClientHttpResponse
import org.springframework.web.client.RestClient
import java.time.Clock
import java.time.Duration
import java.time.Instant

/**
 * GitHub Issues REST API (https://docs.github.com/rest/issues). Works against api.github.com
 * or the bundled mock; the base URL and token come from configuration.
 */
class GitHubTicketTarget(
    private val rest: RestClient,
    repo: String,
    private val clock: Clock = Clock.systemUTC(),
) : TicketTarget {
    override val name = "github"

    private val owner: String
    private val repoName: String
    private val fullName = repo

    init {
        val parts = repo.split("/")
        require(parts.size == 2 && parts.all { it.isNotBlank() }) { "github repo must be owner/name, was '$repo'" }
        owner = parts[0]
        repoName = parts[1]
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    data class Issue(val number: Long, @JsonProperty("html_url") val htmlUrl: String)

    @JsonIgnoreProperties(ignoreUnknown = true)
    data class SearchResult(val items: List<Issue> = emptyList())

    override fun findByIdempotencyKey(idempotencyKey: String): Ticket? = networkCall("GitHub") {
        val query = "repo:$fullName \"$idempotencyKey\" in:body"
        rest.get().uri("/search/issues?q={q}", query).exchange { _, response ->
            if (!response.statusCode.is2xxSuccessful) throw failure(response)
            response.bodyTo(SearchResult::class.java)?.items?.firstOrNull()?.let { Ticket(it.number, it.htmlUrl) }
        }
    }

    override fun create(request: TicketRequest): Ticket = networkCall("GitHub") {
        rest.post().uri("/repos/{owner}/{repo}/issues", owner, repoName)
            .contentType(MediaType.APPLICATION_JSON)
            .body(mapOf("title" to request.title, "body" to request.body, "labels" to request.labels))
            .exchange { _, response ->
                if (!response.statusCode.is2xxSuccessful) throw failure(response)
                response.bodyTo(Issue::class.java)?.let { Ticket(it.number, it.htmlUrl) }
            } ?: throw TransientFailure("GitHub returned an empty body")
    }

    private fun failure(response: ClientHttpResponse): IntegrationFailure {
        val status = response.statusCode.value()
        val headers = response.headers
        val retryAfter = retryAfter(headers)
        val exhausted = headers.getFirst("X-RateLimit-Remaining") == "0"
        val message = "GitHub returned $status: ${response.snippet()}"
        return when {
            status == 429 || (status == 403 && (retryAfter != null || exhausted)) -> RateLimited(message, retryAfter)
            status >= 500 || status == 408 -> TransientFailure(message)
            else -> PermanentFailure(message) // 401 bad token, 404 unknown repo, 422 validation
        }
    }

    /** Retry-After (seconds) first, then the primary limit's reset time. */
    private fun retryAfter(headers: HttpHeaders): Duration? {
        headers.getFirst(HttpHeaders.RETRY_AFTER)?.toLongOrNull()?.let { return Duration.ofSeconds(it) }
        val reset = headers.getFirst("X-RateLimit-Reset")?.toLongOrNull() ?: return null
        return Duration.between(Instant.now(clock), Instant.ofEpochSecond(reset)).coerceAtLeast(Duration.ZERO)
    }
}
