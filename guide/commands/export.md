---
description: "Export the whole guide as one PDF (shareable by default, --internal on explicit request)"
argument-hint: "[--internal] [--out PATH] [--dir PATH]"
---

The `guide:export` skill is in `${CLAUDE_PLUGIN_ROOT}/skills/export/SKILL.md`; its base directory is `${CLAUDE_PLUGIN_ROOT}/skills/export`. This command has the same name, so the Skill tool may answer that the skill is already loaded: then read that file and follow it. Never look for the skill or its files anywhere else; another installed version of the plugin has other instructions.

Use the `guide:preflight` skill with the command `export` and these arguments, and stop if it stops. Then use the `guide:export` skill. Pass `$ARGUMENTS` as the skill arguments.
