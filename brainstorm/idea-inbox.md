# Idea Inbox

Ideas captured from code reviews for future brainstorming.

### drift-check-flag-only-mode

- **Source**: deep-review
- **Date**: 2026-10-01
- **Reference**: 001-cc-guide-plugin
- **Summary**: `drift.py --check` accepts a flag that selects its only mode.

> The contract and the scheduled workflow call `drift.py --check`; decide whether drift gets other modes (for example a JSON-only machine mode) or the flag becomes implicit.

### offline-pdf-printing

- **Source**: deep-review
- **Date**: 2026-10-01
- **Reference**: 001-cc-guide-plugin
- **Summary**: The PDF printer blocks remote fonts, scripts, and styles but still loads remote images.

> Fully offline printing would make PDFs reproducible and avoid outbound requests during export, but guides with remote images would then fail; an opt-in offline mode or a rule that guide images are local could settle it.

### node-script-unit-tests

- **Source**: deep-review
- **Date**: 2026-10-01
- **Reference**: 001-cc-guide-plugin
- **Summary**: print-pdf.mjs, preview-watch.mjs, and shoot.mjs are covered only by shell smoke tests.

> Unit tests for title page content, TOC grouping, landscape pages, link rewriting, and the watcher's queue would catch regressions the happy-path smoke tests miss.

### shared-link-regex-looseness

- **Source**: deep-review
- **Date**: 2026-10-01
- **Reference**: 001-cc-guide-plugin
- **Summary**: The shared Markdown link regex matches any `](path)`, slightly looser than the old check.py pattern.

> Unifying the link syntax for check and drift removed a divergence; if stray `](...)` text produces false broken-link reports, add a stricter variant for the broken-link check.

### guidecfg-branding-coupling

- **Source**: deep-review
- **Date**: 2026-10-07
- **Reference**: 002-antora-branding
- **Summary**: guidecfg imports the branding module at load time, and branding.py keeps its own guide.yaml and adapter.yaml readers.

> The core loader now depends on a feature module while loader logic is duplicated with slightly different defaults; a lazy import in validate() and one shared reader would keep the dependency direction clean.

### branding-facts-shared-with-node

- **Source**: deep-review
- **Date**: 2026-10-07
- **Reference**: 002-antora-branding
- **Summary**: print-pdf.mjs and preview-watch.mjs hard-code the branding output layout, the band color, and the path-valued keys that branding.py owns.

> Publishing these facts from branding.py (for example a band color and an input list in branding.json, or a `branding.py paths` subcommand) would leave one source of truth when keys or layouts change.

### one-build-guard-per-format

- **Source**: deep-review
- **Date**: 2026-10-07
- **Reference**: 002-antora-branding
- **Summary**: The FR-010 "validate before the generator runs" guard lives in three unrelated modules (playbook.py, mkdocs_macros.py, attrs.py regions).

> Unchanged Makefiles force the design; a single `branding.guard(root)` helper and a table of hook points in docs/adapters.md would make a fourth adapter or entry point harder to forget.

### reference-table-generation

- **Source**: adoption
- **Date**: 2026-10-13
- **Reference**: saw-guide-adoption
- **Summary**: The SAW guide's retired gen-reference.sh auto-generated per-chart reference tables (key, default, meaning) from each chart's values.yaml at the baseline; cc-guide has no equivalent.

> The generator paired a hand-maintained meanings file (one reference-voice sentence per value, derived from the values.yaml comment) with the chart defaults to emit include-able reference partials, keeping a large "chart values" reference page in sync with the pinned sources. After adoption those partials become hand-maintained and drift from the baseline silently. A toolkit feature (for example `tools/guide/reference.py` rendering `reference-meanings.yaml` + source values into partials, checked by `make check`) would restore single-source reference tables for config-heavy guides.

### citation-repointing-on-bump

- **Source**: adoption
- **Date**: 2026-10-13
- **Reference**: saw-guide-adoption
- **Summary**: The SAW guide's retired repoint_sources.py mechanically shifted cited source line ranges after a baseline bump and flagged only citations whose lines genuinely changed or whose files moved for human re-verification; evolve re-verifies every impacted page via subagents but does no mechanical line-shift.

> On a bump where most cited files only shifted by a few lines, a mechanical re-pointer (diff old->new commit, shift unchanged hunks, mark REVIEW for changed/deleted) sharply narrows what a human or subagent must re-check, and keeps `// Sources:` line ranges accurate without a full re-read. A `tools/guide/repoint.py` run before the evolve page tasks would cut evolve cost on large, slow-moving guides.

