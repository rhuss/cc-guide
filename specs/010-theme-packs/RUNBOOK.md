---
runbook_version: 1
feature: 010-theme-packs
status: drafted
mode: light
steps_total: 11
step_results: pending,pending,pending,pending,pending,pending,pending,pending,pending,pending,pending
drafted_at: f520616
drafted_fingerprint: b5c410f9d06f8a2e565c3978daaf7978d8debe399b31bb802ca6d1b5450236b3
tested_at:
tested_fingerprint:
updated: 2026-12-23
---

# Try it: Project themes and theme packs

<!-- runbook-status -->
> **Status:** drafted · 0 of 11 steps · Mode: light · Drafted at f520616 · 2026-12-23
<!-- /runbook-status -->

## What you're testing

A guide can have its own colors and fonts, written by hand or taken from a theme pack. You start with an Antora guide in the neutral Red Hat look, move it to a project theme, change a color, switch to a pack from a test catalog, and print it. Then you adopt a pack for a gfm guide whose color has to be drafted, and see a hostile pack refused. The last two steps are the real conversations of evolve and create, which no automated test covers.

Run every command from the root of the cc-guide checkout, on the branch `010-theme-packs` (or on `main` after the merge). All files go to `/tmp/theme-try`.

## Test environment

No background services. The steps need `uv`, Node 20, npm, pandoc, and Playwright Chromium, and network access for the first `npm install`.

## Steps

### Step 1 of 11: Create an Antora guide in the neutral look (US2)

**Why this step:** This is the starting point: a guide as cc-guide builds it today, without a project theme.

**Needs:** nothing. If `/tmp/theme-try` exists from an earlier try, remove it first.

**Run:**

```
bash tests/adapters/scaffold.sh antora /tmp/theme-try/guide && printf 'branding:\n  wordmark: Theme Try\n  theme: neutral\n  color: "#3e8635"\n  footer: none\n' >> /tmp/theme-try/guide/guide.yaml && git -C /tmp/theme-try/guide -c commit.gpgsign=false commit -qam "neutral look" && make -C /tmp/theme-try/guide site && open /tmp/theme-try/guide/build/site/index.html
```

**What you should see:** The build ends without an error and the browser shows the guide: a black header with the text "Theme Try", a red line under it, and green links.

**If you see something else:** A missing tool is named by the build; `make -C /tmp/theme-try/guide doctor` lists all of them.

**Result:**

### Step 2 of 11: Look at the migration before anything is written (US4)

**Why this step:** A guide with `branding.theme` and `branding.color` moves to a project theme with the same look, and you see the change first.

**Needs:** Step 1

**Run:**

```
uv run --quiet guide/toolkit/themepack.py migrate --root /tmp/theme-try/guide --out /tmp/theme-try/stage-migrate; uv run --quiet guide/toolkit/themepack.py diff --stage /tmp/theme-try/stage-migrate; git -C /tmp/theme-try/guide status --short
```

**What you should see:** The migration names the pack `neutral`. The diff lists the new files below `theme/` and the two lines that leave the `branding` block. `git status` prints nothing: the guide is unchanged.

**If you see something else:** Output of `git status` means that something was written before the approval, which is a defect.

**Result:**

### Step 3 of 11: Apply the migration and compare the look (US4, US2)

**Why this step:** The migrated guide must look the same as before.

**Needs:** Step 2

**Run:**

```
uv run --quiet guide/toolkit/themepack.py apply --stage /tmp/theme-try/stage-migrate && sed -n '/^branding:/,$p' /tmp/theme-try/guide/guide.yaml && make -C /tmp/theme-try/guide site && open /tmp/theme-try/guide/build/site/index.html
```

**What you should see:** The `branding` block keeps `wordmark` and `footer`, but `theme` and `color` are gone. A new `theme:` block names the pack `neutral` with checksums. The page looks like in step 1: black header, red line, green links.

**If you see something else:** A different look means that the migration lost a value; compare `theme/theme.yaml` with the old `branding` block.

**Result:**

### Step 4 of 11: Change a color by hand (US1)

**Why this step:** The project theme belongs to the author: one edit and one rebuild are enough.

