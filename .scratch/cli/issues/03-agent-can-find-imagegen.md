# 03: Agent can find and call imagegen via skill

**What to build:** An Agent can discover imagegen from a thin skill and from GameRepo's agent instructions, then call the CLI with the documented contract, including Model and output format choices. Forge remains the game-asset pipeline.

**Blocked by:** 01 Agent can Generate with imagegen, 02 Agent can Edit with Reference images

**Status:** ready-for-agent

- [x] The imagegen skill says when to use the CLI and documents the call contract
- [x] The skill lists the allowed Models, the allowed formats, and the defaults
- [x] The skill explains how to read the success JSON, including model and format, and how to detect failure
- [x] The skill says the API key comes only from the environment
- [x] The skill contains no prompt-writing guide and does not add MCP
- [x] GameRepo agent instructions point to the imagegen skill and the CLI
- [x] GameRepo agent instructions still name Forge as the game-asset pipeline
- [x] The skill is not installed as a global skill

## Comments

- 2026-12-17: Skill contract now includes selectable Model and output format.
- 2026-12-17: Skill is at `/Users/carl/Dev/Carl/imagegen/.agents/skills/imagegen/SKILL.md`. GameRepo `AGENTS.md` points to that skill and the CLI, and still names Forge `generate2dmedia`. No `imagegen` skill in `~/.agents/skills` or `~/.claude/skills`.
