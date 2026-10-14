# Spring Boot Engineering

## Purpose

Produce Spring Boot services that are correct, secure, observable, testable, and easy to
operate. Use this skill to implement new backend features or to review existing Spring Boot
code against a consistent engineering standard.

## Applicability

Apply when the task involves:

- Implementing or modifying REST/gRPC endpoints, services, or repositories in Spring Boot 3.x (Java 17+).
- Reviewing a pull request that touches Spring Boot application code or configuration.
- Adding validation, error handling, security, caching, or observability to a Spring service.

Do not apply to non-Spring Java libraries, Android code, or frontend work. For system-level
design decisions, combine with the `architecture-review` skill.

## Step-by-step workflow

1. **Understand the change.** Read the ticket and identify the API contract (request/response,
   status codes, error format), data model changes, and non-functional requirements (latency,
   throughput, security).
2. **Inspect the codebase conventions.** Identify package layout (feature-based vs. layer-based),
   web stack (Spring MVC vs. WebFlux), persistence (JPA, JDBC, R2DBC), build tool, and existing
   error-handling and test patterns. Follow them unless they violate the rules below.
3. **Design the API first.** Define request/response DTOs as Java `record`s, validation
   constraints, and error responses (RFC 9457 `ProblemDetail`). Update the OpenAPI spec if one exists.
4. **Implement thin controllers.** Controllers map HTTP to service calls and nothing else.
5. **Implement services** containing business logic, transaction boundaries, and orchestration.
6. **Implement persistence** with explicit queries, pagination, and indexes for new access paths.
7. **Add configuration** through typed `@ConfigurationProperties` with validation.
8. **Add observability**: structured logs, metrics, and tracing for new flows.
9. **Write tests** at the right level (unit, slice, integration) before marking the task done.
10. **Self-review** against the rules and acceptance criteria below; run the full build.

## Engineering rules

### Controller and service design

- Controllers are thin: no business logic, no repository access, no transaction management.
- Use constructor-based request/response DTOs (`record`); never expose JPA entities over HTTP.
- Return precise status codes: `201 Created` with `Location` for creation, `204` for deletes,
  `404` for missing resources, `409` for conflicts, `422`/`400` for validation failures.
- Services expose intention-revealing methods (`placeOrder`, not `save`). Keep them cohesive;
  split services that exceed one responsibility.
- Put `@Transactional` on service methods, not controllers or repositories; use
  `readOnly = true` for queries. Never call external HTTP services inside a DB transaction.
- Paginate all collection endpoints (`Pageable` or cursor-based); enforce a maximum page size.

### Validation

- Annotate request DTOs with Jakarta Bean Validation (`@NotBlank`, `@Size`, `@Email`, `@Positive`)
  and use `@Valid` on controller parameters; `@Validated` on classes for method-level validation.
- Validate business invariants in the service/domain layer, not only at the edge.
- Create custom constraint annotations for reusable rules instead of duplicating checks.
- Reject unknown enum values and malformed input with a clear `400` response.

### Exception handling

- Centralize error mapping in a single `@RestControllerAdvice` returning `ProblemDetail`
  (enable `spring.mvc.problemdetails.enabled=true`).
- Define a small hierarchy of domain exceptions (`NotFoundException`, `ConflictException`).
- Never leak stack traces, SQL, or internal class names to clients; log them server-side with a
  correlation ID instead.
- Do not catch and swallow exceptions; either handle meaningfully or propagate.

### Dependency injection

- Use constructor injection only (no field `@Autowired`); make dependencies `final`.
- Depend on interfaces at module boundaries; avoid circular dependencies (treat them as design bugs).
- Keep `@Configuration` classes focused; prefer `@Bean` methods for third-party objects.
- Avoid static state and service locators.

### Configuration management

- Use `@ConfigurationProperties` records with `@Validated` instead of scattered `@Value`.
- Externalize environment-specific values; use profiles sparingly (`local`, `test`, `prod`).
- Never commit secrets. Load them from environment variables or a secret manager
  (Vault, AWS Secrets Manager, Kubernetes Secrets).
- Provide sane defaults and fail fast at startup on invalid configuration.

### Reactive programming considerations

