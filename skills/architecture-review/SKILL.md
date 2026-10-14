# Architecture Review

## Purpose

Evaluate the architecture of a distributed system or a proposed design change and produce a
clear, evidence-based assessment of its fitness for the stated requirements, with prioritized
risks, recommendations, and recorded decisions.

## Applicability

Apply when the task involves:

- Reviewing a design document, RFC, or proposal before implementation.
- Assessing an existing system's scalability, reliability, or security posture.
- Evaluating a significant change: new service, datastore, messaging pattern, or cloud migration.
- Writing or reviewing Architecture Decision Records (ADRs).

Do not apply to line-level code reviews (use a language-specific skill such as `spring-boot`)
or to purely operational incident response.

## Step-by-step workflow

1. **Establish context.** Identify the business goal, stakeholders, scope, constraints (budget,
   team skills, deadlines, compliance), and what decision the review must inform.
2. **Analyze requirements.** Extract functional requirements and quantify non-functional ones
   (see below). Mark assumptions explicitly and ask for missing numbers.
3. **Model the system.** Produce or validate a C4-style context and container view: components,
   data stores, external dependencies, trust boundaries, and synchronous vs. asynchronous flows.
4. **Trace critical flows.** Walk through the top user journeys and write paths end-to-end,
   noting latency budgets, consistency needs, and failure handling at each hop.
5. **Assess each quality attribute** using the checklists below.
6. **Enumerate failure modes** and evaluate blast radius, detection, and recovery.
7. **Evaluate tradeoffs and alternatives.** For each major decision, compare at least two options.
8. **Prioritize findings** by risk (likelihood x impact) and produce recommendations.
9. **Record decisions** as ADRs and list open questions with owners.

## Engineering rules

### Requirements analysis

- Quantify NFRs: peak and average throughput, p50/p95/p99 latency targets, availability SLO
  (e.g. 99.9%), RPO/RTO, data volume and growth, retention, and regulatory requirements.
- Distinguish hard constraints from preferences; challenge requirements that drive large cost.
- Identify read/write ratios, traffic patterns (spiky, diurnal), and multi-region needs.
- Every finding must trace back to a requirement or a stated risk.

### Scalability

- Identify the bottleneck for each critical flow (CPU, memory, I/O, database, locks, third parties).
- Prefer stateless services that scale horizontally; externalize session state.
- Check data partitioning/sharding strategy, hot keys, and fan-out amplification.
- Verify caching strategy (what, where, TTL, invalidation, stampede protection).
- Use asynchronous processing and queues to absorb bursts; apply backpressure and rate limits.
- Require capacity estimates with headroom and a load-testing plan.

### Reliability

- Remove single points of failure; check redundancy across availability zones.
- Every remote call needs timeouts, bounded retries with exponential backoff and jitter, and
  idempotency where retries are possible.
- Use circuit breakers and bulkheads to contain failing dependencies; define graceful degradation.
- Verify health checks, readiness gating, and safe deployment strategies (canary, blue/green,
  feature flags, automated rollback).
- Confirm backup, restore, and disaster recovery procedures are tested against RPO/RTO.

### Security

- Map trust boundaries and perform lightweight threat modeling (STRIDE) on critical flows.
- Require authentication and authorization on every entry point; least privilege for services
  (workload identity, scoped credentials).
- Encrypt data in transit (TLS) and at rest; manage secrets in a secret manager with rotation.
- Validate input at boundaries; protect against injection, SSRF, and deserialization attacks.
- Ensure audit logging for sensitive operations and compliance with data residency/privacy rules.

### Data consistency

- For each data flow, state the required consistency (strong, read-your-writes, eventual) and why.
- Avoid distributed transactions across services; use sagas with compensations or the
  transactional outbox pattern for reliable event publication.
- Require idempotent consumers and deduplication for at-least-once messaging.
- Define ordering guarantees, schema evolution strategy (backward/forward compatibility), and
  ownership: one service owns each dataset.
- Check concurrency control (optimistic locking, conditional writes) for contended entities.

### Observability

- Require structured logs, RED/USE metrics, and distributed tracing with propagated context.
- Define SLIs/SLOs and alerting on symptoms (error rate, latency) with runbooks.
- Ensure dashboards exist for each critical flow and dependency.
- Verify correlation IDs flow through asynchronous boundaries (queues, events).

### Failure modes

- For each component and dependency, document: failure scenario, impact/blast radius, detection,
  mitigation, and recovery. Include partial failures, slow dependencies, network partitions,
  poison messages, retry storms, clock skew, and quota exhaustion.
- Verify the system fails safe (no data corruption, no security bypass) under failure.
- Recommend chaos/fault-injection tests for the highest-risk scenarios.

### Tradeoffs

- Make tradeoffs explicit: consistency vs. availability, latency vs. cost, simplicity vs.
  flexibility, build vs. buy, managed vs. self-hosted.
- Prefer the simplest architecture that meets the requirements; justify added complexity
  (microservices, event sourcing, multi-region) with concrete requirements.
- Consider operational cost and team capability, not only technical merit.
- Evaluate reversibility: favour decisions that are cheap to change later.

### Architecture decision records

- Write one ADR per significant decision using: Title, Status (proposed/accepted/superseded),
  Context, Decision, Alternatives considered, Consequences (positive and negative).
- Keep ADRs short, versioned with the code (`docs/adr/NNNN-title.md`), and immutable once
  accepted; supersede rather than edit.
- Link ADRs to the requirements and findings that motivated them.

## Expected outputs

1. **Summary**: overall assessment (ready / ready with conditions / not ready) in a few sentences.
2. **Context and requirements**: quantified NFRs and explicit assumptions.
3. **Architecture overview**: component/flow description or diagram (Mermaid/C4).
4. **Findings table**: ID, area, description, risk (high/medium/low), evidence, recommendation.
5. **Failure mode analysis** for critical components and dependencies.
6. **Tradeoff analysis** for major decisions with alternatives.
7. **ADRs** (drafted or reviewed) for significant decisions.
8. **Open questions and next steps** with owners.

## Acceptance criteria

- [ ] Non-functional requirements are quantified, or missing values are listed as open questions.
- [ ] Every critical flow has been traced end-to-end with failure handling identified.
- [ ] Scalability, reliability, security, data consistency, and observability are each assessed.
- [ ] Each finding has a risk rating, evidence, and an actionable recommendation.
- [ ] Major decisions include at least one alternative and explicit tradeoffs.
- [ ] Significant decisions are captured as ADRs.
- [ ] The overall verdict is stated clearly with any conditions for approval.
