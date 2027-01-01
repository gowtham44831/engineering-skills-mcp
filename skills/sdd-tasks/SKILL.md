# SDD Tasks

Adapted from GitHub Spec Kit 1.5.1 (`speckit-tasks`, MIT License) — see
`THIRD_PARTY_NOTICES.md`.

## Purpose

Turn the design documents in `.sdd/features/<key>/` (`plan.md`, `spec.md`, and
the optional `research.md`, `data-model.md`, `contracts/`, `quickstart.md`) into
an actionable, dependency-ordered `tasks.md` in the Spec Kit tasks format. The
Spec Kit toolchain is not required: the template and rules are embedded here.

## Applicability

Apply when the task involves:

- Generating `tasks.md` for a feature that already has `plan.md` and `spec.md`
  under `.sdd/features/<key>/`, on its own or as a step of `sdd-impact-plan`.

Do not apply when `plan.md` or `spec.md` is missing (run `sdd-specify` and
`sdd-plan` first) or to executing the tasks — this skill only writes the task
list.

## Inputs

- Required: a feature directory key `<key>` whose `.sdd/features/<key>/`
  contains `plan.md` and `spec.md`.
- Optional: `graph-context.md` in the same directory — tasks name the real
  files and components the graph identified.

## Step-by-step workflow

1. **Load design documents** from `.sdd/features/<key>/`:
   - Required: `plan.md` (tech stack, libraries, structure), `spec.md` (user
     stories with priorities).
   - Optional: `data-model.md` (entities), `contracts/` (interface contracts),
     `research.md` (decisions), `quickstart.md` (validation scenarios),
     `graph-context.md` (affected components with `file:line`).
   - If a constitution exists at `.sdd/constitution.md` or
     `.specify/memory/constitution.md`, load it for project principles and
     governance constraints; otherwise continue without one.
   - Not every feature has every document — generate tasks from what exists.
2. **Execute task generation:**
   - Extract tech stack, libraries, and project structure from `plan.md`.
   - Extract user stories with priorities (P1, P2, P3...) from `spec.md`.
   - Map entities and constrained fields from `data-model.md`, and interface
     contracts from `contracts/`, to the user stories they serve.
   - Extract setup decisions from `research.md`.
   - Generate tasks organized by user story (rules below), the dependency
     graph, parallel execution examples, and the implementation strategy.
   - Every task names real files — the paths from `plan.md`'s structure and the
     components cited in `graph-context.md` (`file:line` where known), never
     placeholder trees.
   - If `data-model.md` has constrained fields, every constrained field gets an
     explicit `data-model.md` + `Entity.field` citation in at least one
     implementing task; fix missing or unresolved citations before writing.
3. **Write `tasks.md`** using the embedded template structure below: feature
   name, Phase 1 Setup, Phase 2 Foundational, one phase per user story in
   priority order, a final Polish phase, dependencies, parallel examples, and
   the implementation strategy. Replace all sample tasks.
4. **Validate** that every task follows the checklist format and each user
   story is independently testable.
5. **Report** the tasks.md path, total task count, count per story, parallel
   opportunities, independent test criteria per story, and the suggested MVP
   scope (typically User Story 1). The workflow ends here — implementation is a
   separate, later decision.

## tasks.md template

Keep these headings, their order, the `T###`/`[P]`/`[USn]` ID formats, and the
checkpoint markers exactly. The sample tasks inside are illustrative and are
always replaced.

````markdown
---

description: "Task list template for feature implementation"

---

# Tasks: [FEATURE NAME]

**Input**: Design documents from `.sdd/features/[feature-key]/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: The examples below include test tasks. Tests are OPTIONAL - only include them if explicitly requested in the feature specification.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/`, `tests/` at repository root
- **Web app**: `backend/src/`, `frontend/src/`
- **Mobile**: `api/src/`, `ios/src/` or `android/src/`
- Paths shown below assume single project - adjust based on plan.md structure

<!--
  ============================================================================
  IMPORTANT: The tasks below are SAMPLE TASKS for illustration purposes only.

  The sdd-tasks skill MUST replace these with actual tasks based on:
  - User stories from spec.md (with their priorities P1, P2, P3...)
  - Feature requirements from plan.md
  - Entities from data-model.md
  - Endpoints from contracts/

  Tasks MUST be organized by user story so each story can be:
  - Implemented independently
  - Tested independently
  - Delivered as an MVP increment

  DO NOT keep these sample tasks in the generated tasks.md file.
  ============================================================================
