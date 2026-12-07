package dev.fieldlink.connector.adapters.github

import dev.fieldlink.connector.core.PermanentFailure
import dev.fieldlink.connector.core.RateLimited
import dev.fieldlink.connector.core.Ticket
import dev.fieldlink.connector.core.TicketRequest
import dev.fieldlink.connector.core.TransientFailure
import org.hamcrest.Matchers.containsString
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.springframework.http.HttpHeaders
import org.springframework.http.HttpMethod
import org.springframework.http.HttpStatus
import org.springframework.http.MediaType
import org.springframework.test.web.client.MockRestServiceServer
import org.springframework.test.web.client.match.MockRestRequestMatchers.jsonPath
import org.springframework.test.web.client.match.MockRestRequestMatchers.method
import org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo
import org.springframework.test.web.client.response.MockRestResponseCreators.withStatus
import org.springframework.web.client.RestClient
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import java.time.Clock
import java.time.Duration
import java.time.Instant
import java.time.ZoneOffset

class GitHubTicketTargetTest {
    private val builder = RestClient.builder().baseUrl("http://github.test")
    private val server = MockRestServiceServer.bindTo(builder).build()
    private val clock = Clock.fixed(Instant.ofEpochSecond(1_000_000), ZoneOffset.UTC)
    private val target = GitHubTicketTarget(builder.build(), "acme/field-reports", clock)
    private val request = TicketRequest("fieldlink-report:42", "[HIGH] video: stall", "body", listOf("fieldlink"))

    @Test
    fun `creates an issue and maps number and html_url`() {
        server.expect(requestTo("http://github.test/repos/acme/field-reports/issues"))
            .andExpect(method(HttpMethod.POST))
            .andExpect(jsonPath("$.title").value("[HIGH] video: stall"))
            .andExpect(jsonPath("$.labels[0]").value("fieldlink"))
            .andRespond(
                withStatus(HttpStatus.CREATED).contentType(MediaType.APPLICATION_JSON)
                    .body("""{"number":7,"html_url":"https://github.com/acme/field-reports/issues/7","state":"open"}"""),
            )

        assertEquals(Ticket(7, "https://github.com/acme/field-reports/issues/7"), target.create(request))
        server.verify()
    }

    @Test
    fun `429 with Retry-After becomes RateLimited`() {
        server.expect(requestTo("http://github.test/repos/acme/field-reports/issues"))
            .andRespond(withStatus(HttpStatus.TOO_MANY_REQUESTS).header(HttpHeaders.RETRY_AFTER, "3"))

        val failure = assertThrows<RateLimited> { target.create(request) }
        assertEquals(Duration.ofSeconds(3), failure.retryAfter)
    }

    @Test
    fun `403 with exhausted primary limit waits until the reset time`() {
        server.expect(requestTo("http://github.test/repos/acme/field-reports/issues"))
            .andRespond(
                withStatus(HttpStatus.FORBIDDEN)
                    .header("X-RateLimit-Remaining", "0")
                    .header("X-RateLimit-Reset", "1000030"),
            )

        val failure = assertThrows<RateLimited> { target.create(request) }
        assertEquals(Duration.ofSeconds(30), failure.retryAfter)
    }

    @Test
    fun `5xx is transient, 422 and 401 are permanent`() {
        server.expect(requestTo("http://github.test/repos/acme/field-reports/issues")).andRespond(withStatus(HttpStatus.BAD_GATEWAY))
        server.expect(requestTo("http://github.test/repos/acme/field-reports/issues")).andRespond(withStatus(HttpStatus.UNPROCESSABLE_ENTITY))
        server.expect(requestTo("http://github.test/repos/acme/field-reports/issues")).andRespond(withStatus(HttpStatus.UNAUTHORIZED))

        val transient = assertThrows<TransientFailure> { target.create(request) }
        assert(transient !is RateLimited)
        assertThrows<PermanentFailure> { target.create(request) }
        assertThrows<PermanentFailure> { target.create(request) }
    }

    @Test
    fun `finds an existing issue by its reference in the body`() {
        server.expect(requestTo(containsString("/search/issues?q=")))
            .andExpect { request ->
                val query = URLDecoder.decode(request.uri.rawQuery.removePrefix("q="), StandardCharsets.UTF_8)
                assertEquals("repo:acme/field-reports \"fieldlink-report:42\" in:body", query)
            }
            .andRespond(
                withStatus(HttpStatus.OK).contentType(MediaType.APPLICATION_JSON)
                    .body("""{"total_count":1,"items":[{"number":5,"html_url":"https://github.com/acme/field-reports/issues/5"}]}"""),
            )
        server.expect(requestTo(containsString("/search/issues?q=")))
            .andRespond(withStatus(HttpStatus.OK).contentType(MediaType.APPLICATION_JSON).body("""{"total_count":0,"items":[]}"""))

        assertEquals(Ticket(5, "https://github.com/acme/field-reports/issues/5"), target.findByIdempotencyKey("fieldlink-report:42"))
        assertNull(target.findByIdempotencyKey("fieldlink-report:43"))
    }
}