**Needs:** Step 3

**Run:**

```
sed -i.bak 's/#3e8635/#7a2ea0/' /tmp/theme-try/guide/theme/theme.yaml && rm /tmp/theme-try/guide/theme/theme.yaml.bak && make -C /tmp/theme-try/guide site && open /tmp/theme-try/guide/build/site/index.html
```

**What you should see:** The links are purple instead of green. The header is unchanged.

**If you see something else:** Green links: reload the page without the browser cache.

**Result:**

### Step 5 of 11: Build a catalog and list its packs (US6, US3)

**Why this step:** This is what a pack author's catalog publishes and what create and evolve show.

**Needs:** nothing

**Run:**

```
uv run --quiet guide/toolkit/themepack.py index tests/fixtures/themes/packs --out /tmp/theme-try/catalog && ls /tmp/theme-try/catalog && CC_GUIDE_THEME_CATALOG=/tmp/theme-try/catalog uv run --quiet guide/toolkit/themepack.py list --format mkdocs
```

**What you should see:** An `index.json`, one zip per pack, and separate preview images. The list for MkDocs starts with the built-in packs `base` and `neutral`, then `mkdocs-only` and `both`, then the packs that do not name MkDocs: `antora-only` as mapped and `low-contrast` as drafted.

**If you see something else:** `catalog unreachable` means that the path of the catalog is wrong.

**Result:**

### Step 6 of 11: Switch to a pack that changes your edited file (US4)

**Why this step:** You edited `theme.yaml` in step 4. A switch must not overwrite it without your decision.

**Needs:** Steps 4 and 5

**Run:**

```
CC_GUIDE_THEME_CATALOG=/tmp/theme-try/catalog uv run --quiet guide/toolkit/themepack.py stage --root /tmp/theme-try/guide --pack antora-only --out /tmp/theme-try/stage-switch; uv run --quiet guide/toolkit/themepack.py apply --stage /tmp/theme-try/stage-switch; echo "exit $?"; uv run --quiet guide/toolkit/themepack.py apply --stage /tmp/theme-try/stage-switch --take theme.yaml && make -C /tmp/theme-try/guide site && open /tmp/theme-try/guide/build/site/index.html
```

**What you should see:** The first `apply` names `theme.yaml` as changed by you and ends with `exit 1`. The second one, with `--take theme.yaml`, succeeds. The page now has a deep green header, other fonts, and no red line.

**If you see something else:** `exit 0` after the first `apply` means that your edit was overwritten without a question, which is a defect.

**Result:**

### Step 7 of 11: Print the themed guide (US1)

**Why this step:** The PDF takes its look from the same theme.

**Needs:** Step 6

**Run:**

```
make -C /tmp/theme-try/guide pdf && open /tmp/theme-try/guide/dist/*.pdf
```

**What you should see:** The title page has a band in the pack's header color with "Theme Try" on it, and the text uses the pack's fonts. There is no red line under the band.

**If you see something else:** `theme output missing` means that the site was not built before the print.

**Result:**

### Step 8 of 11: Adopt a pack that needs a drafted color (US5)

**Why this step:** The pack `low-contrast` has a pale accent that is hard to read on a white page, so the script leaves it open instead of using it. Here you fill it in, as the model would propose it.

**Needs:** Step 5

**Run:**

```
bash tests/adapters/scaffold.sh gfm /tmp/theme-try/gfm && CC_GUIDE_THEME_CATALOG=/tmp/theme-try/catalog uv run --quiet guide/toolkit/themepack.py stage --root /tmp/theme-try/gfm --pack low-contrast --out /tmp/theme-try/stage-gfm; uv run --quiet guide/toolkit/themepack.py fill --stage /tmp/theme-try/stage-gfm accent=#8a3b12 && uv run --quiet guide/toolkit/themepreview.py --root /tmp/theme-try/gfm --stage /tmp/theme-try/stage-gfm --out /tmp/theme-try/preview && git -C /tmp/theme-try/gfm status --short && open /tmp/theme-try/preview/*.png
```

**What you should see:** `stage` reports the variant as drafted and names `accent` as open, with its contrast. Three images open: the start page, a content page, and the PDF title page, with brown links. `git status` prints nothing.