-->

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [ ] T001 Create project structure per implementation plan
- [ ] T002 Initialize [language] project with [framework] dependencies
- [ ] T003 [P] Configure linting and formatting tools

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

Examples of foundational tasks (adjust based on your project):

- [ ] T004 Setup database schema and migrations framework
- [ ] T005 [P] Implement authentication/authorization framework
- [ ] T006 [P] Setup API routing and middleware structure
- [ ] T007 Create base models/entities that all stories depend on
- [ ] T008 Configure error handling and logging infrastructure
- [ ] T009 Setup environment configuration management

**Checkpoint**: Foundation ready - user story implementation can now begin in parallel

---

## Phase 3: User Story 1 - [Title] (Priority: P1) 🎯 MVP

**Goal**: [Brief description of what this story delivers]

**Independent Test**: [How to verify this story works on its own]

### Tests for User Story 1 (OPTIONAL - only if tests requested) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T010 [P] [US1] Contract test for [endpoint] in tests/contract/test_[name].py
- [ ] T011 [P] [US1] Integration test for [user journey] in tests/integration/test_[name].py

### Implementation for User Story 1

- [ ] T012 [P] [US1] Create [Entity1] model in src/models/[entity1].py
- [ ] T013 [P] [US1] Create [Entity2] model in src/models/[entity2].py
- [ ] T014 [US1] Implement [Service] in src/services/[service].py (depends on T012, T013)
- [ ] T015 [US1] Implement [endpoint/feature] in src/[location]/[file].py
- [ ] T016 [US1] Add validation and error handling
- [ ] T017 [US1] Add logging for user story 1 operations

**Checkpoint**: At this point, User Story 1 should be fully functional and testable independently

---

## Phase 4: User Story 2 - [Title] (Priority: P2)

**Goal**: [Brief description of what this story delivers]

**Independent Test**: [How to verify this story works on its own]

### Tests for User Story 2 (OPTIONAL - only if tests requested) ⚠️

- [ ] T018 [P] [US2] Contract test for [endpoint] in tests/contract/test_[name].py
- [ ] T019 [P] [US2] Integration test for [user journey] in tests/integration/test_[name].py

### Implementation for User Story 2

- [ ] T020 [P] [US2] Create [Entity] model in src/models/[entity].py
- [ ] T021 [US2] Implement [Service] in src/services/[service].py
- [ ] T022 [US2] Implement [endpoint/feature] in src/[location]/[file].py
- [ ] T023 [US2] Integrate with User Story 1 components (if needed)

**Checkpoint**: At this point, User Stories 1 AND 2 should both work independently

---

## Phase 5: User Story 3 - [Title] (Priority: P3)

**Goal**: [Brief description of what this story delivers]

**Independent Test**: [How to verify this story works on its own]

### Tests for User Story 3 (OPTIONAL - only if tests requested) ⚠️

- [ ] T024 [P] [US3] Contract test for [endpoint] in tests/contract/test_[name].py
- [ ] T025 [P] [US3] Integration test for [user journey] in tests/integration/test_[name].py

### Implementation for User Story 3

- [ ] T026 [P] [US3] Create [Entity] model in src/models/[entity].py
- [ ] T027 [US3] Implement [Service] in src/services/[service].py
- [ ] T028 [US3] Implement [endpoint/feature] in src/[location]/[file].py

**Checkpoint**: All user stories should now be independently functional

---

[Add more user story phases as needed, following the same pattern]

---

## Phase N: Polish & Cross-Cutting Concerns

**Purpose**: Improvements that affect multiple user stories

- [ ] TXXX [P] Documentation updates in docs/
- [ ] TXXX Code cleanup and refactoring
- [ ] TXXX Performance optimization across all stories
- [ ] TXXX [P] Additional unit tests (if requested) in tests/unit/
- [ ] TXXX Security hardening
- [ ] TXXX Run quickstart.md validation

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
- **User Stories (Phase 3+)**: All depend on Foundational phase completion
  - User stories can then proceed in parallel (if staffed)
  - Or sequentially in priority order (P1 → P2 → P3)
- **Polish (Final Phase)**: Depends on all desired user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 2 (P2)**: Can start after Foundational (Phase 2) - May integrate with US1 but should be independently testable
- **User Story 3 (P3)**: Can start after Foundational (Phase 2) - May integrate with US1/US2 but should be independently testable