### reader-facing-prose-no-process-narration

- **Source**: author-review
- **Date**: 2026-10-27
- **Reference**: cc-rosa-guide
- **Summary**: Generated pages narrated the guide's own creation in rendered prose: claim-ledger references ("every claim traces to a source recorded in the claim ledger"), pinned commit hashes ("the plugin is described at commit X"), and an "internal knowledge" marking convention repeated on dozens of facts.

> The strict-rigor machinery (claim ledger, pinned sources, registered inputs) is maintainer-facing and already lives in non-rendering `//` source comments and the ledger page, but nothing stops it from leaking into reader-facing prose. A reader cares what the guide states and how much to trust it, not how the guide was verified. Worth adding to the toolkit: page-task brief guidance that provenance belongs in `//` comments only, plus a check (guide-rules forbid patterns such as "claim ledger", "internal knowledge", or commit-short attributes outside the Baseline note) so the leak fails `make check`. Uncertainty should surface as a reader-relevant hedge ("unconfirmed", "reported by the team") rather than a provenance label. The Baseline note stays as the single standardized statement of covered versions. Fixed by hand in the cc-rosa guide (16 files); the idea is to make the toolkit prevent it.

### vendored-sdd-task-brief-path-input

- **Source**: deep-review
- **Date**: 2026-11-06
- **Reference**: 004-multi-harness-support
- **Summary**: The vendored `tools/guide/sdd/task-brief` interpolates the caller-supplied TASK_NUMBER into its default output path with no numeric validation, so a value like `../../x` would create or truncate a file outside the plan workspace.

> The task number comes from the trusted controller, not an external boundary, and the script is vendored verbatim from superpowers 7.0.0, so patching it in place would break the verbatim-copy contract (FR-006). Right home is either an upstream fix in superpowers that the vendored copy then inherits, or a one-line numeric guard recorded as a deviation in the vendoring note. `review-package` already validates its refs with `git rev-parse`, so the asymmetry is only in `task-brief`.

### claude-hard-dependency-vs-superpowers-absent-edge-case

- **Source**: deep-review
- **Date**: 2026-11-06
- **Reference**: 004-multi-harness-support
- **Summary**: The Claude manifest hard-declares `dependencies: [superpowers]`, so on Claude Code the whole plugin fails to load without superpowers, making preview, export, upstream, validate, and `evolve --check` unavailable too, which tensions with spec.md:70 ("preview, export, and validate still run" when superpowers is missing).

> On Codex and OpenCode there is no manifest-level hard dependency, so those superpowers-independent commands do run without superpowers, meaning the superpowers-absent behavior now differs by harness. The Claude behavior is pre-existing and protected by FR-012 (no regression), so it was left as is. If cross-harness parity with the spec edge case is wanted later, the Claude dependency would need to become soft (capability-exposure gating, as on the other harnesses), at the cost of losing the clean install-time missing-dependency message.

### opencode-skill-resolution-vs-core-shims

- **Source**: deep-review
- **Date**: 2026-11-06
- **Reference**: 004-multi-harness-support
- **Summary**: cc-guide's OpenCode command shims invoke `guide:preflight` / `guide:<name>` skills by name, but `install.sh` only copies the shim files into `.opencode/plugins/guide/command/`; the cc-review reference instead resolves a `core/` directory and executes its files directly, never relying on skill-by-name resolution.

> Whether OpenCode resolves cc-guide's skills from copied command files is unverified (OpenCode is the secondary, best-effort harness, and live verification is the open item in tests/manual/004-multi-harness.md). The discovery path itself (`.opencode/plugins/guide/command/` vs `.opencode/command/`) is also unconfirmed. If live OpenCode testing shows the skills do not resolve, the fix is to either register the plugin's skills with OpenCode in install.sh, or restructure the shims to resolve and run the skill bodies directly (a core-dir-style resolution like cc-review) rather than by name. Codex (primary) is unaffected: it discovers skills via the `.codex-plugin` manifest.

### discovery-vendored-trees

- **Source**: deep-review
- **Date**: 2026-11-19
- **Reference**: 007-nested-guide-discovery
- **Summary**: Nested discovery prunes only hidden, node_modules, build, dist, and target, so a vendored dependency or submodule (`vendor/<org>/<pkg>`, `third_party/x`, a nested clone) that ships guide.yaml within three levels can be resolved as the guide project when no shallower guide exists.

