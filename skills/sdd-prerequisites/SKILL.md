# SDD Prerequisites

## Purpose

Verify the toolchain that the SDD skills depend on — Graphify and Joern — in the
developer's current repository. When a required tool is missing, stop with exact
install steps instead of producing partial results, and resume the saved request
once the developer confirms.

## Applicability

Apply when the task involves:

- The first run of `functional-graph` or `sdd-impact-plan` in the current
  repository, or of `performance-analysis` / `memory-analysis` once available.
- Resuming after a missing-tool stop: the developer installed the tool and says
  "continue".
- Re-checking an existing toolchain after upgrades or on a new machine.

Do not apply to ordinary coding tasks that do not use the SDD skills, and do not
run the checks twice in one workflow — the calling skill runs this once at the start.

## Step-by-step workflow

1. **Resume check.** If the developer said "continue" and `.sdd/state/pending.json`
   exists in the current repository, read it; it holds the request to resume after
   the checks pass.
2. **Check required tools.** Run each command and record the version or failure.
   - `graphify --version` — builds the repository knowledge graph.
   - `joern --version` and `joern-parse --version` — builds the code property graph.
   - `java -version` — the JDK Joern runs on. Joern documents JDK 19; newer
     versions may work but are not fully tested. If Joern needs a different JDK
     than the project, give it its own `JOERN_JAVA_HOME`; never change the
     project's JDK.
3. **Check optional tools.** Warn and continue if missing — they never block:
   - `explainthisrepo --version` — orientation summaries; needs an LLM provider
     the developer configured.
   - `specify version` — Spec Kit. `sdd-impact-plan` can write spec/plan/tasks
     itself when Spec Kit is absent.
4. **If a required tool is missing or fails:**
   - Stop. Do not continue with partial graphs and do not fall back to
     grep/search as a substitute.
   - Print: which tool is missing, what it is needed for, the install commands
     for the detected OS (below), and a command that verifies the install.
   - Offer to run the install, but only after the developer says yes.
   - Save the original request as JSON to `.sdd/state/pending.json`, for example
     `{"skill": "<calling skill>", "request": "<original request>", "saved_at": "<timestamp>"}`.
   - When the developer says "continue", rerun this skill and resume the saved
     request without asking for it again.
5. **Report.** Print a table of tool | status | version. If all required tools
   pass, proceed with the current or resumed request.

## Install commands

Verify each against the tool's current docs and `--help` before offering it, and
record the versions that were tested in `.sdd/tools.lock`.

```bash
# Graphify (Python 3.11.5–3.14). PyPI package has a double y; the command does not.
uv tool install graphifyy          # or: pipx install graphifyy
graphify --version                  # verify
# Per-agent integration (graphify <agent> install) is optional and NOT required
# for this workflow — the agent invokes the CLI directly.

# Joern (JDK 19 documented; set JOERN_JAVA_HOME if the project uses another JDK)
# The download is about 1.7 GB. The installer may ask for a password to create
# links in /usr/local/bin; skipping that still leaves a working Joern under ~/bin.
curl -L "https://github.com/joernio/joern/releases/latest/download/joern-install.sh" -o joern-install.sh
chmod u+x joern-install.sh
./joern-install.sh --interactive    # installs under ~/bin/joern by default
joern --version                     # verify

# ExplainThisRepo (optional; needs an LLM provider key or Ollama)
pipx install explainthisrepo        # or: uv tool install explainthisrepo
explainthisrepo init                # developer configures the provider
explainthisrepo --version           # verify

# Spec Kit (optional; Python 3.11+ and uv)
uv tool install specify-cli         # pin with ==<version> if reproducibility matters
specify version                     # verify; old versions used --ai instead of --integration
```

## Engineering rules

- Ask before installing anything; run installs only after explicit confirmation.
- Never change the project's JDK, build tool, or dependencies to satisfy a check.
- Never send source code to an external service to make a check pass.
- A check passes only when its verify command actually runs and reports a version.
- Do not invent tool names, versions, or install commands; if an install fails,
  report the real error.

## Expected outputs

- A printed tool status table (tool, required?, version or failure).
- `.sdd/state/pending.json` when a run stopped for a missing tool; it is deleted
  once the resumed request completes.

## Acceptance criteria

- [ ] graphify and joern verified with working versions, or the workflow stopped
  with correct install steps for the detected OS.
- [ ] Missing optional tools produced warnings, not stops.
- [ ] A stopped run saved the pending request and resumed it on "continue" without
  re-asking.
- [ ] No install ran without the developer's explicit approval.
- [ ] Tested tool versions were recorded in `.sdd/tools.lock`.
