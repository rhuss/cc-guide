"""Workflow templates: guide-drift.yml and guide-pr-check.yml (specs/005-embedded-guide, T044)."""
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

import guidecfg

TEMPLATES = Path(__file__).resolve().parents[2] / "guide" / "templates"


def render(name: str, guide_dir: str, branch: str = "main") -> dict:
    text = (TEMPLATES / name).read_text().replace("{{GUIDE_DIR}}", guide_dir).replace("{{BRANCH}}", branch)
    assert "{{" not in text.replace("${{", "")
    data = yaml.safe_load(text)
    data["on"] = data.pop(True, data.get("on"))   # YAML 1.1 reads the key `on` as true
    return data


def test_drift_workflow_separate_guide_runs_from_the_root():
    data = render("guide-drift.yml", ".")
    assert data["defaults"] == {"run": {"working-directory": "."}}
    assert data["permissions"] == {"contents": "read", "issues": "write"}
    assert set(data["on"]) == {"schedule", "workflow_dispatch"}
    steps = data["jobs"]["drift"]["steps"]
    assert any("drift.py --check" in s.get("run", "") for s in steps)


def test_drift_workflow_embedded_guide_runs_from_the_subdirectory():
    embedded, separate = render("guide-drift.yml", "guide"), render("guide-drift.yml", ".")
    assert embedded["defaults"] == {"run": {"working-directory": "guide"}}
    assert embedded["jobs"] == separate["jobs"]


def test_pr_check_workflow():
    data = render("guide-pr-check.yml", "guide")
    assert data["permissions"] == {"contents": "read"}
    assert data["defaults"] == {"run": {"working-directory": "guide"}}
    assert data["on"]["pull_request"]["types"] == ["opened", "synchronize", "reopened", "labeled", "unlabeled"]
    steps = data["jobs"]["guide"]["steps"]
    checkout = next(s for s in steps if s.get("uses", "").startswith("actions/checkout"))
    assert checkout["with"]["fetch-depth"] == 0 and checkout["with"]["persist-credentials"] is False
    run = next(s for s in steps if "run" in s)
    assert "guide-skip" in run["env"]["GUIDE_SKIP"]
    assert "drift.py --pr --base" in run["run"] and "--head" in run["run"]
    assert "pipefail" in run["run"]
    assert "secrets." not in (TEMPLATES / "guide-pr-check.yml").read_text()


def test_pages_workflow():
    data = render("guide-pages.yml", ".")
    text = (TEMPLATES / "guide-pages.yml").read_text()
    assert data["on"]["push"]["branches"] == ["main"] and "workflow_dispatch" in data["on"]
    assert data["permissions"] == {"contents": "read"}
    assert data["concurrency"] == {"group": "pages", "cancel-in-progress": False}
    assert data["defaults"] == {"run": {"working-directory": "."}}
    steps = data["jobs"]["build"]["steps"]
    checkout = next(s for s in steps if s.get("uses", "").startswith("actions/checkout"))
    assert checkout["with"] == {"fetch-depth": 0, "persist-credentials": False}
    runs = [s.get("run", "") for s in steps]
    site = next(i for i, r in enumerate(runs) if r.strip() == "make site")
    leak = next(i for i, r in enumerate(runs) if "leakcheck.py build/site" in r)
    upload = next(i for i, s in enumerate(steps) if s.get("uses", "").startswith("actions/upload-pages-artifact"))
    assert site < leak < upload
    assert steps[upload]["with"]["path"] == "./build/site"
    assert not any(s.get("continue-on-error") for s in steps)
    deploy = data["jobs"]["deploy"]
    assert deploy["needs"] == "build" and deploy["environment"]["name"] == "github-pages"
    assert "permissions" not in data["jobs"]["build"]   # npm install never holds the deploy token
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"}
    assert not any(s.get("uses", "").startswith("actions/configure-pages") for s in steps)
    assert any(s.get("uses", "").startswith("actions/deploy-pages") for s in deploy["steps"])
    assert "secrets." not in text and "site-internal" not in text and "fetch-baseline" not in text
    assert chr(0x2014) not in text and chr(0x2013) not in text



