package dev.fieldlink.connector.core

/** What to create in the ticketing system. [idempotencyKey] is written into the ticket body. */
data class TicketRequest(
    val idempotencyKey: String,
    val title: String,
    val body: String,
    val labels: List<String>,
)

data class Ticket(val number: Long, val url: String)

data class TicketResult(val ticket: Ticket, val created: Boolean)

/**
 * A ticketing system the connector can write to. Implementations map remote errors to
 * [TransientFailure], [RateLimited] or [PermanentFailure]; they never retry themselves.
 */
interface TicketTarget {
    val name: String

    /** The ticket previously created for [idempotencyKey], or null. */
    fun findByIdempotencyKey(idempotencyKey: String): Ticket?

    fun create(request: TicketRequest): Ticket
}

/**
 * Creates at most one ticket per idempotency key, even when a create call times out after
 * the remote side succeeded: every attempt looks for an earlier ticket first.
 */
class IdempotentTicketWriter(private val target: TicketTarget, private val retry: RetryPolicy) {
    fun createOnce(request: TicketRequest): TicketResult =
        retry.execute("${target.name}.create") {
            target.findByIdempotencyKey(request.idempotencyKey)?.let { TicketResult(it, created = false) }
                ?: TicketResult(target.create(request), created = true)
        }
}
