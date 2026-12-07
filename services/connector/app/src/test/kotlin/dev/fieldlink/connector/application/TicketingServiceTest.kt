package dev.fieldlink.connector.application

import com.fasterxml.jackson.databind.ObjectMapper
import com.fasterxml.jackson.module.kotlin.registerKotlinModule
import dev.fieldlink.connector.core.IdempotentTicketWriter
import dev.fieldlink.connector.core.PermanentFailure
import dev.fieldlink.connector.core.RetriesExhausted
import dev.fieldlink.connector.core.RetryPolicy
import dev.fieldlink.connector.core.Ticket
import dev.fieldlink.connector.core.TicketRequest
import dev.fieldlink.connector.core.TicketTarget
import dev.fieldlink.connector.core.TransientFailure
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import java.io.File
import java.time.Duration

class TicketingServiceTest {
    private val retry = RetryPolicy(maxAttempts = 3, initialDelay = Duration.ZERO, jitter = 0.0, sleeper = {})

    private val report: ReportQueued = ObjectMapper().registerKotlinModule().readValue(
        File(System.getProperty("contracts.dir"), "samples/report-queued.v1.json"),
        ReportQueued::class.java,
    )

    private class FakeIngest(var status: String? = "queued") : IngestPort {
        val tickets = mutableListOf<Ticket>()
        val failures = mutableListOf<String>()
        override fun status(reportId: String) = status
        override fun recordTicket(reportId: String, ticket: Ticket) { tickets += ticket }
        override fun recordFailure(reportId: String, error: String) { failures += error }
    }

    private class FakeTarget(private val createErrors: MutableList<RuntimeException> = mutableListOf()) : TicketTarget {
        override val name = "fake"
        val created = mutableListOf<TicketRequest>()
        override fun findByIdempotencyKey(idempotencyKey: String): Ticket? =
            created.indexOfFirst { it.idempotencyKey == idempotencyKey }.takeIf { it >= 0 }?.let { Ticket(it + 1L, "http://t/${it + 1}") }

        override fun create(request: TicketRequest): Ticket {
            if (createErrors.isNotEmpty()) throw createErrors.removeAt(0)
            created += request
            return Ticket(created.size.toLong(), "http://t/${created.size}")
        }
    }

    private fun service(ingest: IngestPort, target: TicketTarget) =
        TicketingService(ingest, IdempotentTicketWriter(target, retry), retry)

    @Test
    fun `the shared contract sample maps to a ticket request`() {
        val request = report.toTicketRequest()
        assertEquals("fieldlink-report:${report.reportId}", request.idempotencyKey)
        assertEquals("[HIGH] video: Playback stalls after HDMI resolution change", request.title)
        assertTrue(request.body.contains("`fieldlink-report:${report.reportId}`"))
        assertEquals(listOf("fieldlink", "severity:high", "category:video"), request.labels)
    }

    @Test
    fun `creates one ticket and records it`() {
        val ingest = FakeIngest()
        val target = FakeTarget()
        assertEquals(Outcome.CREATED, service(ingest, target).process(report))
        assertEquals(listOf(Ticket(1, "http://t/1")), ingest.tickets)
    }

    @Test
    fun `skips reports that already have a ticket`() {
        val target = FakeTarget()
        assertEquals(Outcome.ALREADY_TICKETED, service(FakeIngest("ticketed"), target).process(report))
        assertEquals(Outcome.ALREADY_TICKETED, service(FakeIngest("resolved"), target).process(report))
        assertTrue(target.created.isEmpty())
    }

    @Test
    fun `drops messages for reports that no longer exist`() {
        assertEquals(Outcome.UNKNOWN_REPORT, service(FakeIngest(status = null), FakeTarget()).process(report))
    }

    @Test
    fun `retries transient errors from the target`() {
        val ingest = FakeIngest()
        val target = FakeTarget(mutableListOf<RuntimeException>(TransientFailure("502"), TransientFailure("timeout")))
        assertEquals(Outcome.CREATED, service(ingest, target).process(report))
        assertEquals(1, target.created.size)
    }

    @Test
    fun `permanent failure is recorded on the report and rethrown`() {
        val ingest = FakeIngest()
        val target = FakeTarget(mutableListOf<RuntimeException>(PermanentFailure("GitHub returned 422")))
        assertThrows<PermanentFailure> { service(ingest, target).process(report) }
        assertEquals(listOf("GitHub returned 422"), ingest.failures)
        assertTrue(ingest.tickets.isEmpty())
    }

    @Test
    fun `exhausted retries are recorded on the report`() {
        val ingest = FakeIngest()
        val target = FakeTarget(MutableList<RuntimeException>(5) { TransientFailure("502") })
        assertThrows<RetriesExhausted> { service(ingest, target).process(report) }
        assertEquals(1, ingest.failures.size)
        assertTrue(ingest.failures.single().startsWith("fake.create failed after 3 attempt(s)"))
    }
}
