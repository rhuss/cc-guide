---
description: "Create a source-verified, persona-split guide from source repositories, transcripts, and notes"
argument-hint: "[--dir PATH] [--format antora|mkdocs|gfm] [--rigor fast|standard|strict] [--source ID=REPO@REF]... [--input PATH]... [description]"
---

The `guide:create` skill is in `${CLAUDE_PLUGIN_ROOT}/skills/create/SKILL.md`; its base directory is `${CLAUDE_PLUGIN_ROOT}/skills/create`. This command has the same name, so the Skill tool may answer that the skill is already loaded: then read that file and follow it. Never look for the skill or its files anywhere else; another installed version of the plugin has other instructions.

Use the `guide:preflight` skill with the command `create` and these arguments, and stop if it stops. Then use the `guide:create` skill. Pass `$ARGUMENTS` as the skill arguments.