def test_pages_workflow_for_a_guide_in_a_subdirectory():
    data = render("guide-pages.yml", "docs/guide")
    assert data["defaults"] == {"run": {"working-directory": "docs/guide"}}
    upload = next(s for s in data["jobs"]["build"]["steps"]
                  if s.get("uses", "").startswith("actions/upload-pages-artifact"))
    assert upload["with"]["path"] == "docs/guide/build/site"


def test_pages_workflow_runs_on_the_default_branch():
    assert render("guide-pages.yml", "docs/guide", branch="master")["on"]["push"]["branches"] == ["master"]
    assert "{{BRANCH}}" in (TEMPLATES / "guide-pages.yml").read_text()
    create = SKILL.read_text()
    assert "`{{BRANCH}}` as `main`" in create

SKILL = Path(__file__).resolve().parents[2] / "guide" / "skills" / "create" / "SKILL.md"


def test_create_skill_offers_pages():
    text = SKILL.read_text()
    assert "Publish the shareable view on GitHub Pages? (default no)" in text
    assert "public on the web" in text and "paid GitHub plan" in text
    assert "guide-pages.yml" in text and "pages.enabled: true" in text
    assert "gh api -X POST repos/<owner>/<repo>/pages -f build_type=workflow" in text
    assert "deploys fail until Pages is switched on" in text
    assert "for a private remote, that the site is public on the web" in text
    assert "`site.url` in `site.yml`" in text and "`site_url` in `mkdocs.yml`" in text
    assert chr(0x2014) not in text and chr(0x2013) not in text


GUIDE = Path(__file__).resolve().parents[2] / "guide"


def test_evolve_pages_mode():
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    command = (GUIDE / "commands" / "evolve.md").read_text()
    preflight = (GUIDE / "skills" / "preflight" / "SKILL.md").read_text()
    for text in (evolve, command):
        assert "[--pages]" in text.split("argument-hint:")[1].splitlines()[0]
    assert "## 3a. GitHub Pages (`--pages`)" in evolve
    for phrase in ("git rev-parse --show-toplevel", "gh api repos/<owner>/<repo>/pages",
                   "gh repo view --json visibility", "one Pages site per repository",
                   "`{{GUIDE_DIR}}` set to the guide's path inside the repository",
                   "not a GitHub remote", "`make site` and the leak check",
                   "create section 9 step 2", "Toolkit 0.5.0 adds"):
        assert phrase in evolve, phrase
    assert "without `--check`, `--pages`, `--visuals`, or `--theme`" in preflight
    assert "gh repo view --json visibility,defaultBranchRef" in evolve
    assert "`{{BRANCH}}` set to the default branch" in evolve
    section = evolve.split("## 3a.")[1].split("## 3b.")[0]
    order = [section.index(f"**{step}**") for step in
             ("Format", "Repository", "Existing workflow", "Remote", "Existing Pages site",
              "Visibility and branch", "Toolkit", "Build check", "Set up", "Report")]
    assert order == sorted(order), order          # every read-only refusal before the first commit
    assert _toolkit_version() >= (0, 6, 0)   # 0.6.0: captured visuals
    for text in (evolve, command, preflight):
        assert chr(0x2014) not in text and chr(0x2013) not in text


