package dev.fieldlink.connector

import com.tngtech.archunit.core.domain.JavaClasses
import com.tngtech.archunit.core.importer.ClassFileImporter
import com.tngtech.archunit.core.importer.ImportOption
import com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses
import com.tngtech.archunit.library.Architectures.layeredArchitecture
import org.junit.jupiter.api.Test

/**
 * Architecture rules (docs/adr/004-clean-architecture.md). Dependencies point inwards:
 * config (composition root) -> messaging, adapters -> application -> core.
 * connector-core is a separate Gradle module with no dependencies, so the compiler already
 * keeps it framework-free; these rules cover the packages inside the Spring Boot app.
 */
class ArchitectureTest {
    private val classes: JavaClasses = ClassFileImporter()
        .withImportOption(ImportOption.DoNotIncludeTests())
        .importPackages("dev.fieldlink.connector")

    @Test
    fun `layers depend only inwards`() {
        layeredArchitecture()
            .consideringOnlyDependenciesInLayers()
            .layer("Config").definedBy("dev.fieldlink.connector.config..")
            .layer("Messaging").definedBy("dev.fieldlink.connector.messaging..")
            .layer("Adapters").definedBy("dev.fieldlink.connector.adapters..")
            .layer("Application").definedBy("dev.fieldlink.connector.application..")
            .layer("Core").definedBy("dev.fieldlink.connector.core..")
            .whereLayer("Config").mayNotBeAccessedByAnyLayer()
            .whereLayer("Messaging").mayOnlyBeAccessedByLayers("Config")
            .whereLayer("Adapters").mayOnlyBeAccessedByLayers("Config")
            .whereLayer("Application").mayOnlyBeAccessedByLayers("Config", "Messaging", "Adapters")
            .check(classes)
    }

    @Test
    fun `use cases know no frameworks`() {
        noClasses().that().resideInAnyPackage("dev.fieldlink.connector.application..", "dev.fieldlink.connector.core..")
            .should().dependOnClassesThat().resideInAnyPackage(
                "org.springframework..",
                "com.fasterxml.jackson..",
                "jakarta..",
                "com.rabbitmq..",
            )
            .because("the use cases must run without Spring, Jackson or RabbitMQ (ADR-004)")
            .check(classes)
    }

    @Test
    fun `adapters do not call each other`() {
        noClasses().that().resideInAPackage("dev.fieldlink.connector.adapters.github..")
            .should().dependOnClassesThat().resideInAPackage("dev.fieldlink.connector.adapters.ingest..")
            .check(classes)
        noClasses().that().resideInAPackage("dev.fieldlink.connector.adapters.ingest..")
            .should().dependOnClassesThat().resideInAPackage("dev.fieldlink.connector.adapters.github..")
            .check(classes)
    }
}
