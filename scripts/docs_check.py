#!/usr/bin/env python3
"""Check that the project docs follow the format in AGENTS.md (section 6).

By hand:   python3 scripts/docs_check.py
As a hook: python3 scripts/docs_check.py --hook
  (after a shell command in Claude Code / Codex / Gemini CLI; only reacts to
  `git commit` / `git push`, then tells the AI what to fix. Never blocks.)

Checks: VERSION is X.Y.Z; CHANGELOG headings look like
"## YYYY-MM-DD — Short description (X.Y.Z)" and the newest version equals
VERSION; TODOS.md has ## Now first (prose, not empty), ## Open, ## Done last;
docs/decisions.md entries have Why / Rejected / Revisit when.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
CL_HEAD = re.compile(r"^## (\d{4}-\d{2}-\d{2}) — (.+?)(?: \((\d+\.\d+\.\d+)\))?$")
CL_SUBS = {"### Added", "### Changed", "### Fixed", "### Removed"}
DEC_HEAD = re.compile(r"^## \d{4}-\d{2}-\d{2} — .+")


def read(rel):
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        text = f.read()
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)  # ignore HTML comments


def check():
    problems = []
    version = (read("VERSION") or "").strip()
    if not SEMVER.match(version):
        problems.append(f"VERSION must be one line X.Y.Z (found: {version!r}).")

    cl = read("CHANGELOG.md")
    if cl is None:
        problems.append("CHANGELOG.md is missing.")
    else:
        top_version = None
        for line in cl.splitlines():
            if line.startswith("## "):
                m = CL_HEAD.match(line)
                if not m:
                    problems.append(f"CHANGELOG heading not in format '## YYYY-MM-DD — Short description (X.Y.Z)': {line}")
                elif m.group(3) and top_version is None:
                    top_version = m.group(3)
            elif line.startswith("### ") and line.strip() not in CL_SUBS:
                problems.append(f"CHANGELOG subsection must be Added/Changed/Fixed/Removed: {line}")
        if top_version and SEMVER.match(version) and top_version != version:
            problems.append(f"Newest CHANGELOG version ({top_version}) is not equal to VERSION ({version}).")

    todos = read("TODOS.md")
    if todos is None:
        problems.append("TODOS.md is missing.")
    else:
        sections = re.findall(r"^## (.+)$", todos, flags=re.M)
        if not sections or sections[0].strip() != "Now":
            problems.append("TODOS.md must start with '## Now'.")
        if "Open" not in [s.strip() for s in sections]:
            problems.append("TODOS.md needs an '## Open' section.")
        if not sections or sections[-1].strip() != "Done":
            problems.append("TODOS.md must end with '## Done'.")
        now = re.search(r"^## Now\s*\n(.*?)(?=^## |\Z)", todos, flags=re.M | re.S)
        if now:
            body = [l for l in now.group(1).splitlines() if l.strip()]
            if not body:
                problems.append("TODOS.md '## Now' is empty: write what is in progress and the next step.")
            elif any(l.lstrip().startswith("- [") for l in body):
                problems.append("TODOS.md '## Now' must be prose, not a checklist (tasks go in ## Open).")
            elif len(body) > 3:
                problems.append("TODOS.md '## Now' should be at most 3 lines.")
        for name, body in re.findall(r"^## (.+)\n(.*?)(?=^## |\Z)", todos, flags=re.M | re.S):
            name = name.strip()
            if name == "Done" and re.search(r"^\s*- \[ \]", body, flags=re.M):
                problems.append("TODOS.md '## Done' has unchecked items.")
            if name not in ("Now", "Done") and re.search(r"^\s*- \[x\]", body, flags=re.M | re.I):
                problems.append(f"TODOS.md '## {name}' has checked items: move them to ## Done.")

    dec = read("docs/decisions.md")
    if dec:
        for block in re.split(r"^(?=## )", dec, flags=re.M):
            if not block.startswith("## "):
                continue
            head = block.splitlines()[0]
            if not DEC_HEAD.match(head):
                problems.append(f"docs/decisions.md heading must be '## YYYY-MM-DD — decision': {head}")
            for key in ("Why:", "Rejected:", "Revisit when:"):
                if key not in block:
                    problems.append(f"docs/decisions.md entry '{head[3:]}' is missing '{key}'.")
    return problems


def hook():
    try:
        # Байты, а не sys.stdin.read(): тот на Windows декодирует кодовой страницей ANSI (cp1251)
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        data = {}
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if isinstance(cmd, list):
        cmd = " ".join(cmd)
    m = re.search(r"\bgit\s+(?:-C\s+\S+\s+)?(commit|push)\b", cmd)
    if not m:
        print("{}")
        return
    notes = check()
    if m.group(1) == "commit":
        changed = subprocess.run(["git", "-C", ROOT, "show", "--name-only", "--format=", "HEAD"],
                                 capture_output=True, text=True).stdout.split()
        if not any(os.path.basename(f) in ("CHANGELOG.md", "TODOS.md", "VERSION", "README.md") for f in changed):
            notes.append("This commit changed no docs file. If the change is notable, update CHANGELOG.md, "
                         "VERSION and README.md; either way keep '## Now' in TODOS.md current.")
    if not notes:
        print("{}")
        return
    event = data.get("hook_event_name") or "PostToolUse"
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": event,
        "additionalContext": "Docs check (AGENTS.md section 6):\n- " + "\n- ".join(notes)}}))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    if "--hook" in sys.argv:
        try:
            hook()
        except Exception as exc:  # never break the tool
            print(f"docs_check: {exc}", file=sys.stderr)
            print("{}")
        sys.exit(0)
    found = check()
    if found:
        print("Docs check found problems:")
        for p in found:
            print(" - " + p)
        sys.exit(1)
    print("Docs check: OK")