> Commands then run that directory's Makefile and tools. The pruned list is fixed by spec 007 (FR-005, Clarifications, Assumptions), so changing it needs a spec evolution: add `vendor` and `third_party`, skip directories holding a `.git` entry, or have preflight confirm a nested match before running scripts there.

### discovery-from-home-directory

- **Source**: deep-review
- **Date**: 2026-11-19
- **Reference**: 007-nested-guide-discovery
- **Summary**: Running a guide command from `$HOME` or `/` walks three levels of private folders, which can trigger macOS privacy prompts and slow down on network or cloud-sync mounts.

> A guard such as exit 4 for the home directory or filesystem root, or descending only inside a git work tree, would need a spec decision.

### discovery-skipped-dirs-silent

- **Source**: deep-review
- **Date**: 2026-11-19
- **Reference**: 007-nested-guide-discovery
- **Summary**: Directories skipped as unreadable leave no trace in discovery's output, so a guide behind wrong permissions shows up as "no guide project".

> A stderr line counting skipped directories would keep the stdout contract and give the author a hint.

### run-recipe-temporal-coupling

- **Source**: deep-review
- **Date**: 2026-11-22
- **Reference**: 008-captured-visuals
- **Summary**: `Run.recipe` is assigned after construction and dereferenced by many methods; `execute` mixes capture outcomes and drift results through untyped lists.

> Making the recipe a constructor argument and typing `execute` would turn a forgotten assignment into an immediate error instead of a failure after containers started.

### capture-image-pruning

- **Source**: deep-review
- **Date**: 2026-11-22
- **Reference**: 008-captured-visuals
- **Summary**: Every toolkit update that changes `capture/` builds a new multi-GB capture image tag, and old tags are never removed.

> A prune of unused `localhost/cc-guide-capture` tags after a successful build, or a documented prune command, would keep laptops and podman machines from filling up.

### tool-container-hardening

- **Source**: deep-review
- **Date**: 2026-11-22
- **Reference**: 008-captured-visuals
- **Summary**: Tool and capture containers run with `label=disable`, without `--cap-drop=ALL` or `no-new-privileges`, and the capture container runs as root.

> The tool images are the least trusted part of a run; tighter defaults (volume relabeling, dropped capabilities, a non-root capture user) would narrow what a hostile image can do.

### affected-visuals-verdict

- **Source**: deep-review
- **Date**: 2026-11-22
- **Reference**: 008-captured-visuals
- **Summary**: The source drift report lists affected visuals for a moved source even when it says "No drift", and never for unchecked sources.

> Deciding whether affected visuals count toward the drift verdict would make the scheduled source drift check point at visuals consistently.

### approved-cluster-state

- **Source**: deep-review
- **Date**: 2026-11-30
- **Reference**: 009-upstream-finding-clusters
- **Summary**: "Approved but not yet filed" is a real cluster state that is only derived from member statuses (the cluster stays `drafted`), so the skill's resume step infers it.

> A named cluster status (or an `approved: true` flag in `plan export`) would let the resume logic read the state instead of relying on the model to infer it.

### reverify-fetch-once-per-source

- **Source**: deep-review
- **Date**: 2026-11-30
- **Reference**: 009-upstream-finding-clusters
- **Summary**: `reverify --all` fetches the source cache and runs `ls-remote` once per finding, and loads and saves the findings file each time.

> With 86 findings this means 86 fetches; fetching each source once and batching the save would make large guides fast and avoid half-finished re-verification on a network error.

### model-only-upstream-scenarios-eval

- **Source**: deep-review
- **Date**: 2026-11-30
- **Reference**: 009-upstream-finding-clusters
- **Summary**: Plan edits, the brainstorm offer without speckit-spex, the per-repository path choice, the more-than-15 hint, no GitHub access, `--pr` gating, and the `--finding` split have unit-tested toolkit parts but no eval case.

> A second eval case (two sources, spex absent, one path each) would give these model-side behaviors an automated signal.

### own-repo-links-in-foreign-checkouts

- **Source**: deep-review
- **Date**: 2026-11-30
- **Reference**: 009-upstream-finding-clusters
- **Summary**: FR-024 allows links to the guide's own repository in every brainstorm document, including one written into another project's checkout, where a private guide repository's name and paths could leak.

> Narrowing the allowance to documents that live with the guide (inside the guide project or its own repository) needs a spec change to FR-024.