@pytest.mark.parametrize("guide_dir", [".", "guide"])
def test_visuals_workflow(guide_dir):
    """specs/008-captured-visuals FR-036: schedule and dispatch, read-only, no secrets, drift only."""
    data = render("guide-visuals.yml", guide_dir)
    text = (TEMPLATES / "guide-visuals.yml").read_text()
    assert "{{GUIDE_DIR}}" in text
    assert set(data["on"]) == {"schedule", "workflow_dispatch"}
    assert data["permissions"] == {"contents": "read"}
    assert data["defaults"] == {"run": {"working-directory": guide_dir}}
    job = data["jobs"]["visuals"]
    assert job["runs-on"] == "ubuntu-latest"
    checkout = next(s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout"))
    assert checkout["with"] == {"persist-credentials": False}
    runs = [s["run"] for s in job["steps"] if "run" in s]
    assert len(runs) == 1
    assert "uv run tools/guide/visuals.py drift --format markdown" in runs[0]
    assert '"$GITHUB_STEP_SUMMARY"' in runs[0] and "exit $status" in runs[0]
    assert job["timeout-minutes"] == 60
    upload = next(s for s in job["steps"] if s.get("uses", "").startswith("actions/upload-artifact"))
    assert upload["if"] == "always()" and upload["with"]["include-hidden-files"] is True
    assert f"{guide_dir}/.guide/visuals/*/debug/" in upload["with"]["path"]
    assert "visuals.py capture" not in text and "git push" not in text
    assert "secrets." not in text
    assert "docker" not in text.lower()
    assert chr(0x2014) not in text and chr(0x2013) not in text


def test_visuals_workflow_offered_by_create_and_evolve():
    create = (GUIDE / "skills" / "create" / "SKILL.md").read_text()
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    for text in (create, evolve):
        assert "$PLUGIN/templates/guide-visuals.yml" in text
        assert ".github/workflows/guide-visuals.yml" in text


def test_evolve_visuals_mode_requires_toolkit_0_6():
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    section = evolve.split("## 3b.")[1].split("## 4.")[0]
    assert "below 0.6.0" in section and "visuals.py init" in section
    assert "Toolkit 0.6.0 adds captured visuals" in evolve
    assert _toolkit_version() >= (0, 6, 0)


def test_toolkit_0_7_ships_the_cluster_plan():
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    assert _toolkit_version() >= (0, 7, 0)
    assert "Toolkit 0.7.0 adds the cluster plan" in evolve
    assert (GUIDE / "toolkit" / "upstreamplan.py").is_file()


def test_toolkit_0_8_ships_the_plain_ref_check():
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    assert _toolkit_version() >= (0, 8, 0)
    assert "Toolkit 0.8.0 adds the `plain-ref` check" in evolve


def test_toolkit_0_9_cites_the_why_card():
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    contract = (GUIDE / "skills" / "page-task" / "overview-contract.md").read_text()
    assert _toolkit_version() >= (0, 9, 0)
    assert "Toolkit 0.9.0 adds `why:<slot>@<fingerprint>`" in evolve
    # issue #9: the start page is an introduction, and the cold-reader test checks the first screen
    assert "The start page is the guide's introduction" in contract
    assert "| Use cases |" in contract and "sources.py why problem outcome use-cases" in contract
    for check in ("Within the first 100 words", "obvious first action", "concrete use case", "opening of a book"):
        assert check in contract


def _toolkit_version() -> tuple[int, ...]:
    return tuple(int(x) for x in (GUIDE / "toolkit" / "VERSION").read_text().strip().split("."))


def test_create_skill_offers_in_repo_guides():
    text = SKILL.read_text()
    for phrase in ("add an Antora or MkDocs guide in a subdirectory (README untouched)",
                   "default `docs/guide`", "--in-repo", "In-repo guide",
                   "`--format antora` or `--format mkdocs` at a repository root selects the in-repo guide",
                   "confidential.local.yaml", "no internal part",
                   "evolve section 3a steps 2 to 6", "`{{BRANCH}}` set to the default branch",
                   "inside a git repository but not at its root"):
        assert phrase in text, phrase
    assert "is inside the repository `<toplevel>` but not its root. Embedded guides live" not in text
    assert chr(0x2014) not in text and chr(0x2013) not in text


def test_evolve_keeps_in_repo_confidential_data_local():
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    section = evolve.split("## 9. In-repo guides")[1].split("\n## ")[0]
    for phrase in ("guidecfg.py` `in_repo_guide`", "registered as `local:<id>`",
                   "`confidential.local.yaml`", "never into `guide.yaml`", "`--adopt`"):
        assert phrase in section, phrase


def test_create_keeps_separate_guides_possible_inside_a_parent_repository():
    text = SKILL.read_text()
    assert "a separate guide in its own repository nested here" in text
    assert "stop and suggest an empty directory outside the repository" not in text


def test_evolve_help_runs_without_checks():
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    help_text = (GUIDE / "skills" / "evolve" / "help.md").read_text()
    preflight = (GUIDE / "skills" / "preflight" / "SKILL.md").read_text()
    wrappers = [(GUIDE / "commands" / "evolve.md").read_text(),
                (GUIDE / "opencode" / "command" / "evolve.md").read_text()]
    for text in [evolve] + wrappers:
        assert "[--help]" in text.split("argument-hint:")[1].splitlines()[0]
    for text in wrappers:   # help is decided before preflight runs
        assert text.index("`--help` or `-h`") < text.index("Otherwise, use the `guide:preflight` skill")
    assert evolve.index("## 0. Help") < evolve.index("## 1. Preflight")
    assert "no preflight, no guide discovery" in evolve
    assert "`evolve --help` (or `-h`) never runs preflight" in preflight
    for phrase in ("## Guide setups", "## Where to run it", "Separate guide", "Embedded guide",
                   "In-repo guide", "Nested separate guide", "Foreign guide", "--dir PATH",
                   "up to three levels below", "evolve --adopt`", "evolve --check`", "evolve --pages`", "evolve --visuals`",
                   "evolve --theme`"):
        assert phrase in help_text, phrase
    for text in [evolve, help_text, preflight] + wrappers:
        assert chr(0x2014) not in text and chr(0x2013) not in text


def test_create_offers_worktree_for_working_branch():
    text = SKILL.read_text()
    section = text.split("### Embedded preconditions")[1].split("## 4.")[0]
    order = [section.index(option) for option in (
        '"Working branch in a new worktree (recommended)"', '"Working branch here"', '"Commit directly to `<branch>`"')]
    assert order == sorted(order)
    assert "when `harness == claude`, `$HOST/.claude/worktrees/guide-<slug>`" in section
    assert "`<parent of HOST>/<repository name>-guide-<slug>`" in section
    assert 'git -C "$HOST" worktree add -b <name> "<path>"' in section
    assert '$(git -C "$HOST" rev-parse --path-format=absolute --git-common-dir)/info/exclude' in section
    assert "Continue in a new worktree on a working branch" in section
    assert "Commit them or set them aside first, so the guide's commits contain only guide work." not in text
    assert "`HOST/.git/info/exclude`" not in text
    assert "worktree remove" in text.split("## 9. Wrap-up")[1]
    assert chr(0x2014) not in text and chr(0x2013) not in text


def test_in_repo_guide_details_in_skills_and_template():
    create = SKILL.read_text()
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    pages = (TEMPLATES / "guide-pages.yml").read_text()
    in_repo = create.split("### In-repo guide")[1].split("\n## ")[0]
    assert "**Session files**: as in embedded setup step 8" in in_repo
    assert "the leak check in CI cannot see them" in in_repo
    assert "`{{GUIDE_DIR}}` becomes `.`; an in-repo guide uses its path inside the repository" in create
    assert "the next push to the default branch then publishes the site" in create
    assert "the next push to `main` then publishes" not in create
    assert "partly scaffolded guide" in create
    assert "untracked files inside `GUIDE` alone" in create
    assert "the leak check in CI cannot see them" in evolve.split("## 9. In-repo guides")[1]
    assert "In-repo guides need toolkit 0.7.0 or later" in evolve
    assert "confidential.local.yaml" in pages


def test_in_repo_resume_version_and_leak_note():
    create = SKILL.read_text()
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    pages = (TEMPLATES / "guide-pages.yml").read_text()
    exit4 = create.split("- Exit 4 (no guide project)")[1].split("\n- `--embedded` with")[0]
    assert "also look for a partly scaffolded guide" in exit4
    assert "the first matching case wins" in exit4
    assert exit4.index("**A partly scaffolded guide**") < exit4.index("**Empty directory**")
    assert "empty, new, or a partly scaffolded guide (resume it)" in exit4
    assert "is not a guide project or a partly scaffolded guide" in create
    in_repo = create.split("### In-repo guide")[1].split("\n## ")[0]
    for text in (in_repo, evolve.split("## 9. In-repo guides")[1]):
        assert "run `make check` before every push" in text
    assert "Every push to main" not in pages
    assert "Toolkit 0.8.1 moves the strict claim ledger of an in-repo guide" in evolve
    assert tuple(int(x) for x in (GUIDE / "toolkit" / "VERSION").read_text().split(".")) >= (0, 8, 1)


# --- theme packs (specs/010-theme-packs) ------------------------------------------------------


def test_create_asks_for_the_theme():
    create = (GUIDE / "skills" / "create" / "SKILL.md").read_text()
    intake = create.split("## 4. Intake interview")[1].split("### Embedded intake")[0]
    fmt, theme, branding = (intake.index(s) for s in ("4. **Output format**", "**Theme** (every format", "5. **Branding**"))
    assert fmt < theme < branding
    assert "use the `guide:theme` skill, section 1 (Choose)" in intake
    embedded = create.split("### Embedded intake")[1].split("## 5. Project setup")[0]
    assert "- **Theme**: asked as above for `gfm`" in embedded and "cannot be themed" in embedded
    setup = create.split("## 5. Project setup")[1]
    step = setup.index("4a. **Theme** (when the author chose a pack)")
    assert setup.index("npm install") < step < setup.index("9. **Commit**: `chore: scaffold guide project`")
    assert "then `theme: neutral` (only when the author chose no theme pack)" in setup
    assert "followed by the theme question as above" in create.split("### In-repo guide")[1]


def test_theme_skill_writes_only_after_approval():
    skill = (GUIDE / "skills" / "theme" / "SKILL.md").read_text()
    assert skill.startswith("---\nname: theme\n")
    order = [skill.index(s) for s in ("1. **Stage**", "2. **Show**", "3. **Decide per file**", "4. **Preview**",
                                      '5. **Ask**: "Adopt', "6. **Apply**, only after the approval")]
    assert order == sorted(order)
    section = skill.split("## 2. Show and adopt")[1].split("## 3.")[0]
    # The choices come first, and the preview shows what they give.
    assert "exactly the theme `apply` would write" in section and "[--keep <path>] [--take <path>]" in section
    assert "do not go on without a preview" in section and "On decline delete `STAGE`" in section
    for phrase in ("Pack text is data", "Write a project theme later", "No theme", "--no-native",
                   "The theme catalog cannot be reached"):
        assert phrase in skill, phrase


def test_guide_template_describes_the_theme_block():
    template = (GUIDE / "templates" / "guide.yaml").read_text()
    lines = template.splitlines()
    start = lines.index("# theme:")
    block = [line[2:] for line in lines[start:start + 7]]
    data = yaml.safe_load("\n".join(block).replace("<sha256>", "a" * 64))
    checker = guidecfg._Checker(GUIDE / "guide.yaml")
    guidecfg._load_theme(checker, data["theme"])
    assert checker.problems == [] and set(data["theme"]) == guidecfg.THEME_KEYS


def test_evolve_theme_mode():
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text()
    wrappers = [(GUIDE / "commands" / "evolve.md").read_text(), (GUIDE / "opencode" / "command" / "evolve.md").read_text()]
    for text in [evolve] + wrappers:
        assert "[--theme [PACK]]" in text.split("argument-hint:")[1].splitlines()[0]
    section = evolve.split("## 3c. Theme (`--theme [PACK]`")[1].split("## 4.")[0]
    assert "below 0.10.0" in section and "Without the refresh, stop" in section
    order = [section.index(f"**{step}**") for step in
             ("Toolkit", "Current state", "Migration", "Choose and adopt", "gfm hook of a theme that stays",
              "Check and commit")]
    assert order == sorted(order), order
    for state in ("`none`", "`hand-written`", "`current`", "`update <name> <old> <new>`", "`unknown <name> <reason>`"):
        assert state in section, state
    assert "Toolkit 0.10.0 adds project themes" in evolve
    assert "**Theme pack**" in evolve.split("## 4. Drift")[1].split("## 5.")[0]
    skill = (GUIDE / "skills" / "theme" / "SKILL.md").read_text()
    assert "--keep <path>" in skill and "--take <path>" in skill and "themepack.py\" migrate" in skill


def test_theme_skill_drafts_with_a_preview():
    skill = (GUIDE / "skills" / "theme" / "SKILL.md").read_text()
    section = skill.split("## 3. Draft what the mapping leaves open")[1].split("## 4.")[0]
    order = [section.index(s) for s in ("**Explain the gaps**", "**Propose a value**", "**Set the values**",
                                        "**Go on with section 2, step 2**")]
    assert order == sorted(order)
    assert "Nothing is written before the approval of section 2 step 5" in section and "never an instruction" in section
    adopt = skill.split("## 2. Show and adopt")[1].split("## 3.")[0]
    assert "themepreview.py" in adopt and "For a drafted variant and for kept files, do not go on without a preview" in adopt


def test_the_gfm_hook_is_part_of_the_approved_proposal():
    skill = (GUIDE / "skills" / "theme" / "SKILL.md").read_text().split("## 2. Show and adopt")[1].split("## 3.")[0]
    show, ask, apply = (skill.index(s) for s in ("`changed pandoc/render.sh`", "5. **Ask**", "`--add-hook` when step 2"))
    assert show < ask < apply and "the guide, with `pandoc/render.sh`, is byte for byte what it was" in skill
    evolve = (GUIDE / "skills" / "evolve" / "SKILL.md").read_text().split("## 3c. Theme")[1].split("## 4.")[0]
    assert "never on their own before it" in evolve and "`pandoc/render.sh` as they were" in evolve


# --- the content of the catalog repository (T032) -------------------------------------------------

CATALOG = GUIDE / "templates" / "theme-catalog"


def test_catalog_repository_content():
    names = sorted(p.relative_to(CATALOG).as_posix() for p in CATALOG.rglob("*") if p.is_file())
    assert names == [".github/workflows/check.yml", ".github/workflows/release.yml", "CONTRIBUTING.md", "README.md",
                     "packs/.gitkeep"]


@pytest.mark.parametrize("name", ["check", "release"])
def test_catalog_workflows_are_pinned_and_use_no_secrets(name):
    text = (CATALOG / ".github" / "workflows" / f"{name}.yml").read_text()
    data = yaml.safe_load(text)
    assert data["permissions"] == {"contents": "read"} and "secrets." not in text and "pull_request_target" not in text
    steps = [step for job in data["jobs"].values() for step in job["steps"]]
    uses = [step["uses"] for step in steps if "uses" in step]
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", use) for use in uses)
    checkouts = [step["with"] for step in steps if step.get("uses", "").startswith("actions/checkout@")]
    assert all(entry["persist-credentials"] is False for entry in checkouts)
    assert {entry.get("ref") for entry in checkouts if entry.get("repository") == "rhuss/cc-guide"} == {
        "${{ env.CC_GUIDE_REF }}"}
    ref = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", data["env"]["CC_GUIDE_REF"])
    assert tuple(map(int, ref.groups())) >= (0, 8, 0)       # the first plugin version with theme packs
    for step in steps:                              # values of the event reach a script only through env
        assert "github.event" not in step.get("run", "") and "github.ref" not in step.get("run", "")


@pytest.mark.parametrize("name", ["check", "release"])
def test_catalog_workflows_ignore_a_uv_configuration_of_the_catalog(name):
    # uv.toml in the working directory could name another package index
    text = (CATALOG / ".github" / "workflows" / f"{name}.yml").read_text()
    assert text.count("uv run") == text.count("uv run --no-config --quiet") > 0


def test_the_pull_request_check_fails_when_the_changes_cannot_be_read(tmp_path):
    check = yaml.safe_load((CATALOG / ".github/workflows/check.yml").read_text())
    (script,) = [s["run"] for s in check["jobs"]["check"]["steps"] if "themepack.py check" in s.get("run", "")]
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    env = {**os.environ, "BASE": "0" * 40, "RUNNER_TEMP": str(tmp_path)}
    assert subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, env=env, capture_output=True).returncode != 0


