# Functional Graph

## Purpose

Build a functional graph of the current repository — what the system does, not just
which file imports which — by merging three sources: Graphify's repository map,
Joern's code property graph, and explicit framework rules. The graph is the shared
evidence base for `sdd-impact-plan`, `performance-analysis`, and `memory-analysis`.

## Applicability

Apply when the task involves:

- Any skill that consumes the functional graph (`sdd-impact-plan`,
  `performance-analysis`, `memory-analysis`), or a direct request for a
  graph-backed map of the repository.
- Refreshing a stale graph after the repository changed.

Do not apply when the developer only wants a quick read of a few files, or when
`sdd-prerequisites` has not run — missing tools must be resolved first, never
worked around with grep.

## Step-by-step workflow

1. **Prerequisites.** Call the MCP `get_skill` tool with `skill_id`
   `sdd-prerequisites` and follow it. If it stops for a missing tool, stop here
   too; the saved pending request will resume this one.
2. **Reuse or rebuild.** Run `SHA=$(git rev-parse HEAD)`. If
   `.sdd/graphs/$SHA/functional-graph.json` exists and `git status --porcelain`
   is empty, reuse it and stop. Otherwise note the dirty state and rebuild.
3. **Prepare directories.** `mkdir -p .sdd/graphs/$SHA .sdd/joern`. Add these to
   the repository's `.gitignore` if absent: `.sdd/graphs/`, `.sdd/reports/`,
   `graphify-out/`.
4. **Graphify, code-only.** Run `graphify extract . --code-only` — local
   tree-sitter extraction, no API key, nothing leaves the machine. Copy
   `graphify-out/graph.json` and `graphify-out/GRAPH_REPORT.md` into
   `.sdd/graphs/$SHA/`. For refreshes prefer `graphify update .`.
5. **Joern CPG.** Run `joern-parse <source-root> --output .sdd/graphs/$SHA/cpg.bin`.
   Choose the source root deliberately: the repo root for small repos; only the
   source directories of in-scope modules (`src/main/java` of the affected Maven
   or Gradle modules) for large ones.
6. **Query the CPG.** Write the script below to `.sdd/joern/export.sc` with the
   real `$SHA` substituted, then run `joern --script .sdd/joern/export.sc`. It
   writes `.sdd/graphs/$SHA/joern.tsv`. Do not export the whole CPG — it can be
   very large. If the script errors on a property name, open `joern`
   interactively, inspect the node (e.g. `cpg.annotation.head`), and adjust the
   script rather than dropping the query.
7. **Optional orientation.** Run `explainthisrepo . --detailed` only if the
   developer confirmed that source code may be sent to that LLM provider. Treat
   its output as background, never as evidence of impact.
8. **Merge** the TSV rows, `graph.json`, and framework-rule derivations into
   `functional-graph.json` and a readable `functional-graph.md` with Mermaid
   diagrams of the main flows (schema below). Read the source line for each
   `ANNOTATION` row to extract real endpoint paths, topic names, bean URLs and
   config keys.
9. **Write `.sdd/graphs/$SHA/manifest.json`**: commit SHA, dirty flag, tool
   versions (from `sdd-prerequisites` or `.sdd/tools.lock`), timestamp.
10. **List blind spots** at the end of `functional-graph.md`: what static
    analysis could not confirm (see rules below).

## Embedded Joern query script (`.sdd/joern/export.sc`)

Tailored to Java/JVM sources (javasrc2cpg via `joern-parse`); adapt the annotation
names for other stacks. Each row is tab-separated: `KIND` then columns.

```scala
importCpg(".sdd/graphs/<SHA>/cpg.bin")

val out = new java.io.PrintWriter(".sdd/graphs/<SHA>/joern.tsv")
def emit(cols: Any*): Unit = out.println(cols.map(String.valueOf).mkString("\t"))

// Node inventory: every method
cpg.method.l.foreach(m =>
  emit("METHOD", m.fullName, m.filename, m.lineNumber.getOrElse("")))

// Call edges: enclosing method -> declared callee.
// "resolved" means Joern resolved the target; "unresolved" stays inferred.
cpg.call.l.foreach(c =>
  emit("CALL", c.method.fullName, c.methodFullName, c.filename,
       c.lineNumber.getOrElse(""), if (c.callee.nonEmpty) "resolved" else "unresolved"))

// Framework annotations with their code, e.g. @GetMapping("/x"),
// @KafkaListener("orders"), @FeignClient(name = "billing"), @Value("${k}")
cpg.annotation.name(
  "GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping|" +
  "Scheduled|KafkaListener|JmsListener|RabbitListener|EventListener|StreamListener|" +
  "FeignClient|Autowired|Inject|Value|ConfigurationProperties|Table|Entity"
).l.foreach(a =>
  emit("ANNOTATION", a.name, a.code, a.filename, a.lineNumber.getOrElse("")))

// Stereotyped types: beans, controllers, entities
cpg.typeDecl.annotation.name(
  "Component|Service|Repository|Controller|RestController|Configuration|Entity"
).l.foreach(t =>
  emit("TYPE", t.fullName, t.annotation.name.l.mkString(","), t.filename.getOrElse("")))

// Repository interfaces/classes (Spring Data and relatives)
cpg.typeDecl.inheritsFromTypeFullName(".*Repository").l.foreach(t =>
  emit("REPOSITORY", t.fullName, t.filename.getOrElse("")))

// Test methods
cpg.method.annotation.name("Test").l.foreach(m =>
  emit("TEST", m.fullName, m.filename, m.lineNumber.getOrElse("")))

out.close()
```

