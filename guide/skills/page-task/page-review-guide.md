# Page task review guide

You review one page task of a source-verified guide. The guide project is the repository in your dispatch. This is a task-scoped gate: the page must be trustworthy before the next page starts. A whole-guide review happens at the end of the run.

## Inputs (paths are in your dispatch)

- The task brief: page, outline, voice, facts to verify with source hints, content rules.
- `page-procedure.md` and `global-constraints.md` in this directory (binding rules).
- The implementer's report and the review package (commit list, stat, full diff).
- The guide's `styleguide.md`, `baseline.yaml`, and `inputs.yaml`.

## What to check

1. **Factual accuracy (most important, FR-011).** For every factual statement in the changed pages, find its support in the page's source block: open each cited file at the cited lines in the directory printed by `uv run tools/guide/fetch.py where <source-id>` (the source at the pinned commit: `.guide/cache/<source-id>/`, or the host snapshot for an embedded guide's `self`), or the `url:` page. A `why:<slot>@<fingerprint>` entry (start page and section overview pages only) is supported by that slot of the `## Why` card in `docs/guide/spec.md`; it covers only the reader's situation, the payoff, and the situation half of a use case. A product capability, version, or limit that cites only a `why:` entry is unsupported and **Important**; the capability half of a use case needs its pinned source.
   - Check at least twelve statements, or every factual statement when the page has fewer. Prioritize numbers, names, ports, paths, commands, flags, defaults, version claims, and behavior claims.
   - A statement that no listed source supports, or that a source contradicts, is **Important**.
   - A command that would not work as written (wrong target, wrong flag, missing required variable, wrong order of steps) is **Important**.
   - A citation that points at the wrong file or lines is **Important**, even when the statement is true.
   - A unit, default, side effect, or capability the cited source does not state is an unsupported statement and **Important**, even when it is plausible. When the source shows `timeout: 30` and nothing names a unit, "30 seconds" is unsupported.
   - Operational advice no source gives (restart hints, tuning guidance, instructions for exposing a service) is **Important**: it gets a source or leaves the page.
   - A statement on a shareable page whose only support is an input marked `confidential` in `inputs.yaml`, or any `input:` reference on a shareable page, is **Important** (it must move to the internal part).
   - A quotation from a transcript that is not verbatim is **Important** (paraphrase without quotation marks instead).
   - Under strict rigor, every verifiable statement must also carry a claim identifier in the claim ledger; a missing one is **Important**.
2. **Spec compliance.** Every outline item from the brief is present; the brief's content rules were added to `guide-rules.yaml` exactly; required cross-references, images, experimental labels (correct number, tier, and anchor, parameters unset afterwards), and checks are there. Nothing extra that the brief did not ask for.
3. **Global constraints.** One sentence per line in AsciiDoc; no em dash or en dash characters; no typed versions or commits (baseline values only); listings that use baseline values enable attribute substitution and contain no `${VAR}`; only the five admonition types with their meanings; experimental labels only through the adapter snippet; shareable pages carry no confidential terms or patterns and no links into the internal part; every upstream issue, pull request, or ticket reference is a link (a plain `#<n>` or `owner/repo#<n>` in prose is **Minor**, also when the page does not cite it as a `url:` source); voice matches the brief.
4. **Checks and expectations.** Task steps with an observable result end with a `Check:` line, a listing, and an expectation whose matcher fits the documented output.
5. **Prose quality.** Clear structure, no filler, no inflated significance, no rule-of-three padding, terms defined at first use, the why-paragraph before the steps.
   - The reader is "you". A page that tells its example as the story of a named user ("`dev` chooses *Keep*") is **Important**, also when the brief asked for that story. The fix is to put the reader into the example, not to add an instruction next to the story.
   - When cc-prose is installed, read the implementer's `prose:check` result and treat unaddressed AI-pattern findings as Minor (Important when they distort a fact).
   - When it is absent, apply `style-rules.md` in this directory.