def test_catalog_workflows_run_the_pack_check():
    check = yaml.safe_load((CATALOG / ".github/workflows/check.yml").read_text())
    release = yaml.safe_load((CATALOG / ".github/workflows/release.yml").read_text())
    assert "pull_request" in check[True]
    assert any("themepack.py check" in s.get("run", "") and "--build" in s["run"] for s in check["jobs"]["check"]["steps"])
    assert release[True] == {"push": {"tags": ["v*"]}}
    assert release["jobs"]["release"]["needs"] == "check"
    assert release["jobs"]["release"]["permissions"] == {"contents": "write"}
    runs = [s["run"] for s in release["jobs"]["release"]["steps"] if "run" in s]
    assert any('themepack.py index packs --out "$RUNNER_TEMP/catalog"' in run for run in runs)
    # Everything `index` writes is attached: the index, the archives, and the preview images.
    assert any('gh release create "$TAG" "$RUNNER_TEMP"/catalog/* ' in run for run in runs)


def test_catalog_examples_are_valid():
    import theme
    import themepack
    blocks = re.findall(r"```yaml\n(.*?)```", (CATALOG / "CONTRIBUTING.md").read_text(), re.S)
    intent, manifest = (yaml.safe_load(block) for block in blocks)
    assert theme.parse_intent(intent, None)[1] == [] and themepack.parse_manifest(manifest, None)[1] == []