**If you see something else:** When the preview fails, it prints the last lines of the build.

**Result:**

### Step 9 of 11: See a hostile pack refused (US6)

**Why this step:** Packs come from other people, so a pack may hold data only.

**Needs:** nothing

**Run:**

```
mkdir -p /tmp/theme-try/hostile && cp -R tests/fixtures/themes/packs/antora-only /tmp/theme-try/hostile/ && echo 'alert(1)' > /tmp/theme-try/hostile/antora-only/variants/antora/helper.js && printf 'body { background: \\75rl(https://example.com/x.png) }\n' > /tmp/theme-try/hostile/antora-only/variants/antora/extra.css; uv run --quiet guide/toolkit/themepack.py check /tmp/theme-try/hostile/antora-only; echo "exit $?"
```

**What you should see:** One line names `helper.js` as a file type that is not allowed, another one names the reference to `https://example.com/x.png` in `extra.css`, although it is written with an escape. The check ends with `exit 1`.

**If you see something else:** `exit 0` means that the check let the pack through, which is a defect.

**Result:**

### Step 10 of 11: Switch the theme in a conversation with evolve (US4, US3)

**Why this step:** Nobody has run this conversation yet. It is the way authors will use themes.

**Needs:** Steps 5 and 6

**Do:**

1. Commit the guide's state: `git -C /tmp/theme-try/guide add -A && git -C /tmp/theme-try/guide commit -m "themed"`.
2. Start Claude Code in the guide with the plugin of this checkout. Run from the checkout root: `PLUGIN_DIR="$PWD/guide"; cd /tmp/theme-try/guide && CC_GUIDE_THEME_CATALOG=/tmp/theme-try/catalog claude --plugin-dir "$PLUGIN_DIR"`.
3. Type `/guide:evolve --theme`.
4. Pick the pack `both`, look at the change it shows, and decline it. In another terminal, check that `git -C /tmp/theme-try/guide status --short` prints nothing.
5. Run `/guide:evolve --theme` again and approve the pack this time.

**What you should see:** A list with the built-in packs first, the origin of the current theme, the files that would change, and one approval question. Declining changes nothing. After the approval, `make check` runs, the guide has the new look, and you are asked whether to commit.

**If you see something else:** `/guide:evolve` without `--theme` in its help means that another installed version of the plugin is used.

**Result:**

### Step 11 of 11: Choose a theme while creating a guide (US3)

**Why this step:** Most guides will get their theme here, and this conversation has not been run either.

**Needs:** Step 5

**Do:**

1. From the checkout root: `PLUGIN_DIR="$PWD/guide"; mkdir -p /tmp/theme-try/new && cd /tmp/theme-try/new && CC_GUIDE_THEME_CATALOG=/tmp/theme-try/catalog claude --plugin-dir "$PLUGIN_DIR"`.
2. Type `/guide:create --format mkdocs` and answer the first questions with anything short.
3. At the theme question, pick `mkdocs-only`.
4. Stop the run after the scaffold commit; the rest of create writes pages and takes long.

**What you should see:** The theme question comes after the format and lists the packs as in step 5, with the option to write a theme later. After the scaffold commit, `theme/theme.yaml` exists and `guide.yaml` names the pack `mkdocs-only` with its version.

**If you see something else:** No theme question at all means that another installed version of the plugin is used.

**Result:**

## Not covered here

- The central catalog and its workflows: the repository does not exist yet, so every step uses a local test catalog.
- A color proposed by the model for a drafted pack. To try it, pick `low-contrast` in a gfm guide in step 10 instead of `both`.
- Page-by-page proof that guides without a theme are unchanged. `tests/adapters/test_themes.sh` compares every byte, which no person can do by eye.

## Coverage

| Story | Steps |
|---|---|
| US1 own colors and fonts | 4, 7 |
| US2 existing guides do not change | 1 and 3 show the same look; the exact comparison is automated |
| US3 choose a pack at create | 5, 10, 11 |
| US4 switch the theme | 2, 3, 6, 10 |
| US5 drafted variant | 8, without the model's proposal |
| US6 publish a pack | 5, 9 |

## Results