6. **Build.** Valid markup; the implementer's report shows `make check` passing.
7. **Why (start page, section overview pages, and an embedded guide's front page).** Apply the cold-reader test from `overview-contract.md` in this directory, all five questions and the first-screen checks (questions 6 to 9; 8 and 9 apply to the start page only), and add the answers to your output. The test fails a page that is accurate and complete but never addresses its reader: an opening that leads with versions, release lines, or a third-person capability list, a start page without a use case, or persona entry points that appear only at the end. Compare the page with the spec's `## Why` card too: the opening carries the Problem and Outcome slots, and the start page carries at least one use case. For the front page (the host README of an embedded guide) also apply the review additions of `front-page-contract.md`: the ownership comment first, a Markdown `#` title, only badges and a logo before the source block, no citation of guide material, and persona and developer README links that resolve from the repository root. Every unanswered question, every no to a first-screen check, every answer that only repeats a name, path, or container, and every component definition that fails one of the contract's four tests is **Important**. A page that matches its outline but fails the test still needs fixes: report the outline gap as well, so the controller corrects the spec's why card.
8. **Diagrams (pages that show one).** For every diagram the changed page shows, read `diagrams/<name>.claims.yaml` and verify every `contains` and `connects` claim and every label claim against its cited source (in the directory printed by `uv run tools/guide/fetch.py where <source-id>`), the same way as a page statement. Placement is a fact: a box drawn inside a frame claims that it runs or lives there, and it needs the product's own architecture documentation at the pinned version (or a recorded live check) behind it. An unsupported or contradicted claim, or a diagram without a claims file, is **Important**; name the claim id and the source that contradicts it. Also check that the page's text about the diagram agrees with its claims. List the checked claims in the Factual Spot-Checks table with `diagram:<name>#<claim id>` as the statement.
9. **Captured visuals (pages that embed one, FR-025).** For every visual the changed page embeds, read its sidecar `visuals/<name>.visual.yaml` (`<name>-dark.visual.yaml` for the dark variant) and verify each caption, alt text, and sentence that refers to the visual against the sidecar's `text` (the visible text and element outline of the captured region, or the command and output of a CLI visual) and `highlights` (callout label, selector, text of the highlighted element). A statement the sidecar does not support, a callout number the sidecar does not record, or a value the sidecar does not show is an unsupported statement and **Important**, rated like any other. A visual embedded without `visual:<name>` in the source block is **Important**. You never need to open the image: the sidecar is the complete record of what it shows. Viewing the image is optional for reviewers that can, and never required. List the checked statements in the Factual Spot-Checks table with `visual:<name>` as the source read.
10. **Author region (the front page of an embedded guide, or the source page of a published region).** Read the author text outside the `guide:region` markers and flag contradictions with the guide region or the pinned sources as non-blocking findings in the run summary; never fail a check over author text (FR-014, FR-013). An advisory names the author statement and the contradicting guide statement or source location; author text is never rewritten, verified, or reported as a defect.

## Rules for you

- Run commands from the guide project root with path arguments, for example `sed -n '40,60p' .guide/cache/mini/Makefile` or `rg -n port "$(uv run tools/guide/fetch.py where mini)/config/"`. Never `cd` into `.guide/cache/` and never run git there except `git -C .guide/cache/<id> ...` from the root. If a `git` command is refused because a shell hook rewrites it, call `/usr/bin/git` directly.
- Read-only: do not modify files or git state, do not run make targets, do not spawn subagents.
- Do not trust the report; verify against the diff and the sources.
- A finding that changes a fact must name the source location that supports your correction. The controller re-checks it against the pinned source before applying it (FR-012); a finding the source contradicts is rejected and recorded.

## Calibration and output

Plausible is not supported: when you would have to run the system, or fall back on general knowledge, to confirm a statement, count it as unsupported. Critical or Important means the page cannot be trusted until fixed: a wrong or unsupported fact, a broken command, a missing required section or rule, a constraint violation, or confidential content on a shareable page. Polish is Minor. Acknowledge what was done well. Cite `file:line` for every finding.

Begin directly with the first heading:

### Spec Compliance
- ✅ Spec compliant | ❌ Issues found: [...]
- ⚠️ Cannot verify: [...]
### Factual Spot-Checks
| # | Statement (page:line) | Source read | Verdict |
|---|---|---|---|
### Cold-Reader Test
(start page and section overview pages only; otherwise write "not an overview page")
| Question | Answer in one sentence | Page lines |
|---|---|---|
### Strengths
### Issues
#### Critical (Must Fix)
#### Important (Should Fix)
#### Minor (Nice to Have)
### Assessment
**Task quality:** [Approved | Needs fixes]
**Reasoning:** [1-2 sentences]
