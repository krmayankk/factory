#!/usr/bin/env python3
"""The project toolkit (factory PLAN.md, F1.7): the steps every project's shipped
workflows share. Copied into each project as .factory/toolkit.py; the workflows in
template/.github/workflows call it, so a project gets scheduled data, a Claude step,
publishing and notifications by writing Makefile targets — never a workflow file.

Subcommands (each reads its inputs from files and environment variables, never from
interpolated shell text):
  due KEY            is the scheduled work named KEY in toolkit.json due this hour?
                     Writes due=true|false to $GITHUB_OUTPUT. A manual run or a push is
                     always due; a scheduled run is due every toolkit.json[KEY] hours.
  has-target NAME    does the Makefile define NAME? Writes has=true|false.
  preflight ENV NAME...
                     fail, naming them, if any of the secrets NAME is empty.
  llm-report FILE REQUIRED
                     say what Claude did (from its JSON output FILE) and fail unless
                     it wrote the file REQUIRED.
  notify FILE        open an issue from the markdown FILE (GitHub emails it to the
                     owner) and close the previous one. No FILE means nothing to say.

Stdlib only.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time

CONFIG = "toolkit.json"
KEYS = ("refresh_hours", "pipeline_hours")
MAX_HOURS = 24 * 7
NOTIFY_LABEL = "notify"
TITLE_MAX = 120


class ToolkitError(Exception):
    pass


def load_config(root: pathlib.Path) -> dict[str, int]:
    """toolkit.json -> {key: hours}. Missing file or key means 0 (never on a schedule)."""
    path = root / CONFIG
    if not path.exists():
        return {k: 0 for k in KEYS}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise ToolkitError(f"{CONFIG} is not valid JSON: {e}") from None
    if not isinstance(raw, dict):
        raise ToolkitError(f"{CONFIG} must be an object")
    unknown = sorted(set(raw) - set(KEYS))
    if unknown:
        raise ToolkitError(f"{CONFIG}: unknown keys: {', '.join(unknown)}")
    out = {}
    for k in KEYS:
        v = raw.get(k, 0)
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= MAX_HOURS:
            raise ToolkitError(f"{CONFIG}: {k} must be a whole number of hours, 0-{MAX_HOURS}")
        out[k] = v
    return out


def is_due(hours: int, event: str, now: float) -> bool:
    """Scheduled runs arrive hourly; one in every `hours` does the work."""
    if event != "schedule":
        return True
    return hours > 0 and int(now // 3600) % hours == 0


def has_target(makefile: str, name: str) -> bool:
    return re.search(rf"^{re.escape(name)}\s*:(?!=)", makefile, re.MULTILINE) is not None


def missing_secrets(names: list[str], env: dict[str, str]) -> list[str]:
    return [n for n in names if not env.get(n)]


def llm_summary(raw: str) -> str:
    try:
        r = json.loads(raw)
        if not isinstance(r, dict):
            raise ValueError("not an object")
    except ValueError as e:
        return f"Claude's output is unreadable ({e})"
    denied = sorted({d.get("tool_name", "?") for d in r.get("permission_denials") or []})
    last = str(r.get("result", ""))[:400].replace("\n", " ")
    return (f"subtype: {r.get('subtype')} | is_error: {r.get('is_error')} | "
            f"turns: {r.get('num_turns')} | denied tools: {', '.join(denied) or 'none'}\n"
            f"last message (first 400 chars): {last}")


def split_notice(text: str, today: str) -> tuple[str, str]:
    """(title, body): the title is a leading `# heading`, else a dated default."""
    lines = text.strip().splitlines()
    if lines and lines[0].startswith("# "):
        title = lines[0][2:].strip()
        body = "\n".join(lines[1:]).strip()
    else:
        title, body = f"Update {today}", text.strip()
    title = re.sub(r"\s+", " ", title)[:TITLE_MAX] or f"Update {today}"
    return title, body or "(no details)"


def gh(method: str, path: str, body: dict | None = None):
    cmd = ["gh", "api", "-X", method, path]
    if body is not None:
        cmd += ["--input", "-"]
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise ToolkitError(f"{method} {path}: {(r.stderr or r.stdout).strip()[:300]}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def notify(api, repo: str, text: str, assignee: str, today: str) -> str:
    """Close earlier notices, open this one. Returns the new issue's URL."""
    title, body = split_notice(text, today)
    try:
        api("POST", f"repos/{repo}/labels",
            {"name": NOTIFY_LABEL, "color": "0b7a5c", "description": "Sent by the pipeline"})
    except ToolkitError:
        pass  # the label already exists
    earlier = api("GET", f"repos/{repo}/issues?labels={NOTIFY_LABEL}&state=open&per_page=50"
                         "&creator=github-actions%5Bbot%5D") or []
    for issue in earlier:
        api("PATCH", f"repos/{repo}/issues/{issue['number']}",
            {"state": "closed", "state_reason": "completed"})
    new = {"title": title, "body": body, "labels": [NOTIFY_LABEL]}
    if assignee:
        try:
            return api("POST", f"repos/{repo}/issues", dict(new, assignees=[assignee]))["html_url"]
        except ToolkitError:
            print(f"could not assign {assignee}; posting without an assignee")
    return api("POST", f"repos/{repo}/issues", new)["html_url"]


def owner_login(root: pathlib.Path) -> str:
    try:
        login = json.loads((root / ".factory" / "agent.json").read_text())["approver"]
    except (OSError, ValueError, KeyError):
        return ""
    return login if re.fullmatch(r"[A-Za-z0-9-]+", str(login)) else ""


def output(**values: str) -> None:
    for k, v in values.items():
        print(f"{k}={v}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            for k, v in values.items():
                f.write(f"{k}={v}\n")


def main(argv: list[str]) -> int:
    root = pathlib.Path.cwd()
    try:
        cmd, args = (argv[0], argv[1:]) if argv else ("", [])
        if cmd == "due" and len(args) == 1 and args[0] in KEYS:
            hours = load_config(root)[args[0]]
            due = is_due(hours, os.environ.get("EVENT", ""), time.time())
            print(f"{args[0]} = {hours}; event = {os.environ.get('EVENT', '')!r}")
            output(due="true" if due else "false")
            return 0
        if cmd == "has-target" and len(args) == 1:
            mk = root / "Makefile"
            found = mk.exists() and has_target(mk.read_text(encoding="utf-8"), args[0])
            output(has="true" if found else "false")
            return 0
        if cmd == "preflight" and len(args) >= 2:
            missing = missing_secrets(args[1:], dict(os.environ))
            if missing:
                print(f"::error::Missing in environment '{args[0]}': {' '.join(missing)} — "
                      f"add them in Settings → Environments → {args[0]} (deployment branch: main).")
                return 1
            return 0
        if cmd == "llm-report" and len(args) == 2:
            try:
                raw = pathlib.Path(args[0]).read_text(encoding="utf-8")
            except OSError:
                raw = ""
            print(llm_summary(raw))
            required = pathlib.Path(args[1])
            if not required.is_file() or required.stat().st_size == 0:
                print(f"::error::Claude did not write {args[1]} (see the report above)")
                return 1
            return 0
        if cmd == "notify" and len(args) == 1:
            path = pathlib.Path(args[0])
            if not path.is_file() or not path.read_text(encoding="utf-8").strip():
                print(f"no {args[0]}: nothing to send")
                return 0
            print(notify(gh, os.environ["GITHUB_REPOSITORY"], path.read_text(encoding="utf-8"),
                         owner_login(root), time.strftime("%Y-%m-%d", time.gmtime())))
            return 0
    except ToolkitError as e:
        print(f"::error::{e}")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
