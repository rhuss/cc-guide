---
name: evolve
description: Evolve a source-verified guide after its sources changed (a guide in its own repository, or a guide embedded in the repository it documents, whose README is the front page). Reports drift against the recorded baseline (check-only mode needs no AI and no superpowers), re-evaluates documented change requests, registers new inputs, updates only the affected pages through superpowers with the same per-page reviews as create, and writes the new baseline last, after the checks pass. Also adopts guides that were not created by cc-guide. Use for /guide:evolve.
argument-hint: "[--help] [--check] [--adopt] [--pages] [--visuals] [--theme [PACK]] [--to ID=REF]... [--input PATH]... [--rigor fast|standard|strict] [--dir PATH]"
user-invocable: false
allowed-tools: ["Bash", "Read", "Write", "Edit", "Glob", "Grep", "Skill", "Agent", "AskUserQuestion"]
---

# /guide:evolve

Paths and conventions are those of the create skill (`PLUGIN`, `GUIDE`, `WS`). `WS` is resolved with the vendored helper `bash tools/guide/sdd/sdd-workspace <plan>` (the evolve plan is `docs/guide/plans/<run-id>.md`); never read or run scripts from another plugin's install directory (FR-006). Run every command from `GUIDE` or with `--root`; never `cd` into `.guide/cache/`.

## Arguments

