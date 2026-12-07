package dev.fieldlink.connector.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import com.fasterxml.jackson.module.kotlin.readValue
import com.fasterxml.jackson.module.kotlin.registerKotlinModule
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File

/** The connector's side of the shared message contract (ingest-api tests the other side). */
class ReportQueuedMessageTest {
    private val mapper = ObjectMapper().registerKotlinModule()
    private val sample = File(System.getProperty("contracts.dir"), "samples/report-queued.v1.json")

    @Test
    fun `the shared contract sample maps to the use case's report`() {
        val message = mapper.readValue<ReportQueuedMessage>(sample)
        assertTrue(message.isSupported)

        val report = message.toReport()
        assertEquals("0b6f3c9e-2d41-4a7e-9a55-6f1d2a3b4c5d", report.reportId)
        assertEquals("stb-00042", report.deviceId)
        assertEquals("14.2.7", report.firmwareVersion)
        assertEquals("2026-12-07T09:15:00Z", report.occurredAt)
        assertEquals("device-sim", report.submittedBy)
        assertEquals(mapOf("operator" to "op-uk-1", "hdmi_mode" to "1080p50"), report.attributes)
        assertEquals("[HIGH] video: Playback stalls after HDMI resolution change", report.toTicketRequest().title)
    }

    @Test
    fun `unknown fields are ignored and other schema versions are flagged`() {
        val json = sample.readText().replace("fieldlink.report-queued.v1", "fieldlink.report-queued.v2")
            .replaceFirst("{", """{"added_in_v2": true,""")
        val message = mapper.readValue<ReportQueuedMessage>(json)
        assertFalse(message.isSupported)
    }
}
