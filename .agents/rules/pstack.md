---
trigger: always_on
description: Local pstack plugin discovery and Antigravity/T3 Code harness mapping.
---

# pstack Plugin (Local Workspace Install)

`pstack` is installed as a local Antigravity workspace plugin at `.agents/plugins/pstack/` (gitignored; update with `git -C .agents/plugins/pstack pull --ff-only` or re-clone from `https://github.com/backnotprop/pstack`).

## How to use pstack skills in this workspace

- Upstream keeps `disable-model-invocation: true` on 59 of 60 skills to avoid bloating every turn's prompt catalog.
- When the user invokes `/pstack:<name>` or asks for a pstack skill by name (for example: `poteto-mode`, `architect`, `arena`, `interrogate`, `tdd`, `unslop`, `why`, `how`, `blast-radius`, `swarm`, `statechart`, `reflect`, `sharpen`, `reframe`, `benchmark-checklist`, `technical-writing`, `no-comments`, `recall`, `setup-pstack`, or any `principle-*`), read `.agents/plugins/pstack/skills/<name>/SKILL.md` directly and follow it.
- Before running any pstack skill in a session, read `.agents/plugins/pstack/docs/harness/antigravity.md` once to map Cursor tool names, subagent fields, model tiers, and paths to Antigravity.
- **T3 Code cross-vendor note:** When running inside T3 Code and a pstack workflow calls for distinct model vendors (such as `arena` or `interrogate` panels) or a user-requested external model, use T3 Code's `delegate_task` (after `orchestrator_capabilities`) rather than Antigravity's tier-only `invoke_subagent`.
- **Repository hygiene:** Never write absolute home paths, credentials, opponent nicknames, or raw replay logs into tracked files; keep all commits clean under `python3 -m factory.publish hygiene --staged`.
