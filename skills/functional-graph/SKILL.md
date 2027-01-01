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
2. **Reuse or rebuild.** Run `SHA=$(git rev-parse HEAD)`. Check for source changes
   while ignoring this workflow's own files:
   `git status --porcelain -- . ':!.sdd' ':!graphify-out' ':!.gitignore'`.
   If that prints nothing and `.sdd/graphs/$SHA/functional-graph.json` exists,
   reuse it and stop. Otherwise note the dirty state and rebuild.
3. **Prepare directories.** `mkdir -p .sdd/graphs/$SHA .sdd/joern`. Add these to
   the repository's `.gitignore` if absent: `.sdd/graphs/`, `.sdd/joern/`,
   `.sdd/state/`, `.sdd/reports/`, `graphify-out/`.
4. **Graphify, code-only.** Run `graphify extract . --code-only` — local
   tree-sitter extraction, no API key. Then run
   `GRAPHIFY_BACKEND=none graphify cluster-only .` to create `GRAPH_REPORT.md`;
   without `GRAPHIFY_BACKEND=none` that command calls an LLM to name communities.
   Copy `graphify-out/graph.json` and `graphify-out/GRAPH_REPORT.md` into
   `.sdd/graphs/$SHA/`.
5. **Joern CPG.** Joern's Java frontend skips `src/test`, which would make every
   method look untested. Parse a staged copy with the test folder renamed:

   ```bash
   ROOT=$(pwd); OUT="$ROOT/.sdd/graphs/$SHA"; STAGE=$(mktemp -d)
   git ls-files -z '*.java' | while IFS= read -r -d '' f; do
     [ -f "$f" ] || continue
     t=$(printf '%s' "$f" | sed -E 's#(^|/)src/test/#\1src/checks/#')
     mkdir -p "$STAGE/$(dirname "$t")" && cp "$f" "$STAGE/$t"
   done
   joern-parse "$STAGE" --output "$OUT/cpg.bin"
   ```

   This covers tracked files only; list untracked or generated sources as a blind
   spot. For large repos, limit `git ls-files` to the in-scope modules.
6. **Query the CPG.** Write the script below to `.sdd/joern/export.sc`. Run it
   from `.sdd/joern`, because Joern creates a `workspace/` folder where it runs:

   ```bash
   (cd "$ROOT/.sdd/joern" && joern --script export.sc \
     --param cpgFile="$OUT/cpg.bin" --param outFile="$OUT/joern.raw.tsv")
   sed -E 's#(^|[[:space:]]|/)src/checks/#\1src/test/#g' "$OUT/joern.raw.tsv" > "$OUT/joern.tsv"
   rm -rf "$STAGE" "$OUT/joern.raw.tsv"
   ```

   Stop if `joern.tsv` is missing or has no `METHOD` rows. If the repo has tests
   but there are no `TEST` rows, report it; do not claim code is untested. If the
   script fails to compile on another Joern version, fix the query rather than
   dropping it. Do not export the whole CPG — it can be very large.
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

For Java sources; tested with Joern 4.0.722. Adapt the annotation names for other
stacks. Each row is tab-separated, with the columns given in the comments.

```scala
@main def exec(cpgFile: String, outFile: String) = {
  importCpg(cpgFile)
  val out = new java.io.PrintWriter(outFile, "UTF-8")
  def clean(v: Any): String = String.valueOf(v).replaceAll("[\\t\\r\\n]+", " ")
  def emit(cols: Any*): Unit = out.println(cols.map(clean).mkString("\t"))

  val web    = "GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping"
  val async  = "Scheduled|KafkaListener|JmsListener|RabbitListener|EventListener|StreamListener"
  val wiring = "FeignClient|Autowired|Inject|Value|ConfigurationProperties|Bean|Table|Entity|Query"
  val types  = "Component|Service|Repository|Controller|RestController|Configuration|Entity|FeignClient"
  val tests  = "Test|ParameterizedTest|RepeatedTest"

  try {
    // METHOD  fullName  file  line       (methods defined in this repo only)
    cpg.method.isExternal(false).filterNot(_.name.startsWith("<")).foreach(m =>
      emit("METHOD", m.fullName, m.filename, m.lineNumber.getOrElse("")))

    // CALL  caller  callee  file  line  internal|external|unresolved
    // internal: callee body is in this repo. external: library or generated code.
    cpg.call.filterNot(_.name.startsWith("<operator")).foreach { c =>
      val targets = c.callee(using NoResolve).l
      val status =
        if (c.methodFullName.contains("<unresolved")) "unresolved"
        else if (targets.exists(t => !t.isExternal)) "internal"
        else "external"
      emit("CALL", c.method.fullName, c.methodFullName, c.method.filename,
        c.lineNumber.getOrElse(""), status)
    }

    // ANNOTATION  ownerKind  owner  annotation  code  file  line
    def ann(kind: String, owner: String, file: String, a: Annotation): Unit =
      emit("ANNOTATION", kind, owner, a.name, a.code, file, a.lineNumber.getOrElse(""))
    val wanted = s"$web|$async|$wiring"
    cpg.method.foreach(m =>
      m.annotation.name(wanted).foreach(a => ann("method", m.fullName, m.filename, a)))
    cpg.typeDecl.foreach { t =>
      t.annotation.name(wanted).foreach(a => ann("type", t.fullName, t.filename, a))
      t.member.foreach(f => f.astChildren.collectAll[Annotation].name(wanted).foreach(a =>
        ann("field", s"${t.fullName}.${f.name}", t.filename, a)))
    }

    // TYPE  fullName  stereotypes  file
    cpg.typeDecl.foreach { t =>
      val s = t.annotation.name(types).name.l
      if (s.nonEmpty) emit("TYPE", t.fullName, s.mkString(","), t.filename)
    }

    // INHERITS  type  parent  file   (interface dispatch, Spring Data repositories)
    cpg.typeDecl.isExternal(false).foreach(t =>
      t.inheritsFromTypeFullName.foreach(p => emit("INHERITS", t.fullName, p, t.filename)))

    // TEST  fullName  file  line
    cpg.method.filter(_.annotation.name(tests).nonEmpty).foreach(m =>
      emit("TEST", m.fullName, m.filename, m.lineNumber.getOrElse("")))
  } finally out.close()
}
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
  `confidence` (`confirmed` or `inferred`). Joern `internal` and `external` calls
  and Graphify `EXTRACTED` edges are `confirmed`; `unresolved` calls and
  everything else are `inferred`. A confirmed call to an interface method does
  not confirm which implementation runs.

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
- Methods reached from a `TEST` method, directly or through other calls →
  `tested_by` edges.
- Use `INHERITS` rows to link an interface method to its implementations.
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
- `.gitignore` entries for `.sdd/graphs/`, `.sdd/joern/`, `.sdd/state/`,
  `.sdd/reports/`, `graphify-out/`.

## Acceptance criteria

- [ ] A second run on the same clean commit reuses the graphs.
- [ ] Every edge carries a source (`joern`/`graphify`/`framework-rule`) and a
  confidence (`confirmed`/`inferred`).
- [ ] `functional-graph.md` names the blind spots the merge could not confirm.
- [ ] No graph artifacts are committed to the repository.
- [ ] Conflicting edges were resolved against the source, not guessed.
