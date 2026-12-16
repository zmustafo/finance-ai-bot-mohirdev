# GEMINI.md

All rules for this repo live in **AGENTS.md** so that Gemini CLI, Antigravity,
Claude Code and Codex follow the same ones. Read and follow it fully:

@AGENTS.md

Gemini CLI specifics:
- Hooks in `.gemini/settings.json`: prompts are saved to `ai-log/raw/` (`scripts/log_prompt.py`),
  edits with secrets are blocked (`scripts/security_check.py`), and docs are
  checked after `git commit` (`scripts/docs_check.py`). Fix what they flag; never work around them.
- Mentor commands exist as slash commands in `.gemini/commands/` (e.g. `/baho`).
