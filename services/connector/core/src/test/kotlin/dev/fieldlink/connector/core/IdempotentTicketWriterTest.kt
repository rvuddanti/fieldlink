package dev.fieldlink.connector.core

import java.time.Duration
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class IdempotentTicketWriterTest {
    private val request = TicketRequest("fieldlink-report:42", "Crash", "body fieldlink-report:42", listOf("fieldlink"))
    private val noWait = RetryPolicy(maxAttempts = 3, initialDelay = Duration.ZERO, jitter = 0.0, sleeper = {})

    /** Creates the ticket remotely, then fails the first call as if the response was lost. */
    private class LossyTarget(private val loseFirstResponse: Boolean) : TicketTarget {
        override val name = "fake"
        val tickets = mutableMapOf<String, Ticket>()
        var createCalls = 0

        override fun findByIdempotencyKey(idempotencyKey: String): Ticket? = tickets[idempotencyKey]

        override fun create(request: TicketRequest): Ticket {
            createCalls++
            val ticket = Ticket(tickets.size + 1L, "http://tickets/${tickets.size + 1}")
            tickets[request.idempotencyKey] = ticket
            if (loseFirstResponse && createCalls == 1) throw TransientFailure("read timeout")
            return ticket
        }
    }

    @Test
    fun `creates a ticket when none exists`() {
        val target = LossyTarget(loseFirstResponse = false)
        val result = IdempotentTicketWriter(target, noWait).createOnce(request)
        assertTrue(result.created)
        assertEquals(1, target.createCalls)
    }

    @Test
    fun `a lost response does not create a duplicate`() {
        val target = LossyTarget(loseFirstResponse = true)
        val result = IdempotentTicketWriter(target, noWait).createOnce(request)
        assertFalse(result.created)
        assertEquals(1, target.createCalls)
        assertEquals(1, target.tickets.size)
    }

    @Test
    fun `reuses a ticket from an earlier delivery`() {
        val target = LossyTarget(loseFirstResponse = false)
        target.tickets[request.idempotencyKey] = Ticket(9, "http://tickets/9")
        val result = IdempotentTicketWriter(target, noWait).createOnce(request)
        assertEquals(Ticket(9, "http://tickets/9"), result.ticket)
        assertEquals(0, target.createCalls)
    }
}
