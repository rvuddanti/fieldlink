package dev.fieldlink.connector.core

import java.time.Duration
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertIs

class RetryPolicyTest {
    private val sleeps = mutableListOf<Duration>()

    private fun policy(maxAttempts: Int = 4, maxRetryAfter: Duration = Duration.ofSeconds(60)) = RetryPolicy(
        maxAttempts = maxAttempts,
        initialDelay = Duration.ofMillis(100),
        multiplier = 2.0,
        maxDelay = Duration.ofMillis(300),
        maxRetryAfter = maxRetryAfter,
        jitter = 0.0,
        sleeper = { sleeps += it },
    )

    @Test
    fun `returns at once when the first attempt succeeds`() {
        assertEquals("ok", policy().execute("op") { "ok" })
        assertEquals(emptyList(), sleeps)
    }

    @Test
    fun `retries transient failures with capped exponential back-off`() {
        var calls = 0
        val result = policy().execute("op") { attempt ->
            calls++
            if (attempt < 4) throw TransientFailure("flaky") else "done"
        }
        assertEquals("done", result)
        assertEquals(4, calls)
        assertEquals(listOf(100L, 200L, 300L), sleeps.map { it.toMillis() })
    }

    @Test
    fun `does not retry permanent failures`() {
        var calls = 0
        assertFailsWith<PermanentFailure> {
            policy().execute("op") { calls++; throw PermanentFailure("bad request") }
        }
        assertEquals(1, calls)
    }

    @Test
    fun `gives up after max attempts and keeps the cause`() {
        val failure = assertFailsWith<RetriesExhausted> {
            policy(maxAttempts = 3).execute("github.create") { throw TransientFailure("502") }
        }
        assertEquals(3, failure.attempts)
        assertEquals("github.create", failure.operation)
        assertIs<TransientFailure>(failure.cause)
    }

    @Test
    fun `waits at least as long as Retry-After`() {
        var calls = 0
        policy().execute("op") {
            if (calls++ == 0) throw RateLimited("429", Duration.ofSeconds(2)) else Unit
        }
        assertEquals(listOf(Duration.ofSeconds(2)), sleeps)
    }

    @Test
    fun `gives up at once when Retry-After exceeds the cap`() {
        assertFailsWith<RetriesExhausted> {
            policy(maxRetryAfter = Duration.ofSeconds(5)).execute("op") { throw RateLimited("429", Duration.ofMinutes(10)) }
        }
        assertEquals(emptyList(), sleeps)
    }

    @Test
    fun `jitter stays within the configured spread`() {
        val jittered = RetryPolicy(initialDelay = Duration.ofMillis(1000), jitter = 0.2, sleeper = {})
        repeat(100) {
            val delay = jittered.backoff(1).toMillis()
            assert(delay in 800..1200) { "delay $delay outside 800..1200" }
        }
    }
}
