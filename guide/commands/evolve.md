---
description: "Evolve a guide after its sources changed: drift report, targeted page updates with reviews, new baseline"
argument-hint: "[--help] [--check] [--adopt] [--pages] [--visuals] [--theme [PACK]] [--to ID=REF]... [--input PATH]... [--rigor fast|standard|strict] [--dir PATH]"
---

The `guide:evolve` skill is in `${CLAUDE_PLUGIN_ROOT}/skills/evolve/SKILL.md`; its base directory is `${CLAUDE_PLUGIN_ROOT}/skills/evolve`. This command has the same name, so the Skill tool may answer that the skill is already loaded: then read that file and follow it. Never look for the skill or its files anywhere else; another installed version of the plugin has other instructions.

When the arguments contain `--help` or `-h`, do not run preflight and check nothing: use the `guide:evolve` skill with `--help` only, which prints its help and stops.

Otherwise, use the `guide:preflight` skill with the command `evolve` and these arguments (superpowers is not required with `--check`, `--pages`, `--visuals`, or `--theme`), and stop if it stops. Then use the `guide:evolve` skill. Pass `$ARGUMENTS` as the skill arguments.