| Argument | Meaning |
|---|---|
| `--help`, `-h` | Print `help.md` (modes, guide setups, where to run it) and stop; no preflight, no checks, no guide project needed (section 0) |
| `--check` | Report drift only (FR-025a); change nothing; no superpowers needed |
| `--adopt` | Adopt a guide without a cc-guide baseline or source blocks (FR-028) |
| `--pages` | Set up GitHub Pages for this guide (section 3a); no drift run, no superpowers needed |
| `--visuals` | Add captured visuals to this guide (section 3b); no drift run, no superpowers needed |
| `--theme [PACK]` | Choose, switch, update, or migrate the guide's theme (section 3c); no drift run, no superpowers, no subagents needed |
| `--to ID=REF` | Repeatable; target revision per source (default: each source's tracked branch head) |
| `--input PATH_OR_URL` | Repeatable; new inputs to register |
| `--rigor fast\|standard\|strict` | Default from `guide.yaml` |
| `--dir PATH` | Guide project; default the current directory (a guide project up to three levels below the current directory, embedded or standalone, is found automatically) |

## 0. Help (`--help`, `-h`)

When the arguments contain `--help` or `-h`, read `help.md` in this skill's base directory and print its content as it is. Do nothing else: no preflight, no guide discovery, no commands, no other file reads, whatever other arguments were given. Stop after printing it.

## 1. Preflight

The `/guide:evolve` command runs `guide:preflight` first. When its result line is not already in this conversation (the skill was invoked directly, as it is on harnesses with no command layer), and the arguments do not ask for help (section 0), invoke `guide:preflight` with `evolve` (and `--check`, `--pages`, `--visuals`, or `--theme` when given, with `--dir`) now. Stop when it stops. superpowers is required only without `--check`, `--pages`, `--visuals`, and `--theme`.

## 2. Check-only mode (`--check`)

Preflight resolved `GUIDE` with `guidecfg.py discover`, so `--check` works from the root of a repository whose guide project sits up to three levels below it (embedded or standalone). Run `make drift` (it runs `uv run tools/guide/drift.py --check`). Show the report and interpret the exit status: 0 no drift, 10 drift found (list the affected pages and suggest `/guide:evolve`), anything else an error (show it). Change nothing, commit nothing, and stop here. The scheduled workflow (`.github/workflows/guide-drift.yml`) runs the same check without Claude Code. Visual drift needs podman and is not part of `--check`; the guide's `make visuals-drift` (or the `guide-visuals.yml` workflow) checks it.

## 3. Adoption (`--adopt`, FR-028)

For a guide that has no cc-guide `baseline.yaml` or no source blocks. Regular evolve refuses such a guide and points here.

1. Ask for the format (antora, mkdocs, gfm) and confirm the content and internal directories match the adapter layout (`$PLUGIN/adapters/<format>/adapter.yaml`); stop and explain when they do not.
2. Install the toolkit only: `bash "$PLUGIN/scripts/scaffold-project.sh" --format <format> --toolkit-only "$GUIDE"`. Never overwrite the guide's existing build files. When its `Makefile` lacks targets from the adapter contract (`check`, `drift`, `fetch-baseline`, `doctor`), show the targets from `$PLUGIN/adapters/<format>/scaffold/Makefile` you would add and add them only after the author approves.
3. Migrate the baseline: when a foreign `baseline.yaml` exists, write a mapping file starting from `$PLUGIN/templates/adopt-map.example.yaml` (it maps the SAW schema), show it to the author, and run `uv run tools/guide/adopt.py migrate --map <file>`. It keeps the original as `baseline.foreign.yaml`. Without a baseline, pin the sources with `fetch.py pin` as in create. Then `uv run tools/guide/fetch.py fetch`.
4. Write `guide.yaml` and `inputs.yaml` through the intake subset of the create skill (title, format, personas, sections and voices, rigor, internal part and confidential terms, inputs with the confidential question). Validate with `guidecfg.py validate`.
5. `uv run tools/guide/adopt.py report` lists the pages without source blocks. Plan one task per page ("add the source block and verify every statement against the pinned sources"), get the author's approval, and execute it with the page-task setup and superpowers `subagent-driven-development` exactly as in create sections 6d to 8 (same reviews, same rulings).
6. Run `make check`, commit the first cc-guide baseline (`chore(baseline): adopt guide into cc-guide`), and write the run summary with `--command adopt`. Regular evolve runs only after adoption completed.

## 3a. GitHub Pages (`--pages`)

Sets up the GitHub Pages workflow of create section 9 step 2 for an existing guide, also one kept in a subdirectory of a code repository (for example `docs/guide/`). No drift run, no superpowers, no subagents. GitHub Pages publishes from the repository the guide already lives in; no new remote is created. Run the steps in order and stop at the first refusal:

1. **Format**: refuse gfm and embedded guides ("A gfm guide renders on GitHub without a site build.").
2. **Repository**: the git root is `git rev-parse --show-toplevel`; the guide's path inside the repository is `git rev-parse --show-prefix` without the trailing slash (`.` at the root).
3. **Existing workflow**: refuse when `<git root>/.github/workflows/guide-pages.yml` exists. Never overwrite a workflow.
4. **Remote**: read owner and repository from `git remote get-url origin`. When there is no `origin`, or it is not a GitHub remote (for example GitLab), stop and say that the workflow targets GitHub Pages and publishes from the guide's own GitHub repository.
5. **Existing Pages site**: run `gh api repos/<owner>/<repo>/pages`. When it returns a site, stop: there is one Pages site per repository, and the guide cannot take over the existing site (for example the project website). A 404 means no site yet.
6. **Visibility and branch**: `gh repo view --json visibility,defaultBranchRef`. For a private repository, give the warning of create intake question 14 (the site is public on the web; Pages from a private repository needs a paid GitHub plan) and ask whether to continue. The default branch is the one the workflow publishes from; when the current branch is another one, say that nothing publishes until it is merged there.
7. **Toolkit**: when `tools/guide/VERSION` is below 0.5.0, offer the toolkit refresh of section 4 step 1 and commit it on its own. Without the refresh, stop (older toolkits reject the `pages` block and cannot build an Antora guide in a subdirectory). Steps 1 to 6 only read, so a refusal there leaves the repository untouched.
8. **Build check**: run `make site` and the leak check (`uv run tools/guide/leakcheck.py build/site`). Stop on a failure and show it, so the repository never gets a workflow that fails on every push.
9. **Set up**: follow create section 9 step 2 with these differences: render the workflow to `<git root>/.github/workflows/guide-pages.yml`, with `{{GUIDE_DIR}}` set to the guide's path inside the repository and `{{BRANCH}}` set to the default branch from step 6, and commit from the git root. `gh api -X POST repos/<owner>/<repo>/pages -f build_type=workflow` runs only after the author approves.
10. **Report** as create section 9 step 6 does for Pages (URL, the enable command when Pages was not switched on, the visibility note for a private repository, and the branch that publishes). Ask before pushing; push only after approval.

## 3b. Captured visuals (`--visuals`, specs/008-captured-visuals FR-034)

Sets up captured visuals (screenshots of web UIs and rendered CLI output, `$PLUGIN/docs/visuals.md`) for an existing guide, so the author can add visuals later. No drift run, no superpowers, no subagents. Show every change before making it and commit only after the author approves. Run the steps in order:

1. **Toolkit**: when `tools/guide/VERSION` is below 0.6.0 (the toolkit that ships visuals), offer the toolkit refresh of section 4 step 1 (`bash "$PLUGIN/scripts/scaffold-project.sh" --format <format> --toolkit-only "$GUIDE"`) and commit it on its own (`chore: update guide toolkit to <version>`). Without the refresh, stop: older toolkits have no `visuals.py`, no capture environment, and no `visuals` check rules.
2. **Recipe and sidecar directory**: `uv run tools/guide/visuals.py init` writes `visuals.yaml` (an empty recipe whose comments explain every field) when it is missing and creates `visuals/.gitkeep`; it reports what it created and never touches an existing recipe.
3. **Build targets**: when the guide's `Makefile` lacks the `visuals` or `visuals-drift` target, show the two targets (and their `.PHONY` and `make help` lines) from `$PLUGIN/adapters/<format>/scaffold/Makefile` and add them after approval. Never rewrite other targets.
4. **Ignore entry**: add `.guide/visuals/` to the guide's `.gitignore` only when the file does not already cover `.guide/` (the scaffold ignores `.guide/` as a whole).
5. **CI workflow**: offer the visual drift workflow; when the author agrees, render `$PLUGIN/templates/guide-visuals.yml` to `<git root>/.github/workflows/guide-visuals.yml` with `{{GUIDE_DIR}}` set to the guide's path inside the repository (`git rev-parse --show-prefix` without the trailing slash, `.` at the root). Refuse when the file exists; never overwrite a workflow.
6. **Check**: run `make check`; it must pass (an empty recipe declares no visuals). Commit the changes (`feat(guide): set up captured visuals`) and report what was added, `make doctor` showing podman as optional, and the next steps: declare environments and visuals in `visuals.yaml` (or let `/guide:evolve` page tasks do it), `make visuals`, embed with `visual:<name>` citations.

## 3c. Theme (`--theme [PACK]`, specs/010-theme-packs FR-016, FR-029, FR-030)

Gives the guide another look: a theme pack, a newer version of the adopted pack, or a project theme in place of the old `branding.theme` and `branding.color` settings. No drift run, no superpowers, no subagents. The conversation (list, show, approve, apply) is the `guide:theme` skill; nothing is written before the author approves. Run the steps in order:

1. **Toolkit**: when `tools/guide/VERSION` is below 0.10.0, offer the toolkit refresh of section 4 step 1 (`bash "$PLUGIN/scripts/scaffold-project.sh" --format <format> --toolkit-only "$GUIDE"`) and commit it on its own (`chore: update guide toolkit to <version>`). Without the refresh, stop: older toolkits ignore `theme/` and reject the `theme` key in `guide.yaml`.
2. **Current state**: `uv run "$PLUGIN/toolkit/themepack.py" status --root "$GUIDE"` prints one line:
   - `none`: no project theme.
   - `hand-written`: the author wrote the theme; there are no pack updates. Adopting a pack replaces it as a whole.
   - `current`: the adopted pack has no newer version.
   - `update <name> <old> <new>`: offer the update first, with both versions.
   - `unknown <name> <reason>`: say in one line that updates of the pack cannot be checked, with the reason, and continue.
3. **Migration**: when `guide.yaml` has `branding.theme` or `branding.color`, colors and fonts would come from two places, and no pack can be adopted. Offer the migration (`guide:theme` skill, section 4): the equivalent built-in pack plus the accent color, with the same look. Logo, alt text, footer, and favicon stay in the `branding` block. When the author declines, stop.
4. **Choose and adopt**: with `PACK`, take that pack; without it, use the `guide:theme` skill, section 1 (Choose), and offer to keep the current theme. An update stages the same pack again. Then section 2 (Show and adopt) of that skill: the changes, a choice per file the author changed since the last adoption, a preview of the result, and one approval for all of it. In a gfm guide from before toolkit 0.10.0, the proposal includes the lines `pandoc/render.sh` needs to apply a theme. They are written together with the theme, right after the approval, and never on their own before it.
5. **gfm hook of a theme that stays**: only when the author keeps a theme the guide already has, and `uv run tools/guide/theme.py validate` says that `pandoc/render.sh` does not apply it. Show the `if` block from the end of `$PLUGIN/adapters/gfm/scaffold/pandoc/render.sh` and add it before the script's last line after approval. Never rewrite other parts of the script.
6. **Check and commit**: run `make check`; show and fix a failure before you commit (a theme the author approved is never changed without asking). Ask whether to commit (`feat(guide): adopt theme <pack> <version>`, or `refactor(guide): move branding colors to the project theme` for a migration), push only when asked, and report the pack, the version, how the variant was made, the files the author kept, and the warnings. Declining a pack leaves the theme, its origin, and `pandoc/render.sh` as they were; a toolkit refresh the author approved before stays, so name it in the report.

## 4. Drift and impact (FR-025 to FR-027, FR-005a)

0. **Adoption gate (FR-028)**: run `uv run tools/guide/guidecfg.py validate` and `uv run tools/guide/adopt.py report`. When the guide has no valid cc-guide baseline, or pages lack source blocks, stop and offer `/guide:evolve --adopt`; the regular evolve runs only on an adopted guide.
1. **Toolkit version**: compare `tools/guide/VERSION` with `$PLUGIN/toolkit/VERSION`. When the plugin's is newer, offer `bash "$PLUGIN/scripts/scaffold-project.sh" --format <format> --toolkit-only "$GUIDE"` and commit it separately (`chore: update guide toolkit to <version>`). From toolkit 0.2.0 on, an Antora guide can carry its own branding: a `branding` block in `guide.yaml` (logo text or own logo, alt text, footer, favicon, accent color) and the overlay directory `ui/supplemental/`, with no change to the Makefile or the playbooks (see `$PLUGIN/docs/branding.md`). Mention this when the author asks about the guide's look. A `branding` block added before the refresh fails validation with `guide.yaml:branding: unknown key`; the refresh resolves it. Toolkit 0.3.0 adds the claims gate (`diagram_check.py claims`, FR-044); after the refresh, diagrams without a `diagrams/<name>.claims.yaml` get one in their next task. Toolkit 0.4.0 adds the neutral theme for Antora guides: `theme: neutral` (vendored Red Hat fonts, a red rule under the header, no Google Fonts request) and `wordmark` (a text logo without the Red Hat hat). When a refresh moves an Antora guide from below 0.4.0 to 0.4.0 or later, name both keys in the summary and point to `$PLUGIN/docs/branding.md`; never edit the guide's `branding` block yourself, the author decides (specs/003-neutral-branding FR-025). Toolkit 0.5.0 adds the `pages` block in `guide.yaml` and builds Antora guides kept in a repository subdirectory; mention `/guide:evolve --pages` when the repository has no `.github/workflows/guide-pages.yml`. Toolkit 0.6.0 adds captured visuals (`visuals.py`, the capture environment in `tools/guide/capture/`, the `visuals` check rules, `visual:` citations, and podman as an optional tool in `make doctor`); after the refresh, mention `/guide:evolve --visuals` when the guide has no `visuals.yaml`, and say that a refresh marks every captured visual stale (a check warning) until the next `make visuals`, because the capture environment version is part of each visual's fingerprint. Toolkit 0.7.0 adds the cluster plan for `/guide:upstream` (`upstreamplan.py`, the `plan`, `cluster`, and `brainstorm` subcommands of `upstream.py`, and the `clusters` and `excluded` keys in `findings/upstream.yaml`); `/guide:upstream` refuses to run on an older toolkit and offers the same refresh. Toolkit 0.9.0 adds `why:<slot>@<fingerprint>` citations of the approved Why card (`sources.py why`, rule `why-citation`) for the start page and the section overview pages; after the refresh, offer the card upgrade of step 7 in section 4 when the card has no Use cases slot. Toolkit 0.8.0 adds the `plain-ref` check: after the refresh, `make check` reports issue and pull request references written as plain text (`owner/repo#<n>`, or a bare `#<n>` of three or more digits); name the affected pages in the summary and rewrite each reference as a link (`style-rules.md` in the page-task skill has the forms). Toolkit 0.8.1 moves the strict claim ledger of an in-repo guide without an internal part to `ledger/claims.md` in the guide root (it no longer recreates `internal/` in the host repository); when a refresh moves such a guide to 0.8.1 and it has a ledger under `internal/`, move its rows to `ledger/claims.md` as a Markdown pipe table with the same five columns, remove the old file (and `internal/` when it is then empty), and name the move in the summary. Toolkit 0.10.0 adds project themes for every format: `theme/theme.yaml` (colors, fonts, and PDF values, checked by `theme.py`) and the `theme` block in `guide.yaml` that records an adopted theme pack. A guide without `theme/` builds exactly as before the refresh. Mention `/guide:evolve --theme` in the summary, in one line; never adopt a pack or migrate `branding.theme` and `branding.color` on your own.
1a. **Theme pack**: when the guide has a `theme` block and its toolkit is 0.10.0 or later, run `uv run "$PLUGIN/toolkit/themepack.py" status --root "$GUIDE"`. For `update <name> <old> <new>` print one line ("Theme pack <name> has version <new>; the guide uses <old>.") and offer section 3c after this run. Print one line for `unknown` too, and nothing for the other states. The theme is never part of the drift report or the plan.
2. **Drift report**: `uv run tools/guide/drift.py --check --format json` (exit 10 means drift). Show the Markdown form to the author. An embedded guide's `self` source is reported in fingerprint mode and never as `pin-missing` (section 8); before planning, also run the front page check of section 8 (hand edits). Sources reported `unchecked` cannot be verified: name them and ask whether to continue without updating them. A `pin-missing` source needs a new pin before anything else: ask for the revision and use it as that source's target.
2a. **Visual drift (FR-033, specs/008-captured-visuals)**: when the guide has a `visuals.yaml` and preflight reported `podman=available`, run `uv run tools/guide/visuals.py drift --format json` next to the source drift (it recaptures into `.guide/visuals/<run-id>/` and never touches committed visuals). Exit 0 means no visual drift; exit 10 means drift: add every visual with status `drifted` or `recapture-failed` to the drift report you show the author, with its pages, image difference, and changed sidecar lines (the run's `report.md` has the Markdown form). Exit 2 means an environment failed (image pull, readiness, seed step) or the recipe is invalid: show the error, say that visual drift could not be checked, and continue with the source drift. Without podman, print "visual drift not checked (podman missing)" and continue. The source drift report already lists the visuals of a drifted source under "Affected visuals" (`affected_visuals` in JSON); treat them as visual drift candidates even when podman is missing.
3. **Targets**: `--to` values, or each source's tracked branch head from the report. Resolve each to a full SHA.
4. **Change requests (FR-027)**: for every recorded change request, decide with the author from the report:
   - merged, and the target revision contains the merge: the feature is now part of the baseline; remove its experimental label and describe it as current
   - merged, target does not contain it yet: move it to tier `on-main`
   - still open with a new head: re-verify the experimental content at the new head and record the head
   - closed without merge: remove or rework the content and record a ruling
5. **Inputs**: register `--input` entries as in create (location outside the project, checksum, confidential question). Report inputs whose checksum changed or that are unreadable; ask whether their new content should be considered.
6. **Impact set (FR-026, FR-040, FR-044)**: the affected pages from the report (pages citing changed files plus pages linking to them), plus the diagrams whose claims file (`diagrams/<name>.claims.yaml`) cites a changed file and the pages that show them, plus pages touched by change-request decisions, plus new material from new or changed inputs, plus the pages that cite a drifted or affected visual (`visual:<name>` in their source block; the visual drift report lists them), plus the pages with mismatches listed under "Review findings" in the latest `.guide/runs/*-validate*/validation.md` (each such page task must address its mismatches: fix the command or the expectation after re-verifying against the source, or record why the guide stands). Every renamed or deleted cited file must be resolved in its page task (update the reference or remove the statement), never silently dropped (spec User Story 2, scenario 3).
7. **Why card (FR-043)**: when `docs/guide/spec.md` has no `## Why` section (a guide created before the card existed, or an adopted guide), write the card as in create section 6b from `$PLUGIN/skills/page-task/overview-contract.md`, show it to the author, and add it to the spec only after approval. Then add the start page and the section overview pages to the impact set. Do the same for an existing card when a changed source alters what a product on the card is or does. A card written before the reader-facing rules (cc-guide issue #9) has no Use cases slot, or a Problem that describes the documentation (release skew, version lines) instead of the reader's situation: propose the seven-slot card with the reader's situation, mark text no source states as `(author)`, and after approval rewrite the start page and the section overview pages to the contract's start page shape (opening addressed to the reader, a "Start here" line per persona on the first screen, at least one use case). When `make check` prints `[why-citation]` warnings, the card changed after those pages cited it: add them to the impact set.
8. **Target checkouts**: for each source with a new target, add a second worktree at the target from the guide root, `git -C .guide/cache/<id>.git worktree add --detach "$GUIDE/.guide/cache/<id>-next" <target-sha>`. Page tasks verify facts there; `baseline.yaml` still pins the old commits until step 6. The `self` source of an embedded guide has no worktree: its target is the committed HEAD of the current branch, exported with `uv run tools/guide/fetch.py where self --commit <sha>` (section 8).

## 5. Plan and execution

1. Get the run id with `uv run tools/guide/runs.py run-id --command evolve`.
2. Invoke superpowers `writing-plans` with the plan location `docs/guide/plans/<run-id>.md`, limited to the impact set. When visuals drifted, the first task recaptures them (`uv run tools/guide/visuals.py capture <names>`, after updating `visuals.yaml` and the seed files when a step or a selector no longer matches the new tool version); the controller checks its summary, and every page task that cites a recaptured visual re-reads its sidecar and updates the captions and sentences about it, reviewed against the sidecar as the page review guide says. Besides that task, the plan has one task per affected page (and per diagram whose content changed), each listing the changed source files with old and new locations, the change-request decisions that apply, and the facts to re-verify. Add to every page task: "Verify facts against `.guide/cache/<id>-next/` (the target revision), not `.guide/cache/<id>/` (for an embedded guide's `self`: the directory printed by `uv run tools/guide/fetch.py where self --commit <target-sha>`); source block line ranges refer to the target revision." Include the Global Constraints rendered as in create, with the target commits as the baseline being verified.
3. Show the plan and the impact set; continue only after the author approves. Pages outside the impact set are not modified (SC-004).
4. Execute with the `guide:page-task` setup and superpowers `subagent-driven-development`, with the same dispatch additions, rigor profile, pre-seeded rulings, diagram rules, push handling, and stall handling as create section 7.
5. Final review as in create section 8, limited to the changed pages and their persona journeys.

## 6. New baseline, last (FR-029)

1. `uv run tools/guide/fetch.py rebaseline --to <id>=<target-sha> ...`. It writes the new commits, `captured: today`, and the change-request states, and moves `.guide/cache/<id>/` to the target.
2. Update `baseline.yaml` `change_requests` for the decisions of section 4 (tiers, heads, removed entries).
3. `make check`, then `uv run tools/guide/check.py --structure` (for an embedded guide, then `uv run tools/guide/embed.py front-page-status --record` after the last check). When either fails, fix the pages (a fix dispatch or a source-verified controller fix) and run it again. Never commit a baseline whose checks fail; when the run has to stop, restore the old baseline with `git checkout baseline.yaml` and say so.
4. Commit the baseline alone: `chore(baseline): rebaseline <id> to <short-sha>, ...`. The previous baseline stays in git history.
5. Remove the target worktrees: `git -C .guide/cache/<id>.git worktree remove --force "$GUIDE/.guide/cache/<id>-next"` (there is none for `self`).

## 7. Wrap-up

1. Upstream findings found during the run go through `uv run tools/guide/runs.py findings-add` as in create (FR-031).
2. `uv run tools/guide/runs.py summary --workspace "$WS" --run-id <run-id> --command evolve --rigor <rigor> --model "<model>" --effort <high|xhigh> --baseline-before "<old pins>" --baseline-after "<new pins>"`.
3. When diagram tasks backed up the author's canvas, offer the restore as in create section 9 (Canvas).
4. Commit, push when opted in, and report: pages changed (and that no other page changed), change-request decisions, rulings with their cost if wrong, findings, and next steps.

## 8. Embedded guides (specs/005-embedded-guide)

An embedded guide lives in a subdirectory of the repository it documents; the host README is its front page and the host repository is the source `self`. Everything above applies, with these additions:

- **Resolve the guide** with `uv run "$PLUGIN/toolkit/guidecfg.py" discover --dir "<dir>"` (preflight does this): from the host root it finds the one guide project in the directories below it (up to three levels). Several equally close: ask which. None: stop and ask for the guide directory.
- **Reading sources**: read every source in the directory printed by `uv run tools/guide/fetch.py where <id>`; for `self` it is a snapshot of the host at the pinned commit, outside the repository. Never read the host's working tree as a source.
- **Drift for `self`** uses fingerprints (`mode: fingerprint` in the report): only cited host files count, so commits that change only guide files are never drift, and squash merges never cause a `pin-missing`. `self:` inputs are reported as `recorded` (read at a revision; never changed or unreadable).
- **Hand edits** (FR-009a, specs/006 FR-010): before planning, run `uv run tools/guide/embed.py front-page-status`. Exit 10 (`edited`) prints a diff of the front page's guide-owned region against the blob recorded at the last baseline: show it to the author as hand edits and ask whether to keep them (they become part of the front page task's input and are verified like any statement) or replace them. Never overwrite them silently. When the front page carries the `guide:region` markers, author text outside them is never compared, reported, or rewritten: only the region is diffed and only the region is rewritten. A marker transition (the author added or moved the markers since the last record) reports `edited` once, because the recorded blob covers the old whole file or the old region; after the front page task rewrites the region, record again and it settles.
- **Impact set**: add the front page when the report lists `../README.md`, and every stub or front page link whose target page is renamed or removed in this run.
- **Target revision for `self`**: the committed HEAD of the current branch. Export it with `uv run tools/guide/fetch.py where self --commit <sha>` and tell page tasks to verify facts in that directory (there is no `-next` worktree for `self` under `.guide/cache/`).
- **Outside the guide subdirectory**, evolve changes only the front page and, when a page that a stub or the front page links to is renamed or removed, the link targets in those stubs (`uv run tools/guide/embed.py retarget <old>=<new> ...`, both paths relative to the host repository root, for example `guide/docs/admin/setup.md=guide/docs/admin/install.md`). It never creates, moves, or removes host files, and it never repeats the consolidation (FR-032).
- **New baseline**: `uv run tools/guide/fetch.py rebaseline --to self=<sha> ...` recomputes the fingerprints and stores the front page blob. After the final `make check`, run `uv run tools/guide/embed.py front-page-status --record`, then commit `baseline.yaml`.

## 9. In-repo guides (brainstorm/11-in-repo-guide)

An in-repo guide is an Antora or MkDocs guide in a subdirectory of a repository without an `embedded` block (`guidecfg.py` `in_repo_guide`). Its files are committed to that repository, which is often public, so evolve keeps confidential data out of them as for embedded guides:

- **Inputs** (section 4 step 5): a confidential input is registered as `local:<id>` in `inputs.yaml`, with its real location only under `inputs` in `confidential.local.yaml` (git-ignored). Run summaries and findings name it by id only (`runs.py` masks the real locations).
- **Confidential terms and patterns** go to `confidential.local.yaml`, never into `guide.yaml`, also when `--adopt` writes `guide.yaml` for an in-repo guide (section 3 step 4).
- **Toolkit**: In-repo guides need toolkit 0.7.0 or later; older toolkits reject `local:` inputs and ignore `confidential.local.yaml` outside embedded guides. Offer the refresh of section 4 step 1 first.
- **Leak check in CI**: the terms in `confidential.local.yaml` are never committed, so the leak check in CI cannot see them; remind the author to run `make check` before every push (a pushed branch of a public repository already shows the page sources; with GitHub Pages, the default branch publishes the site).
- Everything else (drift, impact set, baseline) works as for a guide in its own repository; the repository is no `self` source unless the guide pins it like any other source.

## Resume

Rerunning `/guide:evolve` while a ledger for `docs/guide/plans/<run-id>.md` has an unfinished task resumes at that task, exactly as in create section 2 (`runs.py resume --workspace <WS>`). A run whose tasks are complete but whose baseline is not yet written continues at section 6.

## Rules

As in create: approval before outward actions, raw inputs never enter the project, no model override for subagents, the commit trailer, no em or en dash characters.
