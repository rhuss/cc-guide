---
description: "Re-verify problems found in the guide's sources, group them into a cluster plan (at most five issues per repository), and file only approved issues, or hand them to spec-kit as brainstorm documents when speckit-spex is available, or skip a repository for a later run"
argument-hint: "[--finding UF-N]... [--pr] [--dir PATH]"
---

The `guide:upstream` skill is in `${CLAUDE_PLUGIN_ROOT}/skills/upstream/SKILL.md`; its base directory is `${CLAUDE_PLUGIN_ROOT}/skills/upstream`. This command has the same name, so the Skill tool may answer that the skill is already loaded: then read that file and follow it. Never look for the skill or its files anywhere else; another installed version of the plugin has other instructions.

Use the `guide:preflight` skill with the command `upstream` and these arguments, and stop if it stops. Then use the `guide:upstream` skill. Pass `$ARGUMENTS` as the skill arguments.
