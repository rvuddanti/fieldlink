package dev.fieldlink.connector.adapters.ingest

import dev.fieldlink.connector.core.TransientFailure
import org.springframework.http.HttpRequest
import org.springframework.http.client.ClientHttpRequestExecution
import org.springframework.http.client.ClientHttpRequestInterceptor
import org.springframework.http.client.ClientHttpResponse
import org.springframework.security.oauth2.client.OAuth2AuthorizeRequest
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientManager

/** Adds an OAuth2 client-credentials access token (cached by the manager) to each request. */
class ClientCredentialsInterceptor(
    private val manager: OAuth2AuthorizedClientManager,
    private val registrationId: String,
    private val principal: String,
) : ClientHttpRequestInterceptor {
    override fun intercept(request: HttpRequest, body: ByteArray, execution: ClientHttpRequestExecution): ClientHttpResponse {
        val authorize = OAuth2AuthorizeRequest.withClientRegistrationId(registrationId).principal(principal).build()
        val client = try {
            manager.authorize(authorize)
        } catch (e: RuntimeException) {
            throw TransientFailure("token request to the identity provider failed: ${e.message}", e)
        }
        val token = client?.accessToken?.tokenValue ?: throw TransientFailure("identity provider returned no access token")
        request.headers.setBearerAuth(token)
        return execution.execute(request, body)
    }
}
