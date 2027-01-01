# SDD Plan

Adapted from GitHub Spec Kit 1.5.1 (`speckit-plan`, MIT License) — see
`THIRD_PARTY_NOTICES.md`.

## Purpose

Turn the `spec.md` in `.sdd/features/<key>/` into an implementation plan written
in the Spec Kit plan format: `plan.md` plus the Phase 0 and Phase 1 design
artifacts (`research.md`, `data-model.md`, `contracts/`, `quickstart.md`). The
Spec Kit toolchain is not required: the template and workflow are embedded here.

## Applicability

Apply when the task involves:

- Writing the implementation plan and design artifacts for a feature that
  already has `.sdd/features/<key>/spec.md`, on its own or as a step of
  `sdd-impact-plan`.

Do not apply when no `spec.md` exists yet (run `sdd-specify` first), to task
generation (`sdd-tasks`), or to implementation — this skill writes design
documents only.

## Inputs

- Required: a feature directory key `<key>` whose `.sdd/features/<key>/spec.md`
  exists.
- Optional: extra technical context from the developer;
  `.sdd/features/<key>/graph-context.md` from `functional-graph` traversal, used
  to name real components in the plan.

## Step-by-step workflow

1. **Load context.** Read `.sdd/features/<key>/spec.md` and, when present,
   `graph-context.md` in the same directory. Write the embedded plan template
   below to `.sdd/features/<key>/plan.md` as the working document.
2. **Fill Technical Context.** Derive language, dependencies, storage, testing,
   platform, and constraints from the repository itself — read the build file
   and existing layout, do not guess. Anything still undecided is marked
   `NEEDS CLARIFICATION` and asked, not assumed; resolve each one in Phase 0.
3. **Constitution Check (gate).** If a constitution exists at
   `.sdd/constitution.md` or `.specify/memory/constitution.md`, derive the gates
   from it and evaluate the plan; ERROR on unjustified violations and record
   justified ones in Complexity Tracking. If neither file exists, write
   "No constitution found — check skipped" in the section, say so in the
   report, and continue.
