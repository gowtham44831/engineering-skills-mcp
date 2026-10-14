# Karate API Testing

## Purpose

Create maintainable, reliable, and fast API test suites with the Karate framework that validate
API contracts and behaviour, run in CI, and produce actionable reports.

## Applicability

Apply when the task involves:

- Writing new Karate feature files for REST, GraphQL, or SOAP APIs.
- Building or extending API regression suites.
- Generating tests from an OpenAPI specification or from existing API behaviour.
- Reviewing or refactoring an existing Karate test project.

Do not apply to unit tests inside application code, UI-only end-to-end tests, or load testing
(use Gatling/k6, optionally via `karate-gatling`, for the latter).

## Step-by-step workflow

1. **Collect the contract.** Obtain the OpenAPI spec or API documentation; list endpoints, methods,
   status codes, auth requirements, and error formats in scope.
2. **Plan coverage.** For each endpoint, list happy paths, validation errors, auth failures,
   not-found, conflict, and boundary cases. Tag each planned scenario (`@smoke`, `@regression`).
3. **Set up configuration.** Create or update `karate-config.js` with per-environment base URLs and
   credentials read from environment variables / system properties.
4. **Create reusable building blocks.** Auth helpers, data builders, and schema definitions.
5. **Write feature files** following the organization and assertion rules below.
6. **Run locally** against a non-production environment; make tests independent and re-runnable.
7. **Integrate into CI** with tag-based selection, parallel execution, and report publishing.
8. **Review** against the acceptance criteria; remove flaky waits and duplicated logic.

## Engineering rules

### Feature file organization

- Organize by business domain/resource: `src/test/java/<domain>/<resource>/*.feature`.
- One feature per resource or capability; one scenario per behaviour; scenario names state the
  expected outcome ("Create order returns 201 and the order id").
- Keep shared helpers in `common/` (e.g. `common/auth.feature`, `common/schemas/*.json`).
- Use `Background` only for setup shared by every scenario in the file (base URL, auth header).
- Use a single JUnit 5 runner class with `Runner.path(...).tags(...).parallel(n)` for CI.

### API contract validation

- Validate full response shapes with fuzzy matchers: `match response == { id: '#uuid', name: '#string', total: '#number', items: '#[] #object' }`.
- Store reusable schemas in JSON files and reference them: `match response == read('classpath:common/schemas/order.json')`.
- Assert status codes explicitly on every request (`Then status 201`).
- Validate headers that are part of the contract (`Content-Type`, `Location`, caching headers).
- Validate error responses (structure and codes) as rigorously as success responses.
- Where an OpenAPI spec exists, keep schemas in sync with it; flag spec/behaviour drift as a defect.

### Test data management

- Each scenario creates the data it needs and cleans it up (or uses unique identifiers) so tests
  can run in parallel and in any order.
- Generate unique values with JavaScript helpers (`java.util.UUID.randomUUID()`), not hardcoded IDs.
- Keep payload templates in JSON files and override fields per scenario (`set` / `merge`).
- Use `Scenario Outline` with `Examples` (or external CSV/JSON) for data-driven cases.
- Never depend on pre-existing production data; never run destructive tests against production.

### Authentication

- Obtain tokens once per run with `karate.callSingle('classpath:common/auth.feature', config)`.
- Read credentials from environment variables or CI secrets in `karate-config.js`; never commit them.
- Configure headers globally with `karate.configure('headers', { Authorization: 'Bearer ' + token })`.
- Include negative auth scenarios: missing token (401), invalid/expired token (401), insufficient
  permissions (403).
- Mask secrets in logs (`configure logPrettyRequest`, custom log masking via `karate.configure('logModifier', ...)`).

### Regression suites

- Tag scenarios: `@smoke` (critical paths, minutes), `@regression` (full suite), `@ignore` (helpers),
  plus domain tags (`@orders`). Never leave tests permanently disabled without a linked ticket.
- Smoke runs on every commit/deploy; full regression nightly and before releases.
- Track and fix flaky tests immediately; quarantine with a tag and ticket only as a last resort.
- Keep regression runtime bounded with parallel execution and independent scenarios.

### Reusable scenarios

- Extract repeated flows (login, create-resource) into callable features tagged `@ignore`.
- Pass inputs explicitly and return outputs via variables: `def result = call read('create-order.feature') { customerId: '#(customerId)' }`.
- Use JavaScript functions in `karate-config.js` or `*.js` files for utilities (dates, signatures).
- Prefer `call` for per-scenario setup and `callSingle`/`callonce` for expensive one-time setup.

### Assertions

- Prefer `match ==` for exact structure and `match contains` only when extra fields are acceptable.
- Use `match each` for collections and fuzzy markers (`#notnull`, `#regex`, `#? _ > 0`).
- Assert business values, not just types (e.g. totals, state transitions).
- Avoid conditional logic in assertions; split into separate scenarios instead.
- Never use fixed sleeps; use `retry until` for eventually consistent operations with bounded
  `configure retry = { count: 10, interval: 1000 }`.

### Reporting

- Publish Karate HTML reports (`target/karate-reports`) and JUnit XML as CI artifacts.
- Generate Cucumber JSON for aggregated dashboards when required.
- Ensure failure output includes request/response details with secrets masked.

### CI integration

- Run with Maven/Gradle: `mvn test -Dkarate.env=staging -Dkarate.options="--tags @smoke"`.
- Parameterize environment via `karate.env`; inject secrets from the CI secret store.
- Run in parallel (`parallel(5)` or more) and fail the build on any test failure.
- Gate deployments on smoke results; run full regression on schedule and pre-release.

## Expected outputs

- Feature files organized by domain with tagged, independent scenarios.
- Updated `karate-config.js` with environment configuration and secret-free defaults.
- Reusable helper features, JSON schemas, and payload templates.
- A runner class configured for parallel execution with tag filtering.
- CI configuration (or instructions) for running smoke and regression suites and publishing reports.
- A coverage summary: endpoints and scenarios covered, and known gaps.

## Acceptance criteria

- [ ] Every request asserts a status code and validates the response body against a schema or exact match.
- [ ] Positive, negative, validation, and auth scenarios exist for each endpoint in scope.
- [ ] No credentials or environment-specific secrets are committed.
- [ ] Scenarios are independent, parallel-safe, and re-runnable without manual cleanup.
- [ ] No fixed sleeps; eventual consistency uses bounded `retry until`.
- [ ] Suites are tagged (`@smoke`, `@regression`) and runnable from CI with reports published.
- [ ] The full suite passes locally and in CI against a non-production environment.
