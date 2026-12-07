package dev.fieldlink.connector

import org.springframework.boot.autoconfigure.SpringBootApplication
import org.springframework.boot.context.properties.ConfigurationPropertiesScan
import org.springframework.boot.runApplication

@SpringBootApplication
@ConfigurationPropertiesScan
class ConnectorApplication

fun main(args: Array<String>) {
    runApplication<ConnectorApplication>(*args)
}
