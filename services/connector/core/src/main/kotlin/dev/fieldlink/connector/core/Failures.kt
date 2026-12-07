package dev.fieldlink.connector.core

import java.time.Duration

/**
 * Errors raised by an integration call. The subtype tells the retry policy whether
 * trying again can help.
 */
sealed class IntegrationFailure(message: String, cause: Throwable? = null) : RuntimeException(message, cause)

/** Timeouts, 5xx, connection resets: worth retrying. */
open class TransientFailure(message: String, cause: Throwable? = null) : IntegrationFailure(message, cause)

/** The remote system asked us to slow down; [retryAfter] is its hint, when it gave one. */
class RateLimited(message: String, val retryAfter: Duration?) : TransientFailure(message)

/** Bad request, unknown resource, revoked credentials: retrying cannot help. */
class PermanentFailure(message: String, cause: Throwable? = null) : IntegrationFailure(message, cause)

/** A transient failure that outlasted the retry budget. */
class RetriesExhausted(val operation: String, val attempts: Int, cause: TransientFailure) :
    IntegrationFailure("$operation failed after $attempts attempt(s): ${cause.message}", cause)