## functional-graph.json schema

```json
{
  "version": 1,
  "commit": "<sha>",
  "generated_by": {"graphify": "<ver>", "joern": "<ver>"},
  "nodes": [
    {"id": "method:com.acme.orders.OrderService.place",
     "type": "service_method",
     "name": "com.acme.orders.OrderService.place",
     "file": "src/main/java/com/acme/orders/OrderService.java", "line": 42}
  ],
  "edges": [
    {"from": "method:...", "to": "method:...", "type": "calls",
     "source": "joern", "confidence": "confirmed"}
  ]
}
```

- Node types: `entry_point` (HTTP endpoint, message consumer, scheduled job, CLI),
  `service_method`, `repository_method`, `database_table`, `external_api`,
  `topic_or_queue`, `config_key`, `test`.
- Edge types: `calls`, `reads`, `writes`, `publishes`, `consumes`,
  `configured_by`, `tested_by`.
- Every node: stable id, fully qualified name, file, line.
- Every edge: `source` (`joern`, `graphify`, or `framework-rule`) and
  `confidence` (`confirmed` or `inferred`). Joern `resolved` calls and Graphify
  `EXTRACTED` edges are `confirmed`; everything else is `inferred`.

## Framework rules (Java/Spring)

Static analysis misses dependency injection, interface dispatch, reflection, AOP
proxies, generated code, and messaging. Add these as `framework-rule` edges and
mark them `inferred` unless source inspection confirms them:

- `@Autowired` / `@Inject` / constructor parameters of a bean type → `calls` from
  consumer methods to that bean's methods; choose the sole bean implementing an
  interface, and flag ambiguity when several match.
- `*Mapping` annotations → `entry_point` nodes; `@KafkaListener`/`@JmsListener`/
  `@RabbitListener` → `topic_or_queue` nodes with `consumes` edges; producers
  (`KafkaTemplate.send` etc.) → `publishes`.
- Spring Data repositories → `repository_method` nodes; derived query methods
  imply `reads`/`writes` to their `@Entity`'s `database_table`.
- `@FeignClient` → `external_api` nodes; `@Value` and `@ConfigurationProperties`
  → `config_key` nodes with `configured_by` edges.
- Methods called only from `TEST` methods → `tested_by` edges.
- Add equivalent rules for other frameworks actually present in the repo
  (Quarkus, Micronaut, gRPC, etc.); do not apply Spring rules blindly.

## Engineering rules

- Where tools disagree about a relationship, trust Joern and the source over
  Graphify's inferred edges; open the file and check.
- Never invent edges, nodes, or annotation names. If a query could not run, say
  so in `functional-graph.md`.
- Do not send code to external services without the developer's explicit
  approval (covers `explainthisrepo` and Graphify's non-code semantic pass).
- Keep `.sdd/graphs/` and `graphify-out/` out of version control.

## Expected outputs

- `.sdd/graphs/<sha>/`: `graph.json`, `GRAPH_REPORT.md`, `cpg.bin`, `joern.tsv`,
  `functional-graph.json`, `functional-graph.md`, `manifest.json`.
- `functional-graph.md`: node/edge counts, Mermaid diagrams of the main flows,
  and a blind-spots list.
- `.gitignore` entries for `.sdd/graphs/`, `.sdd/reports/`, `graphify-out/`.

## Acceptance criteria

- [ ] A second run on the same clean commit reuses the graphs.
- [ ] Every edge carries a source (`joern`/`graphify`/`framework-rule`) and a
  confidence (`confirmed`/`inferred`).
- [ ] `functional-graph.md` names the blind spots the merge could not confirm.
- [ ] No graph artifacts are committed to the repository.
- [ ] Conflicting edges were resolved against the source, not guessed.
