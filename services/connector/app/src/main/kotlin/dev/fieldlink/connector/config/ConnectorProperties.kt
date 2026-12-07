package dev.fieldlink.connector.config

import org.springframework.boot.context.properties.ConfigurationProperties

@ConfigurationProperties("fieldlink")
data class ConnectorProperties(
    val ingest: Ingest,
    val oauth: OAuth,
    val github: GitHub,
    val retry: Retry = Retry(),
) {
    data class Ingest(val url: String)

    data class OAuth(val tokenUri: String, val clientId: String, val clientSecret: String)

    /** [repo] is "owner/name". */
    data class GitHub(val apiUrl: String, val token: String, val repo: String)

    data class Retry(
        val maxAttempts: Int = 5,
        val initialDelayMs: Long = 500,
        val multiplier: Double = 2.0,
        val maxDelayMs: Long = 10_000,
        val maxRetryAfterSeconds: Long = 60,
    )
}
