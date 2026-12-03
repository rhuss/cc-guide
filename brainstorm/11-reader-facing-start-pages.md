# Brainstorm: Reader-facing start pages

**Date:** 2026-12-02
**Status:** resolved (issue #9, toolkit 0.9.0)
**Issue:** filed from the Praxis Guide run; the inline citation leak is tracked separately in issue #10

## Problem Framing

A completed `/guide:create` run (Praxis Guide, 48 pages, standard rigor) produced a start page that passed every gate and both reviews, yet the author judged it "very weak. This is not the introduction for user guide."

The page opens with a third-person scope statement and version skew:

> The reader can run a standalone Praxis proxy, then the Praxis AI gateway on its own released artifact.
> The projects release on separate lines.
> The standalone Praxis 0.8.0 release embeds Praxis Policy Engine 0.6.0, while the Praxis AI 0.13.0 release embeds ... 0.7.0 ...

It never names a reader situation, never says who the guide is for until the last section, and offers no concrete first action before four screens of architecture and status. Every statement is accurate and sourced. The failure is orientation, not fact.

This is not one implementer's miss. The process asked for a scope statement, then checked that the scope was covered.

## What the start page is for

The start page is the first thing a reader reads. Its job is the job of a book introduction:

1. **Why Praxis.** Why does this product exist, what is it for, and why should this reader care? The answer is the reader's reason, not the guide's release mechanics. The page must answer "why this, and why now" before it answers "what are the parts".
2. **Use cases and examples.** Concrete situations make the why real: a client that must keep its provider API, a team that needs one place to hold provider keys, a policy that must see model calls, a deployment that spans clusters. Scenarios and short examples are appropriate here, more than on any other page. They are the proof that the why applies to the reader.
3. **An overview of the guide itself.** What the reader will be able to do after reading it, how the guide is organized, and which path fits them.
4. **Readability.** It is read once, linearly, by someone deciding whether to continue. It is not a dictionary entry or a scope statement. Sentences should pull the reader forward.

The current contract treats the start page as a structured answer to five questions. That produces a correct inventory. It does not produce an introduction. The missing requirement is editorial: the page must answer why, make the why concrete with use cases, and read like the opening of a book.

Readability is not a nicety here. A reader who bounces off the first screen never reaches the 48 verified pages. The investment in source verification is lost at the one page that decides whether the rest is read.

## Root Causes

### 1. The Why card's Problem slot describes the guide's verification problem

`specs/001-cc-guide-plugin` (and the Praxis run's `docs/guide/spec.md:10`) defines the Problem as release skew: a reader who follows one product's version gets a combination no release ships. That is a problem with the documentation, not with the reader's work.

The overview contract then makes the start page carry the card's Problem and Outcome (`guide/skills/preflight/../../page-task/overview-contract.md:35`). So the implementer opens with skew, because that is the approved Problem. A reader who wants one place to route model traffic, hold provider keys, and enforce policy learns nothing about that need.

The spec also states a Purpose and three Audience paragraphs (`docs/guide/spec.md:38-41`), but the start-page shape has no slot for them. They are never carried to the page.

### 2. The overview contract asks for the right order but defines Outcome as capability

`overview-contract.md:35` says "Outcome first: one short paragraph: what the reader gets and the problem it solves." The Praxis Outcome slot is a capability list: "The reader can run X, then Y, protect Z, and operate W." That passes the letter of the contract.

The cold-reader test (`overview-contract.md:44-54`) asks whether five questions are answerable. "Can run X" answers questions 1 and 2. Nothing asks whether the opening is addressed to the reader, names a concrete situation, or makes the reader want to continue. Both the page reviewer and the final reviewer marked the page compliant because the test's bar is answerability, not strength.

### 3. Source verification rewards neutral inventory over orientation

Every factual sentence needs a pinned source, and implementers are told not to add unsourced advice (`page-procedure.md` step 3). Benefit framing such as "clients keep their SDK" or "one place to enforce policy" is synthesis, not a quoted source fact. The safe output is product definitions and version facts.

The only prose gate checks AI patterns, not editorial strength (`prose:check`). Nothing in `page-review-guide.md` grades a welcome, a reader scenario, or a first action. The review loop optimizes for defensible facts, and an encyclopedic opening is the local optimum.

### 4. Personas arrive at the end

The start page's shape puts "Where to go next" last (`overview-contract.md:40`). That is where the only statement of the three reading paths lives (`index.adoc:91-93`). A reader cannot tell in the first screen whether the guide is for an application developer, a configurer, or an administrator, or which path to take.

### 5. No editorial owner

Page reviews are fact reviews with a contract checklist. The start page is the one page whose job is editorial. No step assigns a human-approved elevator paragraph, and no reviewer reads it as a reader rather than as a verifier.

### 6. The contract never says the start page is a book introduction

The contract fixes slots and order, not genre. It never says the page must explain why the product exists, what it is for, give examples, give an overview of the guide itself, or read well. A structured answer to five questions is not an introduction. The absence of a genre requirement is why a compliant page can still fail on the first read.

The word "why" in the contract means "why these parts fit together", not "why Praxis". The guide's own Purpose (`docs/guide/spec.md:38-41`) says it gives three personas one verified path, but that is about the guide. It never says what a reader does with Praxis or why that work is worth doing. Use case scenarios and examples have no home on the page at all.

## Evidence From the Run

- `docs/guide/spec.md:10`: Problem is version skew.
- `docs/guide/spec.md:16`: Outcome is a capability list in third person.
- `content/modules/ROOT/pages/index.adoc:32-38`: opening paragraph is the Outcome plus skew.
- `content/modules/ROOT/pages/index.adoc:91-93`: the three personas appear only at the end.
- Final review: all five cold-reader questions marked answered.

## Related Leak: File Citations in Reader-Facing Prose

The first published version of the rewritten introduction still rendered lines like:

> (`ai:README.md:9-13`, `ai:README.md:41-52`, `praxis-ai-core:docs/filters/http/security/policy.md:34`)

inside the prose. The 48-page guide does this on many pages, but on the introduction it reads as a defect. A reader opening the book sees repository paths and line numbers before the first paragraph ends.

Cause: `overview-contract.md:7` says "every factual sentence names its source", without saying where. Implementers put the citation inline because that is how the rest of the guide is written and how reviews spot-check a statement. The `// Sources:` block already carries the exact ranges, and `check.py` verifies that block. No checker requires the citation to be visible.

Proposed fix: say "every factual sentence is covered by an exact range in the page's `// Sources:` block" and reserve inline `file:line` citations for reference and troubleshooting pages where a reader benefits from them. The start page and other orientation pages keep the block and drop the parentheses. The Praxis intro now does that; `make check` still passes. The same cleanup was then applied to all 15 pages that carried visible citations, keeping every range in the source blocks (rhuss/praxis-guide commit `37c900f`).

## Workaround Applied to the Running Guide

The Praxis Guide was fixed in place while this brainstorm stays open. The new start page does four things that the plugin does not yet require:

1. Opens with a reader situation in second person: applications and providers disagreeing on protocol, scattered provider keys, policy that needs a sidecar.
2. States why the product exists and what it is for before any version or support talk.
3. Gives four concrete cases, each pairing a reader situation with the capability that answers it: protocol translation, credential injection, in-process policy, multi-cluster provider selection.
4. States the end state, moves the three persona paths before the product inventory, and closes with a first-run pointer.

The fix is at https://github.com/rhuss/praxis-guide/commit/c640a6f and the live page at https://ro14nd.de/praxis-guide/guide/index.html. It is a manual application of approaches A, B, E, and F below, not a plugin behavior.

## Approaches Considered

### A: Change the Why card's Problem slot to the reader's problem

Add a rule to the create intake and spec template: the Problem slot describes a situation the reader has today, not a defect in the documentation. Release skew moves to Status and limits or to a "how this guide stays accurate" note.

- Pros: fixes the input to every downstream page. The start page then has a real problem to open with.
- Cons: the author must supply the reader problem at the approval gate; sources may not state it. The contract already allows an open question when no source exists.

### B: Add a start-page opening rule and a stricter cold-reader test

Require the first paragraph to address "you", name a concrete situation, and state the payoff before any version, support status, or product inventory. Extend the cold-reader test with three checks: Is the reader named in the first 100 words? Is there a scenario rather than a capability list? Is there an obvious first action? Any failure is Important, even when the five questions are answerable.

- Pros: small contract edit; catches the failure in review.
- Cons: without A, the implementer still has no approved reader problem to write.

### C: Make the approved Why card citable orientation prose

Allow the opening paragraph to cite the approved spec card as `spec:why/problem` and `spec:why/outcome`, so orientation does not need per-sentence product citations. The implementer can then write persuasive prose without inventing facts.

- Pros: removes the source-verification incentive toward inventory.
- Cons: adds a new source class and a check that the page does not drift from the approved card; only useful if the card itself is reader-facing (A).

### D: Add an editorial gate for start and overview pages

After the fact review, a separate read asks: is the audience clear, is there a concrete scenario, is there a first action, would a reader continue? This gate can be a reviewer prompt or a controller checklist.

- Pros: catches what the fact review cannot.
- Cons: subjective; needs a rubric to avoid taste debates.

### E: Move the persona choice to the top

Put a short "Start here if you are..." block with the three persona links before the product inventory, and keep the detailed "Where to go next" at the end.

- Pros: immediate relevance; no new source claims.
- Cons: does not fix the weak opening by itself.

### F: Define the start page as a book introduction with a readability gate

State in the contract that the start page is the guide's introduction. It must explain why Praxis exists and what it is for, make that concrete with reader scenarios and examples, give an overview of the guide itself (what it covers, how it is organized, which path fits), and read as continuous prose. Add a review question: read the first screen aloud. Does it answer why Praxis and what for, show a use case, describe the guide, and make you want to continue? Any no is Important.

- Pros: names the genre the page is missing. Gives reviewers a concrete editorial standard without inventing facts.
- Cons: requires a reviewer with editorial judgment; the rule must avoid turning into a taste debate.

## Recommendation

Do A, B, E, and F together, with C as optional support.

1. The spec's Problem slot must describe the reader's situation. Skew moves to Status.
2. The start-page shape gains a required orientation paragraph and a "Start here if you are..." block near the top.
3. The cold-reader test gains the three checks, all Important on failure.
4. The contract states that the start page is the guide's introduction: it explains the why and gives an overview of the guide itself, in readable continuous prose.
5. If C is adopted, the approved card is the citation for that paragraph.

D can be added later as a review prompt once the rubric for the three checks is stable. F is the editorial counterpart to B: B checks that the ingredients are present, F checks that they read like an introduction.

## Decision

Implemented for issue #9 with approaches A, B, E, and F plus a narrow form of C (2026-12-03). The open questions below were settled with the author:

- **Reader problem:** from the integrating source when it states the reader's situation; otherwise the author writes it at the approval gate, marked `(author)` in the card.
- **Use cases:** a new card slot. Each use case pairs a reader situation (source or author) with a capability that a pinned source states; only the capability half needs a source range.
- **Sourcing (narrow C):** a new citation `why:<slot>@<fingerprint>` for the slots problem, outcome, and use-cases, allowed only on the start page and the section overview pages (rule `why-citation`), and only for the reader's situation and payoff. Product facts keep their own sources. The fingerprint makes `make check` warn when the card changes after a page cited it.
- **Scope:** the opening rule applies to the start page and the section overview pages; use cases, the "Start here" block, and the book-introduction genre apply to the start page.
- **Review:** the cold-reader test gains four first-screen checks; any no is Important, also on an accurate and complete page. Eval case `review-start-page-intro` covers it.

The inline citation leak stays with issue #10.

## Open Questions

- Should the reader problem come from the author at the approval gate, or from the integrating source when it states one?
- May a use case scenario be editorial synthesis, or must every scenario map to a documented example in a pinned source?
- Is a "Start here if you are..." block allowed to precede the Outcome paragraph, or does it belong inside it?
- Does the orientation paragraph count as a factual claim for the source block? If yes, what source class covers it?
- Should the same opening rule apply to persona section overviews, or only to the start page?
- How does the cold-reader test score a page that is accurate, complete, and still dull?
