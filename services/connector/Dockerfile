# Build context: repository root (tests read ../../contracts).
# Stage order matters for the classic (non-BuildKit) builder: `runtime` comes before
# `test` so that `--target runtime` never runs the test suite.
FROM gradle:8.14-jdk21 AS build
WORKDIR /src/services/connector
COPY services/connector/settings.gradle.kts services/connector/build.gradle.kts services/connector/gradle.properties ./
COPY services/connector/core/build.gradle.kts core/
COPY services/connector/app/build.gradle.kts app/
# Resolve plugins and dependencies in their own layer so code changes reuse the cache.
RUN gradle :app:dependencies :core:dependencies --no-daemon -q > /dev/null 2>&1 || true
COPY contracts /src/contracts
COPY services/connector/core/src core/src
COPY services/connector/app/src app/src
RUN gradle :app:bootJar -x test --no-daemon -q

FROM eclipse-temurin:21-jre AS runtime
RUN useradd --system --uid 10001 app
WORKDIR /app
COPY --from=build /src/services/connector/app/build/libs/app.jar app.jar
USER 10001
EXPOSE 8081
ENTRYPOINT ["java", "-jar", "/app/app.jar"]

FROM build AS test
RUN gradle test --no-daemon