4. **Phase 0 — Outline & Research.** For each `NEEDS CLARIFICATION` in Technical
   Context create a research task ("Research {unknown} for {feature context}");
   for each technology choice a best-practices task ("Find best practices for
   {tech} in {domain}"). Consolidate findings in `research.md` as
   `Decision / Rationale / Alternatives considered`. All `NEEDS CLARIFICATION`
   must be resolved — ask the developer when research cannot settle one.
5. **Phase 1 — Design & Contracts.**
   - Extract entities from the spec into `data-model.md`: fields,
     relationships, validation rules from the requirements, state transitions.
   - If the feature exposes interfaces, write them under `contracts/` in the
     format appropriate for the project (endpoints, command schemas, public API
     signatures, grammars). Skip for purely internal changes.
   - Write `quickstart.md`: runnable validation scenarios proving the feature
     works end-to-end — prerequisites, commands, expected outcomes. No
     implementation bodies.
   - Where `graph-context.md` or the functional graph names affected
     components, the plan cites them by symbol and `file:line`.
6. **Re-evaluate the Constitution Check** post-design (same rule as step 3 when
   no constitution exists).
7. **Report** the plan path and generated artifacts. The workflow ends here —
   task generation is `sdd-tasks`.

## plan.md template

Keep these headings, their order, and the gate markers exactly. The Source Code
tree in the delivered plan must use real repository paths with the Option
labels removed.

````markdown
# Implementation Plan: [FEATURE]

**Feature Directory**: `.sdd/features/[feature-key]` | **Date**: [DATE] | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `sdd-plan` skill; its definition describes the execution workflow.

## Summary

[Extract from feature spec: primary requirement + technical approach from research]

## Technical Context

<!--
  ACTION REQUIRED: Replace the content in this section with the technical details
  for the project. The structure here is presented in advisory capacity to guide
  the iteration process.
-->

**Language/Version**: [e.g., Python 3.11, Swift 5.9, Rust 1.75 or NEEDS CLARIFICATION]

**Primary Dependencies**: [e.g., FastAPI, UIKit, LLVM or NEEDS CLARIFICATION]

**Storage**: [if applicable, e.g., PostgreSQL, CoreData, files or N/A]

**Testing**: [e.g., pytest, XCTest, cargo test or NEEDS CLARIFICATION]

**Target Platform**: [e.g., Linux server, iOS 15+, WASM or NEEDS CLARIFICATION]

**Project Type**: [e.g., library/cli/web-service/mobile-app/compiler/desktop-app or NEEDS CLARIFICATION]

**Performance Goals**: [domain-specific, e.g., 1000 req/s, 10k lines/sec, 60 fps or NEEDS CLARIFICATION]

**Constraints**: [domain-specific, e.g., <200ms p95, <100MB memory, offline-capable or NEEDS CLARIFICATION]

**Scale/Scope**: [domain-specific, e.g., 10k users, 1M LOC, 50 screens or NEEDS CLARIFICATION]

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

[Gates determined based on constitution file]

## Project Structure

### Documentation (this feature)

```text
.sdd/features/[feature-key]/
├── plan.md              # This file (sdd-plan output)
├── research.md          # Phase 0 output (sdd-plan)
├── data-model.md        # Phase 1 output (sdd-plan)
├── quickstart.md        # Phase 1 output (sdd-plan)
├── contracts/           # Phase 1 output (sdd-plan)
└── tasks.md             # Phase 2 output (sdd-tasks - NOT created by sdd-plan)
```

### Source Code (repository root)
<!--
  ACTION REQUIRED: Replace the placeholder tree below with the concrete layout
  for this feature. Delete unused options and expand the chosen structure with
  real paths (e.g., apps/admin, packages/something). The delivered plan must
  not include Option labels.
-->

```text
# [REMOVE IF UNUSED] Option 1: Single project (DEFAULT)
src/
├── models/
├── services/
├── cli/
└── lib/

tests/
├── contract/
├── integration/
└── unit/

# [REMOVE IF UNUSED] Option 2: Web application (when "frontend" + "backend" detected)
backend/
├── src/
│   ├── models/
│   ├── services/
│   └── api/
└── tests/

frontend/
├── src/
│   ├── components/
│   ├── pages/
│   └── services/
└── tests/

# [REMOVE IF UNUSED] Option 3: Mobile + API (when "iOS/Android" detected)
api/
└── [same as backend above]

ios/ or android/
└── [platform-specific structure: feature modules, UI flows, platform tests]
```

**Structure Decision**: [Document the selected structure and reference the real
directories captured above]

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| [e.g., 4th project] | [current need] | [why 3 projects insufficient] |
| [e.g., Repository pattern] | [specific problem] | [why direct DB access insufficient] |
````

## Engineering rules

- ERROR on gate failures or unresolved clarifications; ask the developer rather
  than guessing when neither the spec, the repo, nor research can decide.
- Technical Context and the structure tree come from the real repository —
  build files, existing directories, framework versions — never placeholders
  shipped to the developer.
- Affected components cite functional-graph nodes with `file:line` where known.
- Use absolute paths for filesystem operations; use project-relative paths in
  the documents.
- Do not run Spec Kit scripts, hooks, or the `specify` CLI, and do not create
  branches. The only writes are under `.sdd/features/<key>/`.
- Do not implement; stop after Phase 1 design.

## Expected outputs

- `.sdd/features/<key>/plan.md` in the template format above.
- `.sdd/features/<key>/research.md`, `data-model.md`, `quickstart.md`, and
  `contracts/` when the feature has external interfaces.
- A printed summary: plan path, artifacts produced, constitution status
  (checked or skipped).

## Acceptance criteria

- [ ] `plan.md` preserves every template heading, in order, including the
  Constitution Check gate wording.
- [ ] Technical Context came from the repo; every `NEEDS CLARIFICATION` was
  resolved or asked about.
- [ ] The constitution was applied when present, or the skip was stated.
- [ ] Phase 0 and Phase 1 artifacts exist where applicable and reference real
  paths and components.
- [ ] No Spec Kit scripts, hooks, or CLI were invoked; no production code was
  written.