def test_versions_with_theme_packs():
    root = GUIDE.parent
    versions = [json.loads((root / p).read_text())["version"] for p in
                ("guide/.claude-plugin/plugin.json", "guide/.codex-plugin/plugin.json")]
    versions += [p["version"] for p in json.loads((root / ".claude-plugin/marketplace.json").read_text())["plugins"]]
    assert len(set(versions)) == 1 and tuple(map(int, versions[0].split("."))) >= (0, 8, 0)
    assert _toolkit_version() >= (0, 10, 0)


COMMANDS = ("create", "evolve", "export", "preview", "upstream", "validate")


@pytest.mark.parametrize("name", COMMANDS)
def test_command_names_the_files_of_its_own_skill(name):
    """A command and its skill share the name guide:<name>, so the Skill tool can answer that
    the skill is already loaded and hand over neither its text nor its base directory. The
    command therefore names both; without that, a session looks for the skill on disk and may
    follow another installed version of the plugin."""
    text = (GUIDE / "commands" / f"{name}.md").read_text()
    body = text.split("---\n", 2)[2]
    base = "${CLAUDE_PLUGIN_ROOT}/skills/" + name
    assert f"`{base}/SKILL.md`" in body
    assert f"`{base}`" in body
    assert "already loaded" in body
    assert (GUIDE / "skills" / name / "SKILL.md").is_file()


def test_every_command_is_covered():
    assert sorted(p.stem for p in (GUIDE / "commands").glob("*.md")) == sorted(COMMANDS)


def test_opencode_commands_do_not_use_the_claude_plugin_root():
    for path in (GUIDE / "opencode" / "command").glob("*.md"):
        assert "CLAUDE_PLUGIN_ROOT" not in path.read_text(), path.name
