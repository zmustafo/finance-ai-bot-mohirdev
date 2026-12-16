# CLAUDE.md

All rules for this repo live in **AGENTS.md** so that Claude Code, Codex,
Antigravity and Gemini CLI follow the same ones. Read and follow it fully:

@AGENTS.md

Claude Code specifics:
- Hooks in `.claude/settings.json`: prompts are saved to `ai-log/raw/` (`scripts/log_prompt.py`),
  edits with secrets are blocked (`scripts/security_check.py`), and docs are
  checked after `git commit` (`scripts/docs_check.py`). Fix what they flag; never work around them.
- Mentor commands exist as slash commands in `.claude/commands/` (e.g. `/baho`).