- Choose WebFlux only when the whole call chain is non-blocking (R2DBC, WebClient, reactive drivers).
- Never call blocking APIs (JDBC, `RestTemplate`, `Thread.sleep`, file I/O) on event-loop threads;
  if unavoidable, isolate with `Schedulers.boundedElastic()`.
- Never call `block()` inside reactive pipelines in production code.
- Handle errors with `onErrorResume`/`onErrorMap`, apply timeouts (`timeout()`) and bounded retries
  with backoff (`retryWhen(Retry.backoff(...))`).
- Propagate context (tracing, security) with Reactor `Context`; avoid `ThreadLocal`.
- With Java 21+, consider virtual threads (`spring.threads.virtual.enabled=true`) on Spring MVC as a
  simpler alternative to reactive code for I/O-bound workloads.

### Observability

- Use SLF4J with structured (JSON) logs in production; include trace and correlation IDs via MDC.
- Log at the right level: `ERROR` for actionable failures, `WARN` for degraded behaviour, `INFO` for
  business events, `DEBUG` for diagnostics. Never log secrets, tokens, or personal data.
- Expose Actuator `health`, `info`, and `prometheus` endpoints; secure the rest or disable them.
- Add Micrometer metrics for business operations (counters, timers with percentiles) and use
  Micrometer Tracing / OpenTelemetry for distributed traces.
- Implement liveness and readiness probes separately; readiness must reflect critical dependencies.

### Testing

- Unit-test services with JUnit 5 and Mockito; no Spring context for pure logic.
- Use slice tests: `@WebMvcTest` (controllers, validation, error mapping), `@DataJpaTest`
  (repositories), `@JsonTest` (serialization).
- Use `@SpringBootTest` + Testcontainers for integration tests against real databases/brokers.
- Use WireMock or MockWebServer for outbound HTTP; never call real third-party services in tests.
- Cover happy paths, validation failures, not-found, conflicts, and authorization failures.
- Keep tests deterministic: no sleeps, fixed clocks (`Clock` bean), isolated data.

### Security

- Use Spring Security with a `SecurityFilterChain` bean; deny by default and allow explicitly.
- Prefer OAuth2 Resource Server (JWT) for service APIs; validate issuer, audience, and expiry.
- Enforce authorization at method level (`@PreAuthorize`) for domain-sensitive operations.
- Use parameterized queries / JPA criteria only; never concatenate SQL.
- Configure CORS explicitly; keep CSRF enabled for browser session-based apps.
- Keep dependencies patched (Dependabot/Renovate, OWASP dependency-check).

### Performance

- Avoid N+1 queries: use fetch joins, `@EntityGraph`, or projections; verify with SQL logging in tests.
- Configure connection pools (HikariCP) and HTTP client pools with explicit timeouts.
- Cache read-heavy, rarely changing data with `@Cacheable` and explicit TTL/eviction.
- Use DTO projections for read models; avoid loading entire aggregates for list views.
- Measure before optimizing: use Actuator metrics, profiling, and load tests (Gatling, k6).

## Expected outputs

- Production code following the rules above, with DTOs, controller, service, and persistence changes.
- A `@RestControllerAdvice` mapping (new or updated) for any new error cases.
- Typed configuration properties for any new settings, with documented defaults.
- Tests: unit tests for services, slice tests for web/persistence, integration tests for critical flows.
- Updated API documentation (OpenAPI) and a short change summary noting risks and rollout notes.
- For reviews: a list of findings grouped by severity (blocker, major, minor, nit) with file/line
  references and concrete fix suggestions.

## Acceptance criteria

- [ ] Build passes with all tests green; no new compiler or static-analysis warnings.
- [ ] Controllers contain no business logic; no entities are exposed in the API.
- [ ] All inputs are validated; errors are returned as `ProblemDetail` with correct status codes.
- [ ] Only constructor injection is used; no secrets in code or committed config.
- [ ] New flows emit logs, metrics, and traces; no sensitive data is logged.
- [ ] Endpoints are protected by Spring Security with explicit authorization rules.
- [ ] No blocking calls on reactive threads (if WebFlux is used).
- [ ] Collection endpoints are paginated; no N+1 queries are introduced.
