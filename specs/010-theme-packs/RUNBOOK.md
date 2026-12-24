---
runbook_version: 1
feature: 010-theme-packs
status: passed
mode: light
steps_total: 11
step_results: passed,passed,passed,passed,passed,passed,passed,passed,passed,passed,passed
drafted_at: f520616
drafted_fingerprint: b5c410f9d06f8a2e565c3978daaf7978d8debe399b31bb802ca6d1b5450236b3
tested_at: 21a7c72
tested_fingerprint: 57a2d50daa924fbff90d600682e9d88847e8a9534358e24c224a4fdbc0510d25
updated: 2026-12-24
---

# Try it: Project themes and theme packs

<!-- runbook-status -->
> **Status:** passed · 11 of 11 steps (11 passed) · Mode: light · Tested at 21a7c72 · 2026-12-24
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
bash tests/adapters/scaffold.sh antora /tmp/theme-try/guide && printf 'branding:\n  wordmark: Theme Try\n  theme: neutral\n  color: "#3e8635"\n  footer: none\n' >> /tmp/theme-try/guide/guide.yaml && git -C /tmp/theme-try/guide add -A && git -C /tmp/theme-try/guide -c commit.gpgsign=false commit -qm "neutral look" && make -C /tmp/theme-try/guide site && open /tmp/theme-try/guide/build/site/index.html
```

**What you should see:** The build ends without an error and the browser shows the guide: a black header with the text "Theme Try", a red line under it, and green links.

**If you see something else:** A missing tool is named by the build; `make -C /tmp/theme-try/guide doctor` lists all of them.

**Result:** passed (run by the agent, 2026-12-24)

- Build ends without an error: exit 0, `scaffolded antora guide in /tmp/theme-try/guide`
- Black header with "Theme Try", a red line under it, green links: seen in the screenshot `.walkthrough/step-1.png`

### Step 2 of 11: Look at the migration before anything is written (US4)

**Why this step:** A guide with `branding.theme` and `branding.color` moves to a project theme with the same look, and you see the change first.

**Needs:** Step 1

**Run:**

```
uv run --quiet guide/toolkit/themepack.py migrate --root /tmp/theme-try/guide --out /tmp/theme-try/stage-migrate; uv run --quiet guide/toolkit/themepack.py diff --stage /tmp/theme-try/stage-migrate; git -C /tmp/theme-try/guide status --short
```

**What you should see:** The migration names the pack `neutral`. The diff lists the new files below `theme/` and the two lines that leave the `branding` block. `git status` prints nothing: the guide is unchanged.

**If you see something else:** Output of `git status` means that something was written before the approval, which is a defect.

**Result:** passed on retry (run by the agent, 2026-12-24)

- The migration names the pack: `staged neutral 1.0.0 (builtin, native)`
- The diff lists the new files and the two lines that leave the block: `removes from guide.yaml: branding.theme, branding.color`
- `git status` prints nothing: empty on the retry (`.walkthrough/step-2-retry.log`)

Runbook corrected: the first run showed `?? package-lock.json`, left by `npm install` in step 1 and not by the migration. Steps 1 and 8 now commit that file.

### Step 3 of 11: Apply the migration and compare the look (US4, US2)

**Why this step:** The migrated guide must look the same as before.

**Needs:** Step 2

**Run:**

```
uv run --quiet guide/toolkit/themepack.py apply --stage /tmp/theme-try/stage-migrate && sed -n '/^branding:/,$p' /tmp/theme-try/guide/guide.yaml && make -C /tmp/theme-try/guide site && open /tmp/theme-try/guide/build/site/index.html
```

**What you should see:** The `branding` block keeps `wordmark` and `footer`, but `theme` and `color` are gone. A new `theme:` block names the pack `neutral` with checksums. The page looks like in step 1: black header, red line, green links.

**If you see something else:** A different look means that the migration lost a value; compare `theme/theme.yaml` with the old `branding` block.

**Result:** passed (run by the agent, 2026-12-24)

- The `branding` block keeps `wordmark` and `footer`; `theme` and `color` are gone: seen in the output
- A new `theme:` block names the pack: `pack: neutral`, `version: 1.0.0`, with one checksum per file
- The page looks like in step 1: the screenshots `.walkthrough/step-1.png` and `.walkthrough/step-3.png` have no differing pixel

### Step 4 of 11: Change a color by hand (US1)

**Why this step:** The project theme belongs to the author: one edit and one rebuild are enough.

**Needs:** Step 3

**Run:**

```
sed -i.bak 's/#3e8635/#7a2ea0/' /tmp/theme-try/guide/theme/theme.yaml && rm /tmp/theme-try/guide/theme/theme.yaml.bak && make -C /tmp/theme-try/guide site && open /tmp/theme-try/guide/build/site/index.html
```

**What you should see:** The links are purple instead of green. The header is unchanged.

**If you see something else:** Green links: reload the page without the browser cache.

**Result:** passed (run by the agent, 2026-12-24)

- Purple links instead of green: computed link color `rgb(122, 46, 160)`, screenshot `.walkthrough/step-4.png`
- Header unchanged: `rgb(21, 21, 21)` with the red line

### Step 5 of 11: Build a catalog and list its packs (US6, US3)

**Why this step:** This is what a pack author's catalog publishes and what create and evolve show.

**Needs:** nothing

**Run:**

```
uv run --quiet guide/toolkit/themepack.py index tests/fixtures/themes/packs --out /tmp/theme-try/catalog && ls /tmp/theme-try/catalog && CC_GUIDE_THEME_CATALOG=/tmp/theme-try/catalog uv run --quiet guide/toolkit/themepack.py list --format mkdocs
```

**What you should see:** An `index.json`, one zip per pack, and separate preview images. The list for MkDocs starts with the built-in packs `base` and `neutral`, then `mkdocs-only` and `both`, then the packs that do not name MkDocs: `antora-only` as mapped and `low-contrast` as drafted.

**If you see something else:** `catalog unreachable` means that the path of the catalog is wrong.

**Result:** passed (run by the agent, 2026-12-24)

- `index.json`, one zip per pack, separate preview images: listed in `.walkthrough/step-5.log`
- Built-in packs first: `base` [native], `neutral` [mapped]
- Then `mkdocs-only` [native] and `both` [mapped]
- Then the packs that do not name MkDocs: `antora-only` [mapped], `low-contrast` [drafted]

### Step 6 of 11: Switch to a pack that changes your edited file (US4)

**Why this step:** You edited `theme.yaml` in step 4. A switch must not overwrite it without your decision.

**Needs:** Steps 4 and 5

**Run:**

```
CC_GUIDE_THEME_CATALOG=/tmp/theme-try/catalog uv run --quiet guide/toolkit/themepack.py stage --root /tmp/theme-try/guide --pack antora-only --out /tmp/theme-try/stage-switch; uv run --quiet guide/toolkit/themepack.py apply --stage /tmp/theme-try/stage-switch; echo "exit $?"; uv run --quiet guide/toolkit/themepack.py apply --stage /tmp/theme-try/stage-switch --take theme.yaml && make -C /tmp/theme-try/guide site && open /tmp/theme-try/guide/build/site/index.html
```

**What you should see:** The first `apply` names `theme.yaml` as changed by you and ends with `exit 1`. The second one, with `--take theme.yaml`, succeeds. The page now has a deep green header, other fonts, and no red line.

**If you see something else:** `exit 0` after the first `apply` means that your edit was overwritten without a question, which is a defect.

**Result:** passed (run by the agent, 2026-12-24)

- The first `apply` names the edited file and ends with exit 1: `theme.yaml: changed since it was adopted; choose --keep theme.yaml or --take theme.yaml`
- The second one succeeds: `applied to /private/tmp/theme-try/guide`
- Deep green header, other fonts, no red line: header `rgb(18, 55, 42)`, font Karla, no header shadow, screenshot `.walkthrough/step-6.png`

The code block is not monospaced, because this test pack names Karla as its code font.

### Step 7 of 11: Print the themed guide (US1)

**Why this step:** The PDF takes its look from the same theme.

**Needs:** Step 6

**Run:**

```
make -C /tmp/theme-try/guide pdf && open /tmp/theme-try/guide/dist/*.pdf
```

**What you should see:** The title page has a band in the pack's header color with "Theme Try" on it, and the text uses the pack's fonts. There is no red line under the band.

**If you see something else:** `theme output missing` means that the site was not built before the print.

**Result:** passed (run by the agent, 2026-12-24)

- Band in the header color with "Theme Try": band `#12372a`, PDF page image `.walkthrough/step-7.png`
- Text in the pack's fonts: Karla on the title page and in the body
- No red line under the band: seen in the image

Links in the PDF are black, not green: the pack sets no `pdf.accent`, so today's PDF link color stays, as `guide/docs/themes.md` says.

### Step 8 of 11: Adopt a pack that needs a drafted color (US5)

**Why this step:** The pack `low-contrast` has a pale accent that is hard to read on a white page, so the script leaves it open instead of using it. Here you fill it in, as the model would propose it.

**Needs:** Step 5

**Run:**

```
bash tests/adapters/scaffold.sh gfm /tmp/theme-try/gfm && git -C /tmp/theme-try/gfm add -A && git -C /tmp/theme-try/gfm -c commit.gpgsign=false commit -qm "npm lock file" && CC_GUIDE_THEME_CATALOG=/tmp/theme-try/catalog uv run --quiet guide/toolkit/themepack.py stage --root /tmp/theme-try/gfm --pack low-contrast --out /tmp/theme-try/stage-gfm; uv run --quiet guide/toolkit/themepack.py fill --stage /tmp/theme-try/stage-gfm accent=#8a3b12 && uv run --quiet guide/toolkit/themepreview.py --root /tmp/theme-try/gfm --stage /tmp/theme-try/stage-gfm --out /tmp/theme-try/preview && git -C /tmp/theme-try/gfm status --short && open /tmp/theme-try/preview/*.png
```

**What you should see:** `stage` reports the variant as drafted and names `accent` as open, with its contrast. Three images open: the start page, a content page, and the PDF title page, with brown links. `git status` prints nothing.

**If you see something else:** When the preview fails, it prints the last lines of the build.

**Result:** passed (run by the agent, 2026-12-24)

- `stage` reports the variant as drafted and names the open color: `gap accent: contrast 2.2:1 on page_background (the pack has #7fb2d9)`
- Three images: start page, content page, PDF title page, with brown links (`.walkthrough/step-8.png`)
- `git status` prints nothing, and the guide has no `theme/` directory

### Step 9 of 11: See a hostile pack refused (US6)

**Why this step:** Packs come from other people, so a pack may hold data only.

**Needs:** nothing

**Run:**

```
mkdir -p /tmp/theme-try/hostile && cp -R tests/fixtures/themes/packs/antora-only /tmp/theme-try/hostile/ && echo 'alert(1)' > /tmp/theme-try/hostile/antora-only/variants/antora/helper.js && printf 'body { background: \\75rl(https://example.com/x.png) }\n' > /tmp/theme-try/hostile/antora-only/variants/antora/extra.css; uv run --quiet guide/toolkit/themepack.py check /tmp/theme-try/hostile/antora-only; echo "exit $?"
```

**What you should see:** One line names `helper.js` as a file type that is not allowed, another one names the reference to `https://example.com/x.png` in `extra.css`, although it is written with an escape. The check ends with `exit 1`.

**If you see something else:** `exit 0` means that the check let the pack through, which is a defect.

**Result:** passed (run by the agent, 2026-12-24)

- `variants/antora/helper.js: file type not allowed in a theme`
- `variants/antora/extra.css: reference to https://example.com/x.png; only files inside theme/ are allowed`, although the file spells it `\75rl(`
- `exit 1`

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

**Result:** passed on retry (run by the author, 2026-12-24)

- Built-in packs first, and the current theme named: `The guide currently uses Antora Only 1.0.0`, then `base`, `neutral`, and the catalog packs
- The files that would change, with old and new values, three preview images, and one approval question
- Declined: `no changes in git and nothing to commit`, as the session reported
- Approved: `applied to /private/tmp/theme-try/guide`, `make check` passes, and the session asks whether to commit
- Warm dark header and coral links: header `rgb(43, 29, 26)`, links `rgb(168, 58, 38)`, measured by the agent in the built page

The first try failed: `/guide:evolve --help` had no `--theme`, because a command and its skill share a name and the session followed the installed 0.7.0. Fixed in `563aced` for all six commands.

Two things to improve: the preview image of the PDF title page is cut without the page margins, so its text looks flush left (the real PDF of step 7 has margins); and the session said that `make check` does not rebuild the site, although it does.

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

**Result:** passed (run by the user, 2026-12-24, checked by the agent in the created guide)

- The theme question comes right after the format: `base` and `neutral` first, then `mkdocs-only` and `both`, then `antora-only` and `low-contrast`, and the choices to write a theme later or to use none
- Before the approval there is no `theme/` directory; the colors, the added files, and three preview images are shown first
- After the scaffold commit (`72cb7e3`): `theme/theme.yaml` and the Karla font with its license are committed, and `guide.yaml` names `pack: mkdocs-only`, `version: 1.0.0`
- `theme.py validate` says `theme: OK`, and the built site has the header `#4a1942` and links `#7a2a6d`

Seen on the way, not a theme problem: the first three intake questions came as one text, although the create skill asks for the selection dialog. The session also said that the pack's code font is not monospaced.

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

All 11 steps passed: 9 run by the agent, 2 conversations run by the user. Steps 2 and 10 needed a second run. Step 2 only had a wrong expectation in this runbook. Before the second run of step 10, the command files were changed to name the skill files of their own plugin (`563aced`).

What a reader now knows:

- An Antora guide moves from `branding.theme` to a project theme without a visible change, and one edited color shows up on the site.
- Switching packs asks about a file the author changed, and writes nothing after a "no".
- The site and the PDF follow the theme, in Antora, MkDocs, and gfm.
- A color that is hard to read is left open instead of used, and a pack with a script or a remote reference is refused.
- Evolve and create show the packs and a preview, and ask once before they write.
