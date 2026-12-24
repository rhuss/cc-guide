---
description: "Validate the guide's commands against a live cluster (read-only by default; full tier only on disposable clusters)"
argument-hint: "--cluster NAME [--tier read-only|full] [--page PATH]... [--dir PATH]"
---

The `guide:validate` skill is in `${CLAUDE_PLUGIN_ROOT}/skills/validate/SKILL.md`; its base directory is `${CLAUDE_PLUGIN_ROOT}/skills/validate`. This command has the same name, so the Skill tool may answer that the skill is already loaded: then read that file and follow it. Never look for the skill or its files anywhere else; another installed version of the plugin has other instructions.

Use the `guide:preflight` skill with the command `validate` and these arguments, and stop if it stops. Then use the `guide:validate` skill. Pass `$ARGUMENTS` as the skill arguments.
