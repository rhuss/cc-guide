---
description: "Build the guide and serve it locally with live reload (shareable or internal view)"
argument-hint: "[--internal] [--port N] [--dir PATH]"
---

The `guide:preview` skill is in `${CLAUDE_PLUGIN_ROOT}/skills/preview/SKILL.md`; its base directory is `${CLAUDE_PLUGIN_ROOT}/skills/preview`. This command has the same name, so the Skill tool may answer that the skill is already loaded: then read that file and follow it. Never look for the skill or its files anywhere else; another installed version of the plugin has other instructions.

Use the `guide:preflight` skill with the command `preview` and these arguments, and stop if it stops. Then use the `guide:preview` skill. Pass `$ARGUMENTS` as the skill arguments.
