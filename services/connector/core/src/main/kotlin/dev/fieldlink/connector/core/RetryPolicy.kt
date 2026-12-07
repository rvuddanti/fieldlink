package dev.fieldlink.connector.core

import java.time.Duration
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.random.Random

/**
 * Exponential back-off with jitter. Retries only [TransientFailure]; honours a
 * [RateLimited.retryAfter] hint up to [maxRetryAfter], beyond which it gives up so the
 * message can be dead-lettered instead of blocking the consumer.
 */
class RetryPolicy(
    val maxAttempts: Int = 5,
    val initialDelay: Duration = Duration.ofMillis(500),
    val multiplier: Double = 2.0,
    val maxDelay: Duration = Duration.ofSeconds(10),
    val maxRetryAfter: Duration = Duration.ofSeconds(60),
    val jitter: Double = 0.2,
    private val sleeper: (Duration) -> Unit = { Thread.sleep(it.toMillis()) },
    private val random: Random = Random.Default,
    private val onRetry: (operation: String, attempt: Int, delay: Duration, failure: TransientFailure) -> Unit = { _, _, _, _ -> },
) {
    init {
        require(maxAttempts >= 1) { "maxAttempts must be at least 1" }
        require(multiplier >= 1.0) { "multiplier must be at least 1" }
        require(jitter in 0.0..1.0) { "jitter must be between 0 and 1" }
    }

    fun <T> execute(operation: String, block: (attempt: Int) -> T): T {
        var attempt = 1
        while (true) {
            try {
                return block(attempt)
            } catch (failure: TransientFailure) {
                val delay = delayAfter(attempt, failure)
                if (attempt >= maxAttempts || delay == null) throw RetriesExhausted(operation, attempt, failure)
                onRetry(operation, attempt, delay, failure)
                sleeper(delay)
                attempt++
            }
        }
    }

    /** Back-off before attempt `attempt + 1`, without the rate-limit hint. */
    fun backoff(attempt: Int): Duration {
        val base = initialDelay.toMillis() * multiplier.pow(attempt - 1)
        val capped = min(base, maxDelay.toMillis().toDouble())
        val spread = capped * jitter
        val jittered = if (spread > 0) capped + random.nextDouble(-spread, spread) else capped
        return Duration.ofMillis(max(0.0, jittered).toLong())
    }

    private fun delayAfter(attempt: Int, failure: TransientFailure): Duration? {
        val backoff = backoff(attempt)
        val hint = (failure as? RateLimited)?.retryAfter ?: return backoff
        if (hint > maxRetryAfter) return null
        return maxOf(hint, backoff)
    }
}