### Within Each User Story

- Tests (if included) MUST be written and FAIL before implementation
- Models before services
- Services before endpoints
- Core implementation before integration
- Story complete before moving to next priority

### Parallel Opportunities

- All Setup tasks marked [P] can run in parallel
- All Foundational tasks marked [P] can run in parallel (within Phase 2)
- Once Foundational phase completes, all user stories can start in parallel (if team capacity allows)
- All tests for a user story marked [P] can run in parallel
- Models within a story marked [P] can run in parallel
- Different user stories can be worked on in parallel by different team members

---

## Parallel Example: User Story 1

```bash
# Launch all tests for User Story 1 together (if tests requested):
Task: "Contract test for [endpoint] in tests/contract/test_[name].py"
Task: "Integration test for [user journey] in tests/integration/test_[name].py"

# Launch all models for User Story 1 together:
Task: "Create [Entity1] model in src/models/[entity1].py"
Task: "Create [Entity2] model in src/models/[entity2].py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL - blocks all stories)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: Test User Story 1 independently
5. Deploy/demo if ready

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → Deploy/Demo (MVP!)
3. Add User Story 2 → Test independently → Deploy/Demo
4. Add User Story 3 → Test independently → Deploy/Demo
5. Each story adds value without breaking previous stories

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together
2. Once Foundational is done:
   - Developer A: User Story 1
   - Developer B: User Story 2
   - Developer C: User Story 3
3. Stories complete and integrate independently

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story should be independently completable and testable
- Verify tests fail before implementing
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Avoid: vague tasks, same file conflicts, cross-story dependencies that break independence
````

## Task generation rules

**Tasks MUST be organized by user story** to enable independent implementation
and testing. **Tests are OPTIONAL** — generate test tasks only when the spec or
the developer asks for them.

### Checklist format (required)

Every task MUST strictly follow this format:

```text
- [ ] [TaskID] [P?] [Story?] Description with file path
```

1. **Checkbox**: always start with `- [ ]`.
2. **Task ID**: sequential (`T001`, `T002`, `T003`...) in execution order.
3. **[P] marker**: only when parallelizable (different files, no dependencies
   on incomplete tasks).
4. **[Story] label**: required for user story phase tasks only — `[US1]`,
   `[US2]`, `[US3]`... Setup, Foundational, and Polish phases carry no label.
5. **Description**: clear action with the exact file path.

### Task organization

- Each user story (P1, P2, P3...) gets its own phase; map models, services,
  interfaces/UI, and (when requested) tests to their story, and mark story
  dependencies — most stories should be independent.
- Map each interface contract to the story it serves; with tests requested,
  contract tests come before implementation inside that story's phase.
- `data-model.md` is the canonical source for field constraints, including
  constraints encoded in field types. Cite constrained fields explicitly as
  `data-model.md` + `Entity.field` in the implementing task; do not restate
  unchanged constraints, and never contradict the canonical definition.
- Shared infrastructure goes to Setup (Phase 1); blocking prerequisites to
  Foundational (Phase 2); story-specific setup stays inside that story's phase.
- Within a story: tests (if included) → models → services → endpoints →
  integration; each phase must be a complete, independently testable increment.

## Engineering rules

- Tasks name real components and file paths from `plan.md` and
  `graph-context.md`, with `file:line` where the graph provides one — a task
  must be executable without further exploration.
- Each task is specific enough to complete from the feature's design documents
  alone, without copying those documents into task descriptions.
- Do not run Spec Kit scripts, hooks, or the `specify` CLI. The only write is
  `.sdd/features/<key>/tasks.md`.
- Do not implement; the workflow stops at the generated `tasks.md`.

## Expected outputs

- `.sdd/features/<key>/tasks.md` in the template format above.
- A printed summary: task counts (total and per story), parallel opportunities,
  independent test criteria, suggested MVP scope.

## Acceptance criteria

- [ ] `tasks.md` preserves every template heading, in order, with all sample
  tasks replaced.
- [ ] Every task matches `- [ ] T### [P?] [USn?] description with file path`.
- [ ] One phase per user story in priority order; each story is independently
  testable.
- [ ] Dependencies, parallel examples, and the implementation strategy are
  present.
- [ ] No Spec Kit scripts, hooks, or CLI were invoked; no production code was
  written.
