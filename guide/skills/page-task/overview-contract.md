# Overview contract: the why

The start page and the overview pages answer why before how. A reader who knows none of the products must finish the start page able to say why the product exists, what it is for, what they get, what each named product is, and why the combination is worth running. This contract fixes the shape of that answer for the guide spec, the plan, the implementers, and the reviewers (FR-043, cc-guide issue #9).

**The start page is the guide's introduction.** It does what the introduction of a book does: it explains why the product exists and what it is for, makes that concrete with use cases, gives an overview of the guide itself (what the reader will be able to do, how the guide is organized, which path fits them), and reads as continuous prose. It is read once, linearly, by someone deciding whether to continue. It is not a scope statement and not a dictionary entry. A reader who bounces off the first screen never reaches the verified pages behind it.

## The why card

The guide spec has a `## Why` section with these seven slots, in this order. Write each slot as a bold label at the start of a line (`**Problem.**`) followed by its text, or as a table row whose first cell names the slot; both forms are read by `tools/guide/sources.py`. Every slot is one to three plain sentences (Use cases: one to four short items), and every factual sentence names its source. The author approves the card at the plan approval gate, before any page is written.

| Slot | Answers | Source |
|---|---|---|
| Problem | A situation the reader has today, in their words: what they cannot do, or what goes wrong in their work without this setup. Never a defect of the documentation or of the release process (release skew, version lines, missing docs); those belong in Status and limits. | The integrating source (the recipe, kit, or product docs that the guide covers) when it states the reader's situation; otherwise the author, at the approval gate, marked `(author)` |
| Outcome | What the reader has at the end and why it matters to them, as something they can see or use. Written to the reader ("you"), not as a list of capabilities ("the reader can run X, then Y"). | The integrating source, or the author as for Problem |
| Use cases | One to four concrete situations. Each pairs a reader situation (a client that must keep its provider API, a team that needs one place for provider keys) with the capability that answers it. | The situation: the integrating source, or the author. The capability: a pinned source, always |
| Components | For every product or project the start page names: one sentence on what it is and what it does for the reader | That product's own pinned source (its README or docs), never only the integrating source |
| Fit | How the components work together: who calls whom, who contains whom | Manifests, configuration, or architecture docs |
| Why this combination | The benefit of running them together on this platform, compared with the obvious alternative | The integrating source or the products' own docs |
| Status and limits | Support status, maturity, release lines and versions, and the one or two limits that change the decision | The integrating source |

When a slot has no source, the spec says so in that slot and lists it under open questions. The author decides at the approval gate whether the guide states it, drops it, or waits for a source. For Problem, Outcome, and the situations of Use cases, the author may also write the text: the reader's situation is something the author knows, and the approval makes it a decision of the guide. Such text is marked `(author)` in the card. A slot is never filled from the implementer's general knowledge.

## Citing the card: `why:` entries

The approved card is a source of its own, with one narrow use. On the start page and the section overview pages, a sentence that states the reader's situation, the payoff, or the situation half of a use case cites the card slot it carries: `why:problem`, `why:outcome`, or `why:use-cases`, each with the card's fingerprint (`why:problem@3f2a91c0`). Print the entries with `uv run tools/guide/sources.py why problem outcome use-cases` and add them to the page's source block next to the other entries.

- Only those three slots can be cited, and only on the start page and the section overview pages; `make check` rejects anything else (rule `why-citation`).
- Product facts never cite the card. What a product does, how the parts fit, versions, and limits keep citing the product's own pinned source, also when the card states the same fact. The capability half of a use case cites its pinned source.
- The fingerprint ties the page to the approved wording. When the author changes the card later, `make check` warns on every page that cites an older version of the slot; re-read the card, update the page, and cite the new entry.

## A definition that works

A component definition in the card and on the pages passes all four tests:

1. **Function.** It says what the thing does for the reader, not where it lives. "An open-source message relay that buffers events between services" passes. "The relay component of the kit" fails.
2. **No self-reference.** It does not explain a name with the same name or with the artifact that contains it. "Runs the relay in a relay sandbox" and "the kit ships a recipe for running the relay" explain nothing.
3. **Known words only.** Every term it uses is either common knowledge for the guide's audience or defined earlier on the same page. "Gateway", "sandbox", and "control plane" need their own definition the first time.
4. **Own source.** It cites the product's own pinned source. When the integrating source describes the product differently, the page follows the product's own description, states it plainly (no "the recipe describes it as"), and the implementer lists the pair under Upstream candidates.

Add the product's own repository or documentation URL as a pinned source when the intake did not include it. A product without its own source gets a definition from the integrating source plus an open question in the spec.

## Start page shape

The start page follows this order. Sections may merge, but the order holds.

1. **Opening.** The first paragraph addresses the reader as "you", names a concrete situation from the Problem slot, and states the payoff from the Outcome slot, before any version, release line, support status, or product inventory.
2. **Start here.** Within the first screen: one line per persona ("Start here if you are an administrator who installs ...", with the link to the persona's entry page) and one or two sentences on what the guide covers and how it is organized.
3. **Use cases.** At least one, each a reader situation paired with the capability that answers it (slot Use cases). Short examples belong here more than on any other page.
4. **What the parts are.** One definition per component (slot Components), each passing the four tests.
5. **How they fit and why together.** Slots Fit and Why this combination, with the guide's big-picture diagram when the spec plans one.
6. **Ways to run it.** One or two sentences per path with a link to the page that compares them. File layouts, manifest lists, image pins, replica counts, and directory names belong on the architecture, comparison, or reference pages, never on the start page.
7. **Status and limits.** Support status, release lines and versions, and the limits from the card.
8. **Where to go next.** One entry per persona with what that reader does first, then the baseline note.

Write the page as continuous prose that pulls the reader forward: short paragraphs, each leading into the next, not a run of definitions under headings.

The overview page of each persona section follows the opening rule too: its first paragraph addresses the reader of that section, names their situation, and states what they achieve in the section and why it matters to them, before any version, support status, or list of pages. It may cite `why:` entries for the reader's situation and payoff.

## The cold-reader test

Reviewers apply this test to the start page and to every section overview page. Read only that page, as a reader who has never heard of any named product, and write one sentence per question, citing the page lines that answer it:

1. What do I get when I follow this guide?
2. What problem does it solve for me?
3. What is each named product, in words I already know?
4. How do the parts work together?
5. Why would I choose this setup over the obvious alternative?

Then read the first screen (about the first 30 lines of the rendered page) as its intended reader and answer the first-screen checks with yes or no, citing the lines:

6. Within the first 100 words, does the page address me ("you") and name a situation I recognize, before any version, release line, support status, or product inventory?
7. Is there an obvious first action: the persona entry links on the start page, the first page to read on an overview page?
8. (Start page only.) Is there at least one concrete use case, a situation paired with the capability that answers it, rather than only a list of capabilities?
9. (Start page only.) Read as the opening of a book: does it say why the product exists and what it is for, does it describe the guide itself, and would I keep reading? For a no, quote the line where you would stop.

A question the page does not answer, an answer that only repeats a product name, a repository path, or a container (a recipe, a kit, a directory), or a no to any first-screen check is an **Important** finding, also when the page is accurate and complete. Name the question, quote the line that fails, and point to the card slot or source that would answer it.

## Common failures

| What the page says | Why it fails | What works |
|---|---|---|
| "The kit ships a recipe for running Relay on the platform." | Defines Relay by its container; the reader still does not know what Relay is | Relay's own one-sentence purpose, then what the kit adds |
| "The recipe describes Relay as a logging tool." | Hedged second-hand definition, possibly wrong | Relay's README states its purpose; cite it and state it plainly |
| "The third way runs Relay in a Corral sandbox." | Names a second product without defining it | One sentence on what Corral is and why a sandbox matters here |
| The second paragraph lists directories, replicas, and image digests | Implementation detail before the reader knows why to care | Move it to the architecture or reference page |
| The only reason given is a support warning | The reader learns the risk before the value | Value first, status and limits after |
| "Relay 2.1.0 embeds Store 0.6.0, while the sandbox image embeds Store 0.7.0." as the opening | Release mechanics before the reader knows why to care; a problem of the documentation, not of the reader | Open with the reader's situation and payoff; release lines go to Status and limits |
| "The reader can run Relay, then the sandbox, and operate both." | A third-person capability list: no situation, no reason to continue | "Your services fail together when one consumer restarts. With Relay ..." |
| The persona paths appear only under "Where to go next" at the end | The reader cannot tell on the first screen whether the guide is for them | A "Start here" line per persona near the top; the detailed entries stay at the end |
