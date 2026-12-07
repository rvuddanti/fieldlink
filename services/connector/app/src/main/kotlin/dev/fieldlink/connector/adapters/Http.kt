package dev.fieldlink.connector.adapters

import dev.fieldlink.connector.core.TransientFailure
import org.springframework.http.client.ClientHttpResponse
import org.springframework.web.client.ResourceAccessException

/** Connection refused, DNS failure and timeouts surface as ResourceAccessException. */
internal inline fun <T> networkCall(system: String, block: () -> T): T =
    try {
        block()
    } catch (e: ResourceAccessException) {
        throw TransientFailure("$system unreachable: ${e.message}", e)
    }

internal fun ClientHttpResponse.snippet(): String =
    runCatching { String(body.readNBytes(300)).replace(Regex("\\s+"), " ").trim() }.getOrDefault("")
