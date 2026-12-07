// connector-core: a small, framework-free integration toolkit (retry policy, failure
// taxonomy, ticket-target contract). A new target such as Jira or ServiceNow implements
// TicketTarget and reuses everything else.
plugins {
    kotlin("jvm")
}

kotlin { jvmToolchain(21) }

dependencies {
    testImplementation(kotlin("test"))
    testImplementation("org.junit.jupiter:junit-jupiter:5.12.2")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

tasks.test { useJUnitPlatform() }
