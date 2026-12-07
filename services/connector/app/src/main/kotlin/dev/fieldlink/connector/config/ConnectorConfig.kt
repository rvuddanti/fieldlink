package dev.fieldlink.connector.config

import dev.fieldlink.connector.adapters.github.GitHubTicketTarget
import dev.fieldlink.connector.adapters.ingest.ClientCredentialsInterceptor
import dev.fieldlink.connector.adapters.ingest.IngestClient
import dev.fieldlink.connector.application.IngestPort
import dev.fieldlink.connector.application.TicketingService
import dev.fieldlink.connector.core.IdempotentTicketWriter
import dev.fieldlink.connector.core.RetryPolicy
import dev.fieldlink.connector.core.TicketTarget
import org.slf4j.LoggerFactory
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.http.HttpHeaders
import org.springframework.http.client.SimpleClientHttpRequestFactory
import org.springframework.security.oauth2.client.AuthorizedClientServiceOAuth2AuthorizedClientManager
import org.springframework.security.oauth2.client.InMemoryOAuth2AuthorizedClientService
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientManager
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientProviderBuilder
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientService
import org.springframework.security.oauth2.client.registration.ClientRegistration
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository
import org.springframework.security.oauth2.client.registration.InMemoryClientRegistrationRepository
import org.springframework.security.oauth2.core.AuthorizationGrantType
import org.springframework.security.oauth2.core.ClientAuthenticationMethod
import org.springframework.web.client.RestClient
import java.time.Duration

@Configuration
class ConnectorConfig(private val props: ConnectorProperties) {
    private val log = LoggerFactory.getLogger("dev.fieldlink.connector.retry")

    // ---------------------------------------------------------------- OAuth2 client credentials

    @Bean
    fun clientRegistrationRepository(): ClientRegistrationRepository = InMemoryClientRegistrationRepository(
        ClientRegistration.withRegistrationId(INGEST_REGISTRATION)
            .clientId(props.oauth.clientId)
            .clientSecret(props.oauth.clientSecret)
            .clientAuthenticationMethod(ClientAuthenticationMethod.CLIENT_SECRET_BASIC)
            .authorizationGrantType(AuthorizationGrantType.CLIENT_CREDENTIALS)
            .tokenUri(props.oauth.tokenUri)
            .build(),
    )

    @Bean
    fun authorizedClientService(registrations: ClientRegistrationRepository): OAuth2AuthorizedClientService =
        InMemoryOAuth2AuthorizedClientService(registrations)

    /** Caches the token and fetches a new one shortly before it expires. */
    @Bean
    fun authorizedClientManager(
        registrations: ClientRegistrationRepository,
        clients: OAuth2AuthorizedClientService,
    ): OAuth2AuthorizedClientManager = AuthorizedClientServiceOAuth2AuthorizedClientManager(registrations, clients).apply {
        setAuthorizedClientProvider(OAuth2AuthorizedClientProviderBuilder.builder().clientCredentials().build())
    }

    // ---------------------------------------------------------------- adapters

    @Bean
    fun ingestPort(
        builder: RestClient.Builder,
        manager: OAuth2AuthorizedClientManager,
        clients: OAuth2AuthorizedClientService,
    ): IngestPort {
        val rest = builder.clone()
            .baseUrl(props.ingest.url)
            .requestFactory(timeouts(connect = 3, read = 10))
            .requestInterceptor(ClientCredentialsInterceptor(manager, INGEST_REGISTRATION, PRINCIPAL))
            .build()
        // A 401 means the cached token is no longer accepted: drop it so the retry fetches a new one.
        return IngestClient(rest) { clients.removeAuthorizedClient(INGEST_REGISTRATION, PRINCIPAL) }
    }

    @Bean
    fun ticketTarget(builder: RestClient.Builder): TicketTarget {
        val rest = builder.clone()
            .baseUrl(props.github.apiUrl)
            .requestFactory(timeouts(connect = 3, read = 15))
            .defaultHeader(HttpHeaders.ACCEPT, "application/vnd.github+json")
            .defaultHeader("X-GitHub-Api-Version", "2022-11-28")
            .defaultHeader(HttpHeaders.USER_AGENT, "fieldlink-connector")
            .defaultHeader(HttpHeaders.AUTHORIZATION, "Bearer ${props.github.token}")
            .build()
        return GitHubTicketTarget(rest, props.github.repo)
    }

    // ---------------------------------------------------------------- application

    @Bean
    fun retryPolicy(): RetryPolicy = with(props.retry) {
        RetryPolicy(
            maxAttempts = maxAttempts,
            initialDelay = Duration.ofMillis(initialDelayMs),
            multiplier = multiplier,
            maxDelay = Duration.ofMillis(maxDelayMs),
            maxRetryAfter = Duration.ofSeconds(maxRetryAfterSeconds),
            onRetry = { operation, attempt, delay, failure ->
                log.warn("{} attempt {} failed ({}); retrying in {} ms", operation, attempt, failure.message, delay.toMillis())
            },
        )
    }

    @Bean
    fun ticketWriter(target: TicketTarget, retry: RetryPolicy) = IdempotentTicketWriter(target, retry)

    @Bean
    fun ticketingService(ingest: IngestPort, writer: IdempotentTicketWriter, retry: RetryPolicy) =
        TicketingService(ingest, writer, retry)

    private fun timeouts(connect: Long, read: Long) = SimpleClientHttpRequestFactory().apply {
        setConnectTimeout(Duration.ofSeconds(connect))
        setReadTimeout(Duration.ofSeconds(read))
    }

    companion object {
        const val INGEST_REGISTRATION = "ingest"
        const val PRINCIPAL = "fieldlink-connector"
    }
}
