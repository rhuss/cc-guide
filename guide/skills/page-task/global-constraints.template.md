## Global Constraints

<!-- Rendered by the create and evolve skills into the guide plan (docs/guide/plan.md)
     and into the plan workspace as global-constraints.md. Fill every {{...}} from
     guide.yaml, baseline.yaml, inputs.yaml, and the preflight result. {{EMBEDDED_RULES}}
     is empty for a guide in its own repository; for an embedded guide it is:
     - Embedded guide: the front page is the host README (`../README.md` from the guide
       root) and follows `front-page-contract.md`; `docs/README.md` stays a one-line
       pointer to it. Links into the guide from the front page use host-relative paths
       (`<guide dir>/docs/...`), or absolute `<web>/blob/<ref>/...` URLs when the move plan
       set `absolute_links`. `self:` citations never name files inside `<guide dir>/`, the
       front page, the developer README, or a stub. There is no internal part.
       Confidential inputs are named only by their `local:<id>`. -->

- Guide: "{{TITLE}}", format `{{FORMAT}}`, rigor `{{RIGOR}}`, cc-prose {{PROSE}} (present: write with the section voice profiles and run the prose check; absent: follow `style-rules.md`).
- Baseline (captured {{CAPTURED}}); every statement is verified at these commits, never at a branch head:
{{BASELINE_TABLE}}
- Baseline values available to pages (never type versions or commits): {{ATTRIBUTES}}.
- Change requests documented as experimental (label only through the adapter snippet):
{{CHANGE_REQUESTS}}
- Personas and their entry pages: {{PERSONAS}}.
- Sections and voices: {{SECTIONS}}.
- Every page starts with a source block after the title; entries are `<source-id>:<path>[:<lines>]`, `url:<url>`, (internal pages only) `input:<input-id>`, or (start page and section overview pages only) `why:<slot>@<fingerprint>` for the reader's situation, payoff, and use-case situations from the approved Why card (`uv run tools/guide/sources.py why problem outcome use-cases` prints them; product facts never cite the card). Facts without a pinned source stay out of the page.
- Inputs are hints, never proof. Registered inputs: {{INPUTS}}. Content derived from a confidential input ({{CONFIDENTIAL_INPUTS}}) appears only on internal pages.
- Shareable pages never contain: {{CONFIDENTIAL_TERMS}}, text matching {{CONFIDENTIAL_PATTERNS}}, or links into the internal part ({{INTERNAL_ROOT}}).
- No em dash or en dash characters in any file.
- The reader is always "you", never a named character. Names of example users appear only in paths, commands, and output (`/home/dev`), not in a story that the page tells about them ("`dev` runs the installer"). A brief that asks for one connected example gets it with the reader in it: "Suppose that you work on three projects".
- References to upstream issues, pull requests, and tickets are always links (`style-rules.md` has the forms), never plain `#<n>` or `owner/repo#<n>`. Which sources a page may cite (`url:` entries) and how it writes a reference are separate questions: a rule about sourcing never turns a link into plain text.
{{FORMAT_RULES}}
- Admonitions: only NOTE, TIP, IMPORTANT, WARNING, CAUTION, with their fixed meanings (see `page-procedure.md`).
- Task pages: a why-paragraph, numbered steps with copy-paste commands, `Check:` lines with expectations.
- The start page and the section overview pages follow `overview-contract.md`: why before how, the spec's `## Why` card as their content, every product defined from its own pinned source, and the cold-reader test with its first-screen checks as their review gate. The start page is the guide's introduction: it opens by addressing the reader and their situation, puts the persona entry points on the first screen, gives at least one use case, and keeps versions, release lines, and support status for Status and limits.
- Read every pinned source in the directory printed by `uv run tools/guide/fetch.py where <source-id>`, never in the working tree of a repository.
{{EMBEDDED_RULES}}
- Diagrams follow the diagrams skill. Every label, arrow, and frame is a claim with a source in the diagram's claims file (`diagrams/<name>.claims.yaml`); where a product runs its parts comes from its own architecture documentation at the pinned version. Palette: platform gray (`#e9ecef`/`#495057`), governance orange (`#ffe8cc`/`#e8590c`), admin red (`#ffe3e3`/`#c92a2a`), user blue (`#d0ebff`/`#1971c2`); text and legends `#495057`.
- Run every command from the guide project root with path arguments; never `cd` into `.guide/cache/`.
- Containers: `podman`, never `docker`. Python packages: `uv`, never pip.
- Commit messages end with the trailer `Assisted-By: 🤖 Claude Code`. Only the controller pushes, and only when the author opted in ({{PUSH}}).
{{EXTRA_RULES}}
