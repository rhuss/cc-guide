---
name: create
description: Create a source-verified, persona-split guide from source repositories, transcripts, tickets, links, and notes. Interviews the author, scaffolds the guide project with an output adapter (Antora, MkDocs Material, or GitHub Markdown) in its own repository or embedded in the repository it documents (the README becomes the guide's front page), pins the sources, then drives superpowers brainstorming, writing-plans, and subagent-driven development with per-page reviews against the pinned sources, a final whole-guide review, and a run summary. Resumes an interrupted run. Use for /guide:create.
argument-hint: "[--dir PATH] [--embedded] [--format antora|mkdocs|gfm] [--rigor fast|standard|strict] [--source ID=REPO[@REF]]... [--input PATH]... [--restart] [description]"
user-invocable: false
allowed-tools: ["Bash", "Read", "Write", "Edit", "Glob", "Grep", "Skill", "Agent", "AskUserQuestion", "WebFetch"]
---

# /guide:create

You are the controller of a guide run. You interview the author, set up the guide project, and then orchestrate superpowers to write the guide page by page, each page verified against pinned sources. You never write pages yourself except for small source-verified fixes (ruling R7 of the page-task skill); subagents do.

Paths used below:
- `PLUGIN`: the plugin root, two directories above this skill's base directory.
- `GUIDE`: the guide project directory (absolute).
- `WS`: the subagent-driven-development plan workspace for `docs/guide/plan.md`, resolved with the vendored helper `bash tools/guide/sdd/sdd-workspace docs/guide/plan.md` (run from `GUIDE`). cc-guide ships its own copies of the SDD helper scripts under `tools/guide/sdd/`; never read or run scripts from another plugin's install directory (FR-006).
- `SESSION`: the directory this Claude Code session was started in (as in the preflight skill). Claude Code reads the session's permissions from there and from `~/.claude/settings.json`.
- `HOST` (embedded mode only): the root of the repository the guide documents. The guide project `GUIDE` is one subdirectory of it (default `HOST/guide`), and `HOST/README.md` is the guide's front page (specs/005-embedded-guide).

Run every command from `GUIDE` or with `-C`/`--root`. Never `cd` into `GUIDE/.guide/cache/`.

## Arguments

| Argument | Meaning |
|---|---|
| `--dir PATH` | Target directory; default the current directory |
| `--embedded` | Embed the guide in the existing repository at the target (gfm only; see section 3) |
| `--format antora\|mkdocs\|gfm` | Output adapter; asked in the intake when missing |
| `--rigor fast\|standard\|strict` | Default `standard` |
| `--source ID=REPO[@REF]` | Repeatable; a source to pin (`REPO` is a URL, a local path, or `owner/name`) |
| `--input PATH_OR_URL` | Repeatable; an input to register (never copied) |
| `--restart` | Start a new run even when an unfinished one exists (asks for confirmation) |
| free text | What the guide is about and who reads it |

## 1. Preflight

The `/guide:create` command runs the `guide:preflight` skill first. When its result line is not in this conversation (the skill was invoked directly, as it is on harnesses with no command layer), invoke `guide:preflight` with `create` and `--dir` now. Stop when it stops. Keep its result (`harness`, `prose`, `excalidraw`, `excalidraw_allowed`, `excalidraw_allowed_in`, `multi_agent`, and the superpowers version).

## 2. Resume or new run (FR-013a)

When `GUIDE/guide.yaml` exists:
- When `GUIDE/docs/guide/plan.md` exists, resolve `WS` with `bash tools/guide/sdd/sdd-workspace docs/guide/plan.md` (from `GUIDE`), and run `uv run tools/guide/runs.py resume --workspace "$WS"`.
  - A task number: an unfinished run exists. Without `--restart`, tell the author "Resuming the guide run at task N (tasks 1 to N-1 are complete in the ledger)." and continue at section 7 (Execution) with the existing plan, workspace, and ledger. Trust the commits the ledger names over anything you remember.
  - `done` with no run summary for this plan in `runs/`: continue at section 8 (Final review).
  - `done` with a run summary: the guide exists; suggest `/guide:evolve`, `/guide:preview`, or `/guide:export`, and stop.
- When there is no plan yet, the previous run stopped during setup or spec work: show what exists and continue at the first missing step (guide spec, plan).
- With `--restart`: ask "Start a new run? The existing plan and ledger stay in git history and in the workspace, but the new run will not resume them." Only on yes, move `docs/guide/plan.md` aside (`git mv` to `docs/guide/plan-<date>.md`) and continue at section 5.

## 3. Target directory (FR-005b, FR-001, FR-031)

Run `uv run "$PLUGIN/toolkit/guidecfg.py" discover --dir "<target>"` first (target: `--dir PATH` or the current directory).

- Exit 0 and the printed directory holds `guide.yaml`: an existing guide project (the target itself, or a guide found up to three levels below it, embedded or standalone, for example `docs/guide/`). Resume it as in section 2 with `GUIDE` set to the printed directory. An author who wants a second, new guide next to it passes `--dir`.
- Exit 3 (several guide projects equally close below the target): list them and ask which one to use (`--dir`). Write nothing.
- Exit 4 (no guide project), then by target; the first matching case wins. Decide repository membership first: for a `--dir PATH` that does not exist yet, use its nearest existing parent (`git -C <dir or parent> rev-parse --show-toplevel`). `discover` finds only `guide.yaml`, so also look for a partly scaffolded guide (`tools/guide/adapter.yaml` without `guide.yaml`) in the target and up to three levels below it, skipping hidden directories, `node_modules`, `build`, and `dist`; when one is found below the target, offer to resume it (as the case below, with that directory as the target).
  - **A partly scaffolded guide** (the directory holds `tools/guide/adapter.yaml` but no `guide.yaml`, left by a run interrupted during setup): resume it in the mode its location gives: a separate guide when the directory is not inside a repository or is the top level of its own repository; an in-repo guide below a repository root when its adapter is antora or mkdocs; embedded, with `HOST` the repository's top level, when it is gfm below a repository root. The intake answers are not stored, so run the intake again; the scaffold step keeps the existing files.
  - **Empty directory** (ignoring `.DS_Store`), or a `--dir PATH` that does not exist yet (create it), **not inside a git repository**: a guide in its own repository. This is the flow below; never offer embedded mode here.
  - **The root of an existing git repository** (the top level printed is the target itself) that is not a guide project: ask "This is the root of an existing repository. Embed a gfm guide here (the README becomes the guide's front page), or add an Antora or MkDocs guide in a subdirectory (README untouched)?" Recommend embedding only when the author wants the README to be the front page. `--embedded` answers "embed" without asking; `--format antora` or `--format mkdocs` at a repository root selects the in-repo guide. Embed: `HOST` is the target and the embedded steps below apply. In-repo guide: ask for the subdirectory (default `docs/guide`; it must be empty, new, or a partly scaffolded guide (resume it)), `GUIDE` is that subdirectory, and section "In-repo guide" below applies. On neither, stop as for a non-empty directory.
  - **An empty (ignoring `.DS_Store`) or new directory inside a git repository but not at its root** (for example `docs/guide/` of a code repository): ask "Add an Antora or MkDocs guide here as part of `<toplevel>` (README untouched), create a separate guide in its own repository nested here, or stop?" The in-repo guide is the default when `<toplevel>` is a project repository; a separate guide in its own repository nested here fits a workspace or home directory that happens to be a git repository (`git init` in the target as in section 5, and the author adds the directory to the parent's `.gitignore`). In-repo guide: `GUIDE` is the target and section "In-repo guide" applies. Separate guide: the flow below. A gfm guide that documents the repository is embedded from the repository root instead.
  - **A non-empty subdirectory of a git repository** that is not a guide project: stop with "`<dir>` is inside the repository `<toplevel>` and is not empty. Choose an empty or new subdirectory for an in-repo guide, or run create from `<toplevel>` to embed a gfm guide." Write nothing.
  - **A non-empty directory that is not a git repository**: stop with "`<dir>` is not empty and is not a guide project. Choose an empty directory or a new path with --dir." Write nothing.
- `--embedded` with an empty or non-git target: explain that embedded mode needs the root of an existing repository and stop.
- `--embedded` together with `--format antora` or `--format mkdocs`: explain that embedded guides use GitHub Markdown only in this release (the front page is the README GitHub renders), and offer the in-repo guide in a subdirectory instead (README untouched) or embedding with gfm.
- A separate guide (empty target) keeps the full intake, including the format choice and the remote repository offer.

### Embedded preconditions (before the intake)

Only in embedded mode. `HOST` is the repository root.

1. **Clean tree**: check `git -C "$HOST" status --porcelain`; untracked files inside `GUIDE` alone (a partly scaffolded guide being resumed, section 3) do not count. When it is not empty, ask: "The repository has uncommitted changes. Continue in a new worktree on a working branch (it starts from the last commit; your changes stay where they are and are not part of the guide), or stop and commit or set them aside first?" On stop, write nothing. On continue, step 2 asks only for the branch name and the worktree location: on a dirty tree there is no working branch in place and no direct commit, whatever the current branch is.
2. **Branch**: when the current branch is the default branch (`origin/HEAD`, else `main`, else `master`), ask "You are on `<branch>`. Where should the guide's commits go?" with these options, in this order:
   - "Working branch in a new worktree (recommended)": your checkout stays on `<branch>` and is not touched, which is also safe when other sessions work in the same checkout.
   - "Working branch here": `git -C "$HOST" switch -c <name>` in your checkout.
   - "Commit directly to `<branch>`".
   Offer `guide/<slug>` as the branch name. Propose the worktree location by the `harness` from the preflight result: when `harness == claude`, `$HOST/.claude/worktrees/guide-<slug>` (the Claude Code worktree location); on other harnesses, a sibling directory `<parent of HOST>/<repository name>-guide-<slug>`. The author may change both. Create nothing before the answer. On another branch with a clean tree, ask nothing. Every later commit goes to the branch the author approved.
3. **Worktree** (when chosen):
   - Run `git -C "$HOST" worktree add -b <name> "<path>"`. Use plain git, not a worktree tool of the harness, so the branch keeps the approved name.
   - For a path under `HOST/.claude/worktrees/`, add `/.claude/worktrees/` to `$(git -C "$HOST" rev-parse --path-format=absolute --git-common-dir)/info/exclude` when it is not there yet (create the `info/` directory when it is missing), so the main checkout stays clean. Never change the host's `.gitignore` for it.
   - From here on `HOST` is the worktree and `GUIDE` the same relative path inside it (in-repo guide: the chosen subdirectory; embedded: the subdirectory chosen in the intake). When section 3 created an empty target directory in the main checkout, remove it again if it is still empty.
   - `SESSION` does not change: permission entries are still read from the directory the session was started in.
   - Tell the author the worktree path and branch, and that a later run must point at it (`/guide:create --dir <worktree>/<guide path>` to resume, or a session started there), because guide discovery skips hidden directories such as `.claude/`.

## 4. Intake interview (FR-006, FR-005c)

Ask with AskUserQuestion, at most four questions per call, recommended option first. Use the free-text description and the arguments to pre-fill answers, and skip questions they already answer. Collect:

1. **Subject and audience**: one paragraph you will reuse in the guide spec.
2. **Personas**: default `admin` (Administrator) and `user` (User); allow more or fewer.
3. **Scope**: what is in and out (for example installation, day 2, user onboarding; not upstream development).
4. **Output format** (when no `--format`): `antora` (AsciiDoc, Antora site with the RHDP UI, best for large guides), `mkdocs` (Markdown, MkDocs Material), `gfm` (Markdown rendered on GitHub, no build). Recommend antora for guides with more than about 15 pages, gfm for small guides that live next to code.
   **Theme** (every format, asked right after the format is known): use the `guide:theme` skill, section 1 (Choose), with the format. It lists the built-in packs, the packs for the format, and the others, and offers "Write a project theme later" and "No theme". Record the answer; nothing is written yet. A pack is adopted in section 5 step 4a. Without a pack, an Antora guide gets the neutral look through `branding.theme: neutral` as in question 5, and a MkDocs or gfm guide keeps the look of its backend. When the author picks `neutral` for Antora, both ways give the same pages; the adopted pack is a project theme the author can edit and update, so adopt it.
5. **Branding** (Antora only; do not ask for `mkdocs` or `gfm`, whose adapters support no branding keys). Branding is the logo, the footer, and the favicon; colors and fonts come from the theme. A new Antora guide without a theme pack gets the neutral theme: the vendored Red Hat fonts, a red rule under the header, and an empty footer (`theme: neutral`, `footer: none`). With a theme pack, leave out `theme: neutral`. Ask one question: **"Is this guide about a Red Hat product?"**
   - **Yes**: ask for the short product name (one line, 1 to 40 characters), stored as `logo_text`. The header shows the Red Hat logo layout (the Red Hat hat, a divider, and the name). The default alt text is "Red Hat <name>".
   - **No**: the header shows a text logo without the Red Hat hat (`wordmark`). Propose the guide title when it has at most 40 characters; otherwise ask for a shorter text. The alt text is the wordmark itself.
   Then offer the follow-ups, each optional:
   - **Own logo** instead of the text logo: an SVG file made for a dark background (`logo`), with its alt text (`logo_alt`, required, because only the author knows what it shows).
   - **Footer**: a text with an optional `http` or `https` link instead of the empty footer.
   - **Favicon**: an `.ico`, `.png`, or `.svg` file for the browser tab.
   Do not offer the Red Hat Demo Platform look (its logo and footer; the theme pack `base` keeps only the colors and fonts of the pinned UI bundle); an author who asks for it finds the steps in `$PLUGIN/docs/branding.md`. The accent color (`color`) and the overlay directory `ui/supplemental/` are not part of the intake either; they are later edits described there (FR-021 to FR-023). `color` works only without a project theme.
6. **Sections and voices**: default sections Overview (`concepts`), one per persona (`technical`), Reference (`reference`). With cc-prose present, offer its voice profiles by name instead of the built-in styles.
7. **Rigor**: `standard` (recommended; per-page reviews), `fast` (final review only, about half the review dispatches), `strict` (adds the claim ledger; slower).
8. **Internal part**: whether the guide has internal pages (default no). When yes: the confidential terms (for example customer names) and patterns (for example the ticket key format `\b[A-Z]{2,}-\d+\b`).
9. **Sources**: confirm the `--source` list or ask for repositories and refs. For every product the guide will name (the subject and each product it builds on), make sure the list includes that product's own repository or documentation URL, so the guide can define it from its own source (FR-043); propose the missing ones. Ask whether any upstream change requests (pull requests) should be documented as experimental content (FR-015): for each, the number and whether it is merged on the default branch (`on-main`) or still open (`in-review`).
10. **Inputs**: confirm the `--input` list or ask for transcripts, tickets, links, and notes. For each input ask whether it is confidential (FR-005).
11. **Cluster connections** (optional): name, kubeconfig path (stored as a reference only), context, disposable (default no).
12. **Scheduled drift check** (FR-025b): offer the weekly GitHub workflow; default no.
13. **Remote repository** (FR-005c): offer to create one, private by default. When yes, ask for the owner/name and visibility, and remember that creating it needs a final confirmation in section 5. Separately, ask once whether to push after each completed task (default no). Without the push opt-in the run only commits locally.
14. **GitHub Pages** (separate guide with format `antora` or `mkdocs` only): ask "Publish the shareable view on GitHub Pages? (default no)". When the remote is or will be private, say first that the site is public on the web regardless of repository visibility and that Pages from a private repository needs a paid GitHub plan. The internal view is never published.

Record the answers in your working notes. Do not write files yet.

### Embedded intake (FR-002, FR-005, FR-006, FR-007)

In embedded mode the intake changes as follows; everything else stays as above.

- **Guide subdirectory**: default `guide`; the author may choose another name. When `HOST/<name>` exists, is not empty, and is not a guide project or a partly scaffolded guide, ask for another name (never merge into an unrelated directory). `GUIDE` is `HOST/<name>`.
- **Developer README**: default `DEVELOPMENT.md` at the repository root; the author may choose another path. It receives the development material of the old README (section 5a).
- **Format**: fixed to `gfm`; do not ask question 4. When the author asks for Antora or MkDocs, explain: "Embedded guides use GitHub Markdown in this release, because the front page is the README that GitHub renders. A guide in Antora or MkDocs lives in its own repository." Offer to continue with gfm or to stop.
- **Branding**: not asked (gfm).
- **Theme**: asked as above for `gfm` (the format is fixed, so ask it first). Say that a theme shapes the locally rendered pages and the PDF; GitHub's own rendering of the pages, including the front page, cannot be themed.
- **Internal part**: not asked. When the author asks for internal pages, explain: "An embedded guide has no internal part, because everything in the repository is visible to its readers. A guide with internal pages must be a separate repository." Confidential terms and patterns are still asked when inputs are confidential; they go to `confidential.local.yaml` in `GUIDE` (git-ignored), never into `guide.yaml`.
- **Inputs**: a confidential input is registered as `location: local:<id>` in `inputs.yaml`; its real location is written only to the `inputs` map of `confidential.local.yaml`. Committed files, run summaries, and findings never name it.
- **Pull request check** (FR-025): offer "Check every pull request for changes to files the guide cites? (default no)". Explain the `guide-skip` label that maintainers use when a change does not touch documented behavior.
- **Scheduled drift check**: offered as today.
- **Remote repository**: not offered (question 13 is skipped); the guide lives in the host repository. Ask only whether to push after each completed task (default no).
- **GitHub Pages**: not offered (question 14 is skipped); a gfm guide renders on GitHub.

## 5. Project setup

Tell the author what you are about to create, then:

1. **Repository**: `git init -b main "$GUIDE"` when it is not a git repository yet.
2. **Scaffold and toolkit**: `bash "$PLUGIN/scripts/scaffold-project.sh" --format <format> --title "<title>" "$GUIDE"`. It copies the adapter scaffold and installs the toolkit as `tools/guide/` (scripts, `VERSION`, `adapter.yaml`, templates, validate allowlist).
3. **Configuration**: write `guide.yaml` from `$PLUGIN/templates/guide.yaml` with the intake answers (title, format, personas with their entry pages, sections and voices, rigor, internal part, confidential terms and patterns, clusters, `drift.schedule`). Write `guide-rules.yaml` with `rules: []` (page tasks add their rules). Write `styleguide.md` from `$PLUGIN/templates/styleguide.md` with the terms you know so far. For every Antora guide, write the branding answers as the `branding` block of `guide.yaml` (the template has a commented example): exactly one of `logo_text`, `wordmark`, or `logo` (with `logo_alt`), then `theme: neutral` (only when the author chose no theme pack), then `footer: none` unless the author gave a footer text, then `favicon` when given; leave out the other keys. Copy an own logo or favicon file into `GUIDE/branding/` (for example `branding/logo.svg`), point the block at the copy with a path relative to the guide root, and never move or change the original; the copy is committed with the scaffold in step 9, and step 7 validates the block. Make sure `.gitignore` contains `.guide/`, `.superpowers/`, `.opencode/` (OpenCode writes an in-project plugins dir there when cc-guide is installed for OpenCode in the guide project), `node_modules/`, `build/`, and `dist/`.
4. **Tool chain**: run `npm install` in `GUIDE` (every format has a `package.json`: Antora or markserv, plus Playwright and js-yaml for the PDF printer; it installs into `node_modules/`), then `make doctor`. Stop with doctor's hints when a system tool is missing.
   4a. **Theme** (when the author chose a pack): use the `guide:theme` skill, section 2 (Show and adopt), with `GUIDE` and the pack. It stages the pack outside the guide, shows it with a preview, and writes `theme/` and the `theme` block of `guide.yaml` after the author approves, before the scaffold commit of step 9. When the author declines here, go on as without a pack: for an Antora guide add `theme: neutral` to the `branding` block. For "Write a project theme later" write no theme; an Antora guide gets `theme: neutral` until then, and `$PLUGIN/docs/themes.md` describes how to replace it.
5. **Pin the sources** (FR-007): `uv run tools/guide/fetch.py pin --source <id>=<repo>[@<ref>] ...` writes `baseline.yaml` with full commit SHAs. Then `uv run tools/guide/fetch.py fetch`.
   - When a source cannot be fetched (private, unreachable, missing credentials), name it and ask: "Continue without verifying `<id>`? Pages cannot cite it until it is fetched." On yes, run `fetch.py fetch --allow-unverified`, which marks it `status: unverified`; on no, stop.
   - For each change request from the intake, read its head with `gh api repos/<owner>/<name>/pulls/<n> --jq .head.sha` and add it to `baseline.yaml` `change_requests` with `state`, `tier`, and an `anchor` slug for its experimental section (FR-015).
   - Add source `attributes` the author wants on pages (for example a product version), confirmed against the pinned source.
6. **Register the inputs** (FR-005): for each input, refuse a location inside `GUIDE` (raw inputs are never copied or committed) and ask the author to keep it elsewhere; compute `shasum -a 256` for files (leave empty for links you do not fetch); write `inputs.yaml` entries with `id`, `kind`, `location`, `role`, `sha256`, `confidential`, `registered`.
7. **Validate**: `uv run tools/guide/guidecfg.py validate`. Fix and repeat until it passes.
8. **Drift workflow** (when opted in): render `$PLUGIN/templates/guide-drift.yml` to `.github/workflows/guide-drift.yml` as in section 11 (`{{GUIDE_DIR}}` becomes `.`; an in-repo guide uses its path inside the repository, see section 11) and set `drift.schedule` in `guide.yaml` to its cron expression (weekly by default). Tell the author that private sources need a repository secret `GUIDE_SOURCES_TOKEN` with read access.
9. **Commit**: `chore: scaffold guide project` with the trailer `Assisted-By: 🤖 Claude Code`.
10. **Remote** (when opted in): show the exact command, for example `gh repo create <owner>/<name> --private --source "$GUIDE" --remote origin`, and run it only after the author confirms name and visibility once more. Push only when the author opted into pushes.

### Embedded setup (FR-002, FR-003, FR-007, FR-011)

In embedded mode, section 5 changes as follows. Until the move plan is approved (section 5a), nothing outside `GUIDE` changes.

1. **Repository**: no `git init`; the host repository holds the guide. No remote is created.
2. **Scaffold**: `bash "$PLUGIN/scripts/scaffold-project.sh" --format gfm --title "<title>" --embedded "$GUIDE"`. It skips `internal/`, installs the pointer page `docs/README.md` (the front page replaces the table of contents), and adds `confidential.local.yaml` to the guide's `.gitignore`.
3. **Configuration**: write `guide.yaml` as above with `format: gfm`, `internal.enabled: false`, empty `confidential_terms` and `confidential_patterns`, and the `embedded` block (the template has a commented example): `front_page: ../README.md`, `developer_readme` only after section 5a moved something, `stubs: []`, `pr_check: on|off` from the intake. Write `confidential.local.yaml` (from `$PLUGIN/templates/confidential.local.yaml`) when there are confidential terms, patterns, or inputs.
4. **Tool chain**: `npm install` and `make doctor` in `GUIDE`, as above; then step 4a (theme) as above.
5. **Pin the sources**: `uv run tools/guide/fetch.py pin --source self=.. --source <id>=<repo>[@<ref>] ...`. `self` is the host repository: the committed HEAD of the current branch, `ref` the default branch, `web` from a GitHub `origin`. It is read in place and exported outside the repository (`uv run tools/guide/fetch.py where self` prints the snapshot); it is never cloned into `.guide/cache/`. Then `uv run tools/guide/fetch.py fetch`.
6. **Inputs**: register them as above (`local:<id>` for confidential ones).
7. **Validate**: `uv run tools/guide/guidecfg.py validate --allow-missing-front-page` (the front page does not exist in its final form yet).
8. **Session files**: when the author approves a session settings file at the host root (for example `.claude/settings.local.json` for an Excalidraw permission), add its path to `$(git -C "$HOST" rev-parse --path-format=absolute --git-common-dir)/info/exclude` (untracked; create the `info/` directory when it is missing; `.git` is a file inside a linked worktree, and the common exclude file also covers the main checkout where `SESSION` lives), never to the host's `.gitignore`.
9. **No commit yet**: the guide subdirectory stays uncommitted until the author approves the move plan, so a declined plan leaves the branch exactly as it was (section 5a commits the scaffold and the consolidation together). The host's own files are untouched.

Workflows (section 5 step 8 and the pull request check) are installed after section 5a, see "Workflows" below.

### In-repo guide (brainstorm/11-in-repo-guide)

An Antora or MkDocs guide in a subdirectory of an existing repository (for example `docs/guide/`) that is not embedded: the README stays the author's, nothing is consolidated, and the repository is no `self` source (pin it like any other source when the guide describes it). `HOST` is the repository's top level, `GUIDE` the subdirectory.

- **Preconditions**: as in "Embedded preconditions" (clean tree or a new worktree; a working branch, in a worktree by default, offered on the default branch).
- **Intake**: section 4 with these changes. Format: antora or mkdocs (a gfm guide that documents the repository is embedded instead), followed by the theme question as above. Question 8: no internal part, because code repositories are often public; ask for confidential terms and patterns only when inputs are confidential, and keep them in `confidential.local.yaml`. Question 13: no remote is created (the repository's `origin` is used); ask only whether to push after each completed task. Questions 12 and 14 (drift check, GitHub Pages) are offered.
- **Setup**: section 5 with these changes. No `git init` (step 1) and no remote (step 10). Scaffold with `bash "$PLUGIN/scripts/scaffold-project.sh" --format <format> --title "<title>" --in-repo "$GUIDE"` (no `internal/`, `confidential.local.yaml` git-ignored). Confidential terms, patterns, and the real locations of confidential inputs (registered as `local:<id>` in `inputs.yaml`) go to `confidential.local.yaml` from `$PLUGIN/templates/confidential.local.yaml`, never into `guide.yaml`, `inputs.yaml`, run summaries, or findings. Commits contain only files inside `GUIDE` and, for workflows, `HOST/.github/workflows/`.
- **Session files**: as in embedded setup step 8 (the path goes to the repository's `info/exclude`, never to its `.gitignore`).
- **Leak check in CI**: confidential terms and patterns stay in `confidential.local.yaml`, which is never committed, so the leak check in CI cannot see them (the Pages and drift workflows run without the file). When the guide has confidential terms and GitHub Pages is on, tell the author to run `make check` before every push: a pushed branch of a public repository already shows the page sources, and a push or merge to the default branch publishes the site.
- **Workflows**: see section 11.

## 5a. Consolidation (embedded mode only, FR-016 to FR-024)

Consolidation runs only here, never in evolve (FR-032). Nothing outside `GUIDE` changes before the author approves the move plan (FR-018).

1. **Inventory**: `uv run tools/guide/embed.py inventory --format yaml`. It lists the documentation the host has at HEAD (root README in any format, `.github/README*`, `docs/README*`, `CONTRIBUTING*`, `CODE_OF_CONDUCT*`, `SECURITY*`, `SUPPORT*`, `INSTALL*`, `USAGE*`, `CHANGELOG*`, `LICENSE*`, `docs/`, `doc/`, `documentation/`, documentation sites), the headings of README-like files, and the package manifests that publish the README.
2. **Classify** every file, or every section of a file that mixes audiences (use the headings), into one destination:
   - `input`: instructional user-facing material (how to install, configure, and use). It is registered as guide input and verified like any input; only verified facts reach the pages, never copied text. A non-Markdown root README (`README.rst`, `README.adoc`) is `input` plus `remove` or `relocate`, so there is never a second root README; explain that the front page replaces it with a Markdown README.
   - `author-region`: landing-oriented sections of the root Markdown README (pitch, context, usage examples). The default for landing material (specs/006 FR-012): the section stays in place as author-owned text above the guide region, byte-identical, and nothing in it is registered, verified, rewritten, or dropped. The author can change any destination before approval, as today.
   - `developer`: development material (contributing, building from source, running tests, releasing). It moves to the developer README with its text unchanged except heading levels and relative links (FR-021).
   - `keep`: `LICENSE*` (always kept where it is), community health files where GitHub detects them (`CONTRIBUTING`, `CODE_OF_CONDUCT`, `SECURITY`, `SUPPORT` at the root, in `.github/`, or in `docs/`; link them from the developer README instead of merging them), and the changelog.
   - `remove` (always with `stub: true`, except a root or `.github` README): documentation absorbed into the guide (for example `docs/install.md`, `USAGE.md`). Mark it `input` with `stub: true`: it is read as input, then replaced by a stub that keeps old links working (FR-023).
   - An existing documentation site (a generator configuration with its content directory) defaults to `keep`, with its pages as `input` entries; it is removed with stubs only when the author changes that destination (FR-017).
   - `.github/README*`: GitHub shows it in place of the root README, so it is `remove` or `relocate` (never a stub).
   - A host without a README gets a new front page and no developer README unless there is development material elsewhere to move.
3. **Write the move plan** to `.guide/runs/<run-id>/move-plan.yaml` (data-model in the plugin's embedded docs): `self_revision` (the inventory's `self_revision`), `developer_readme` (`../DEVELOPMENT.md` or the intake path), `developer_readme_exists`, `entries` (path relative to the guide root, `section` or null, `destination`, `stub`, `to`), `manifests`, and `absolute_links` (true when a manifest publishes the README, so the front page renders outside GitHub; ask the author).
4. **Show the plan** as a table (path, section, destination, stub, relocation target), then the list of every removal and stub, the flagged manifests, and where the developer sections go (appended under `## Moved from the README` when the developer README exists). Let the author change any destination; update the plan file and show it again.
5. **Approval**: ask "Apply this move plan?" Run `uv run tools/guide/embed.py apply --plan .guide/runs/<run-id>/move-plan.yaml --dry-run` first and show its operations, then run it without `--dry-run`. `apply` refuses a dirty host tree, missing paths, removals of `LICENSE` or non-documentation files, stubs on a root or `.github` README, and unknown sections; fix the plan and ask again.
6. **Decline**: when the author declines, stop. Nothing outside `GUIDE` has changed and nothing was committed. Offer to remove the uncommitted guide subdirectory (`git -C "$HOST" status --porcelain -- <guide dir>` shows what would go); remove it only on yes.
7. **Commit** the guide subdirectory (the scaffold, configuration, and `inputs.yaml`) with the developer README, the stubs, and the relocations and removals: stage exactly those paths (`git -C "$HOST" add -- <guide dir> <paths apply reported>`) and commit `chore: add the embedded guide and consolidate documentation` with the trailer. Without `author-region` entries the old README stays until the front page task replaces it; with them, `apply` already rewrote it (markers below the retained landing text) and the front page task fills the region between the markers.

## 6. Guide spec and plan (FR-008)

### 6a. Research notes

Get the run id with `uv run tools/guide/runs.py run-id --command create` (`<YYYY-MM-DD>-create[-<n>]`) and keep it for the whole run. Read every registered input. Write research notes to `.guide/runs/<run-id>/research.md` (local and git-ignored): the claims each input makes, with the input id, and for each claim the source locations that could confirm or refute it. Never copy raw input text into a committed file. Mark claims from confidential inputs as internal-only.

### 6b. Guide spec

Invoke the superpowers `brainstorming` skill with these instructions added:

> Write the spec to `docs/guide/spec.md` (not `docs/superpowers/specs/`). The subject, audience, personas, sections, voices, rigor, format, and internal part are already decided: <intake summary>. Research notes are in `.guide/runs/<run-id>/research.md`. The spec starts with a `## Why` section, the why card from `$PLUGIN/skills/page-task/overview-contract.md`: all seven slots, each written as a bold label (`**Problem.**`) or a table row naming the slot, for a reader who knows none of the products, each factual sentence with its source, and each product defined from its own pinned source. The Problem slot is a situation the reader has today, never a defect of the documentation or the release process (release skew and version lines go to Status and limits); the Outcome slot speaks to the reader, not as a capability list; Use cases pairs reader situations with the capabilities that answer them. Take the reader's situation from the integrating source when it states one; otherwise leave the slot marked `(author)` with your best proposal and list it under open questions, so the author decides at the approval gate. Purpose describes the reader's outcome, not the guide's method. The start page outline follows the contract's start page shape (opening addressed to the reader, a "Start here" line per persona on the first screen, at least one use case, then the parts) and carries the card's content; repository layout and implementation detail go to the architecture or reference pages. The spec then describes the guide: purpose, persona journeys, the page list per section with a one-paragraph outline each, the diagrams (name, what it shows, which page uses it), the proposed captured visuals per page (name, kind `web` or `cli`, what it shows, why the page needs it; specs/008-captured-visuals FR-031), experimental content per change request, what goes into the internal part, and open questions. It never contains confidential terms outside the internal-part section and never quotes inputs. Visuals are proposed only for tools that run standalone in a container (a web UI such as an `mlflow server` image) or as a CLI in a container; for a tool whose UI exists only inside a platform that cannot be started in a throwaway environment (for example a cluster dashboard), propose none and note under open questions that platform-only UIs are out of scope (FR-032). Every visual uses fictional seed data only.

### 6b2. Visuals and podman (FR-031a)

When the spec proposes visuals and preflight reported `podman=missing`: say "Visuals are planned, but podman is not available in this session, so they cannot be captured now." Ask whether to continue with placeholder visuals (a recipe entry and a sidecar marked `placeholder: true`, no image, captured later with `make visuals`). On yes, record a ruling, keep the visual tasks, and after they wrote their recipe entries run `uv run tools/guide/visuals.py placeholder <names>`. On no, remove the visuals from the spec and note why.

### 6c. Excalidraw check (FR-003)

When the spec plans diagrams and preflight reported `excalidraw=missing`: warn "Diagrams are planned but the Excalidraw MCP tools are not available in this session. Install the server (`yctimlin/mcp_excalidraw`, see `$PLUGIN/docs/settings.md`) and restart, or continue with placeholder images that name the missing diagrams." Ask whether to continue with placeholders; on yes record a ruling and mark the diagram tasks as placeholder tasks. The Excalidraw permission wiring in the rest of this subsection is Claude Code only (FR-010): when `harness` is not `claude` there is no settings file to check, so if the tools are available use them and if they are absent fall back to placeholders as above, then skip the rest of this subsection. On Claude Code, when the tools are available, check that this session may use them. The allow entry counts only in a file Claude Code reads for this session: `SESSION/.claude/settings.local.json` or `SESSION/.claude/settings.json` (at the git toplevel when `SESSION` is inside a repository), or `~/.claude/settings.json`; the guide project's settings apply only to sessions started in `GUIDE`. When the preflight result is stale or missing, run `bash "$PLUGIN/scripts/deps.sh" --harness claude --dir "$GUIDE" --session-dir "$SESSION"`. When `excalidraw_allowed` is false, or `excalidraw_allowed_in` lists only files in `GUIDE/.claude/` while `SESSION` is another directory, offer to add `mcp__excalidraw` to `SESSION/.claude/settings.local.json` `permissions.allow` (a permission prompt once stalled a diagram task for hours, and an entry in the wrong file let the classifier deny `clear_canvas` and `import_scene` to a subagent). Mention that adding it to `GUIDE/.claude/settings.local.json` as well covers future sessions started in the guide project. Write only what the author agrees to, merge into an existing file, and never drop entries that are already there.

### 6d. Guide plan

Invoke the superpowers `writing-plans` skill with these instructions added:

> Write the plan to `docs/guide/plan.md` (not `docs/superpowers/plans/`). One task per page or diagram, headed `### Task <N>: <page or diagram>` so `task-brief` can extract it. Diagram tasks and visual tasks come before the pages that show them. Each page task lists: the page path, the outline, the section voice, the facts to verify with source hints (`<source-id>:<path>` candidates from the research notes), the content rules to add to `guide-rules.yaml` for the page (require, forbid, require_order), the persona, and whether it is internal. The start page task and each section overview task also say "follows `overview-contract.md`" and give, for every product the page names, the source hint of that product's own definition. Each diagram task lists the diagram name, what it shows, the entities and their palette colors, the page that shows it, and source hints for where each entity runs and what it connects to (the product's own architecture documentation for its parts). Each visual task lists the visual name, its kind, the environment (a container image with tag or digest, its port for a web UI, the baseline source it shows), the fictional seed data and seed steps, the steps or the command, highlights and the crop, masks for volatile values, and the page that embeds it; it writes the entries to `visuals.yaml` and the seed files under `visuals/seed/` and passes `uv run tools/guide/visuals.py validate`. A page task that embeds a visual cites `visual:<name>` and reads the visual's sidecar as its source. Every task's steps follow `page-procedure.md` (pages and visuals) or the `guide:diagrams` skill (diagrams); do not restate them. Include this Global Constraints section verbatim: <rendered global constraints>.

Render the Global Constraints from `$PLUGIN/skills/page-task/global-constraints.template.md` with the values from `guide.yaml`, `baseline.yaml`, `inputs.yaml`, and the preflight result (attributes from `uv run tools/guide/attrs.py list`, which prints one `name=value` per line for every format; `{{ATTRIBUTES}}` takes the names, the format rules below, the push opt-in, and `{{EMBEDDED_RULES}}`: empty for a guide in its own repository, the embedded rules in the template's comment for an embedded guide). `{{FORMAT_RULES}}` per format (the page procedure has the full snippets):

| Format | Format rules for the Global Constraints |
|---|---|
| antora | AsciiDoc, one sentence per line; source block as `// Sources:` lines; expectations as `// expect:`; baseline values as `{<name>}` (listings need `subs="attributes+"` and no `${VAR}`); experimental labels through `ROOT:partial$experimental-<tier>.adoc` with the anchor on the section heading; images `image::<name>.svg["<alt>",role=expand]` with quoted alt text; pages under `content/modules/ROOT/pages/`, internal pages under `internal/modules/internal/pages/` |
| mkdocs | Markdown; source block and expectations as HTML comments; baseline values as `{{= attr("<name>") }}`; admonitions `!!! <type>` with a four-space indented body; experimental labels `{{= experimental("<tier>", "<feature>", <n>) }}` under a heading with `{ #<anchor> }`; pages under `docs/`, internal pages under `docs/internal/` |
| gfm | GitHub Markdown; source block and expectations as HTML comments; baseline values as generated regions `<!-- guide:attr <name> -->...<!-- /guide:attr -->` (never inside listings), rewritten by `make site`; GitHub alerts for admonitions; experimental labels as IMPORTANT alerts with the fixed first line after an `<a id>` anchor; diagrams linked to their full-size SVG; pages under `docs/` with the order in `docs/SUMMARY.md`, internal pages under `internal/` |

Commit the spec and the plan (`docs(guide): add guide spec and plan`).

### 6e. Approval gate

Show the author the spec's `## Why` card first, in full, and ask whether a reader who knows none of the products would understand why the product exists, what it is for, what they get, and why to care; the card is what the start page will say. Point out every slot marked `(author)`: the Problem, Outcome, and use-case situations that no source states. Ask the author to confirm or rewrite them in the reader's words; their approval makes them the guide's decision, and the start page cites them as `why:` entries. A Problem that describes the documentation (release skew, version lines) instead of the reader's situation goes back to the author before approval. Then show the page list (per section, with personas and voices), the diagrams and the proposed visuals (approved together, each with what it shows and why the page needs it), the experimental items, the internal pages, the rigor, and the estimated number of review dispatches. Ask for approval. Nothing is written into the content directories before the author approves. On requested changes, update the spec or plan and ask again.

## 7. Execution (FR-009 to FR-012, FR-021 to FR-024)

Invoke the `guide:page-task` skill's setup (workspace files, pre-seeded rulings), then invoke the superpowers `subagent-driven-development` skill on `docs/guide/plan.md` with these additions:

- The dispatch additions and rigor profile from the page-task skill (`fast`: no per-task reviews; `standard`: per-task reviews; `strict`: reviews plus `make check STRICT=1` and claim identifiers).
- The pre-seeded rulings R1 to R8 recorded first in the ledger.
- Implementer reports list Findings (input claims the sources contradict) and Upstream candidates. For each Finding, log `Task <N>: finding rejected-by-source: <input id> claims <claim> (<source-id>:<path>:<lines> says <what>)`. Collect each Upstream candidate for the wrap-up.
- Before applying a reviewer's factual correction, open the cited pinned source yourself (FR-012). Apply it only when the source supports it; otherwise log it as rejected by source with the location.
- **Diagram tasks**: the implementer follows the `guide:diagrams` skill, including its claims file (FR-044). Before the task counts as complete, you (the controller) run `uv run tools/guide/diagram_check.py check <scene>` and `uv run tools/guide/diagram_check.py claims <scene> --claims <round>/claims.yaml` on the round's files, verify the claims against their sources (diagrams skill step 8), then `uv run tools/guide/diagram_check.py crops <png> --scene <scene> --out .guide/diagrams/<name>/round<N>/crops`, read every tile and finding crop, and write your verdict to `.guide/diagrams/<name>/round<N>/review.md` (FR-023a). At most two automated fix rounds; then hand the diagram to the author on the canvas ("open for manual edit"), wait for "done", and export, check, and review again (FR-023b).
- **Visual tasks**: after the visual tasks of a batch are complete (before the pages that embed them), you (the controller) run `make visuals` once (podman available) and read its summary: every visual must be `captured` or `skipped`. A `failed` visual goes back to its task with the summary line and the debug image path (`.guide/visuals/<run-id>/debug/`); after two failed rounds, record a ruling and continue with a placeholder (`uv run tools/guide/visuals.py placeholder <name>`). Without podman (placeholders agreed in 6b2), skip the capture.
- **Pushes**: when the author opted in, push after each completed task. When a push fails (for example a locked SSH agent), keep committing locally, report the failure once, retry after the next completed task, and keep a list of unpushed commits.
- **Stalls**: when an implementer stalls or ends its turn early, resume it once with "finish"; if it stalls again, re-dispatch the task fresh from the ledger's base commit and record a ruling.

## 8. Final review (FR-013)

Run `make check`, then `uv run tools/guide/check.py --structure` (every persona's entry page exists and every section is in the navigation; for an embedded guide the navigation is the front page, see section 10). Then invoke superpowers `requesting-code-review` for the whole run (base of task 1 to HEAD) with `final-review-addendum.md`, the deferred-minor and parked ledger lines, and the built sites. Apply the fixes in one fix round (re-verify factual corrections against the pinned sources first), run `make check` again, and commit (`docs(guide): final review fixes`). Then walk every deferred minor and parked line in the ledger and confirm each one now has either a fix commit or a recorded ruling; record the missing rulings before the wrap-up (FR-013, FR-014).

## 9. Wrap-up (FR-014, FR-031)

1. **Upstream findings**: for each collected Upstream candidate, add it with `uv run tools/guide/runs.py findings-add --source <id> --kind <kind> --location <path>:<lines> --quote "<text at the pinned commit>" --summary "<one sentence>" --evidence "<what contradicts what>"`. Kinds: `doc-drift`, `stale-reference`, `dead-config`, `missing-doc`, `naming-ux`, `bug`.
2. **GitHub Pages** (when opted in): render `$PLUGIN/templates/guide-pages.yml` as in section 11. When the owner and repository of the remote are known, set the site URL `https://<owner>.github.io/<repo>/`: `site.url` in `site.yml` (Antora; never in `site-internal.yml`) or `site_url` in `mkdocs.yml`. Write the `pages` block to `guide.yaml` (`pages.enabled: true`, and `pages.url` with the same URL when known; the template has a commented example) and run `uv run tools/guide/guidecfg.py validate`. Commit `ci: publish the guide with GitHub Pages`. With a GitHub remote, show `gh api -X POST repos/<owner>/<repo>/pages -f build_type=workflow` (it switches Pages to deploy from GitHub Actions) and run it only after the author approves; the next push to the default branch then publishes the site (for a guide on a working branch: once that branch is merged).
   **Visual drift workflow** (when the guide has visuals): offer the scheduled visual drift check of section 11; render it only when the author agrees and commit it (`ci: check captured visuals for drift`).
3. **Run summary** (an embedded guide adds the dropped claims and keeps `local:` inputs to their ids, see section 10): `uv run tools/guide/runs.py summary --workspace "$WS" --run-id <run-id> --command create --rigor <rigor> --model "<your model name>" --effort <high|xhigh>`. It writes `runs/<run-id>.md`.
4. **Commit** the findings and the run summary (`docs(guide): run summary <run-id>`), and push when opted in.
5. **Canvas**: when diagram tasks backed up the author's canvas, ask whether to restore the author's drawing now or keep the last diagram on the canvas. Restore as in the `guide:diagrams` skill step 2 (`clear_canvas`, check that `elements_count` is 0, `import_scene` from the backup, check the count), and name the backup path either way.
6. **Report to the author**:
   - the guide location, format, page count per persona, diagrams, and captured visuals (placeholders named, with `make visuals` as the next step)
   - every ruling from the ledger ("Rulings I made"), in order, each with what it costs if wrong (FR-014)
   - findings rejected by source, and the upstream findings collected (suggest `/guide:upstream`)
   - unpushed commits, if any
   - with a worktree: its path and branch, that a pull request is opened from that branch, and that `git -C <main checkout> worktree remove <path>` cleans it up after the merge (run it only when the author asks)
   - with GitHub Pages: the site URL; when Pages was not switched on (declined, or no remote yet), the `gh api` command from step 2 and that deploys fail until Pages is switched on; for a private remote, that the site is public on the web
   - next steps: `/guide:preview`, `/guide:export`, `/guide:validate` (when clusters are configured)

## 10. Embedded guides: additions to sections 6 to 9

- **6b spec**: the front page (`../README.md`, the host README) is the start page and the navigation (FR-008a); its outline follows `$PLUGIN/skills/page-task/front-page-contract.md` and `overview-contract.md`. Old README statements are claims to verify; list the ones the pinned code contradicts under open questions with the contradicting location.
- **6d plan**: the front page task is the first page task, says "follows `front-page-contract.md` and `overview-contract.md`", and names the badges and logo to keep (when the move plan kept landing sections as the author region, they stay in the author text above the markers, and the task fills the region between the markers instead of rewriting the file). The page plan maps every stubbed path from the move plan to the page that covers its content (or to the front page when nothing does). Add to the format rules: "Embedded guide: the front page is `../README.md`; links into the guide use host-relative paths `<guide dir>/docs/...` (absolute `<web>/blob/<ref>/...` links when the move plan set `absolute_links`); `self:` citations never name files inside `<guide dir>/`, the front page, the developer README, or a stub; read the `self` source in the directory printed by `uv run tools/guide/fetch.py where self`."
- **7 execution**: the front page task and its review use the front page contract (page-task dispatch additions). After the last page task, run `uv run tools/guide/embed.py retarget <old path>=<new page> ...` with the plan's map, then `make check`. Both paths are relative to the host repository root, not to the guide root as in the move plan (for example `docs/install.md=guide/docs/admin/install.md`).
- **8 final review**: `make check` and `uv run tools/guide/check.py --structure` cover the front page (ownership comment, persona links, section titles), the stubs (marker and link), and the developer README links. After the last check: `uv run tools/guide/fetch.py rebaseline --to self=HEAD` (fingerprints of every cited host file and the front page blob), then `uv run tools/guide/embed.py front-page-status --record`, and commit `baseline.yaml` (`chore(baseline): record the embedded guide baseline`).
- **9 wrap-up**: the run summary lists dropped claims (old documentation statements the pinned sources contradict) with their source locations; log each in the ledger as `Task <N>: claim dropped: <input id> claims <claim> (<source-id>:<path>:<lines> says <what>)`. Offer upstream findings only for material that stays in place (kept files, the documentation site), never for files consolidation removed or rewrote. Run summaries and findings name `local:` inputs by id only. Mention the `guide-skip` label when the pull request check was installed.

## 11. Workflows

All workflow templates contain `{{GUIDE_DIR}}`, the working directory of their steps. Render it to `.` for a separate guide (the result equals the previous template) and to the guide subdirectory name for an embedded guide.

- **Scheduled drift check** (when opted in): render `$PLUGIN/templates/guide-drift.yml` to `.github/workflows/guide-drift.yml` at the repository root (the host root in embedded mode; GitHub reads workflows only there).
- **Pull request check** (embedded, when opted in, FR-025 to FR-028): render `$PLUGIN/templates/guide-pr-check.yml` to `HOST/.github/workflows/guide-pr-check.yml` and set `embedded.pr_check: on`. It runs `drift.py --pr` for the `self` source only, with read-only permissions, and passes for pull requests labelled `guide-skip`.
- **Visual drift** (when the guide has visuals and the author agrees, specs/008-captured-visuals FR-036): render `$PLUGIN/templates/guide-visuals.yml` to `.github/workflows/guide-visuals.yml` at the repository root with `{{GUIDE_DIR}}` as above. It runs `visuals.py drift` weekly and on manual dispatch on `ubuntu-latest` with the runner's podman, needs no secrets, reads the repository only, and puts the drift report into the job summary. Offer it in the wrap-up.
- **GitHub Pages** (separate Antora or MkDocs guide, when opted in): render `$PLUGIN/templates/guide-pages.yml` to `.github/workflows/guide-pages.yml` with `{{GUIDE_DIR}}` as `.` and `{{BRANCH}}` as `main`. It is installed in the wrap-up (section 9), never at setup, so pushes made during page tasks never deploy a half-written guide. On every push to `main` it runs `make site` and the leak check, then publishes `build/site`; it needs no secrets.
- **In-repo guide**: every workflow goes to `HOST/.github/workflows/` with `{{GUIDE_DIR}}` set to the guide's path inside the repository (`git rev-parse --show-prefix` without the trailing slash) and, for GitHub Pages, `{{BRANCH}}` set to the default branch. Before GitHub Pages, run evolve section 3a steps 2 to 6 (repository, existing workflow, GitHub `origin`, existing Pages site, visibility and branch) and stop on their refusals.
- Before writing any of these files, check that the target path does not exist; when it does, stop and ask for another file name. Never overwrite a workflow.

## Rules

- Every outward action (creating the remote, pushing, filing anything) is shown in full and runs only after the author's explicit approval.
- Raw inputs never enter the guide project; the input register holds references and checksums only.
- Subagents are dispatched without a model override.
- Commit messages end with the trailer `Assisted-By: 🤖 Claude Code`.
- No em dash or en dash characters in anything you write.
