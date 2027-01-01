#!/usr/bin/env python3
"""Keep the README's project index in step with ideas/.

Every merged idea becomes a repository, so the ideas are the list of what the factory
has created. This writes a table (project, what it is, links) between the markers in
README.md. CI runs it with --check, so an idea PR that does not update the index fails:
the list can never fall behind. Stdlib only; reads no network.

Usage: index.py            rewrite README.md
       index.py --check    exit 1 if README.md is out of date
"""
from __future__ import annotations

import argparse
import html
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import idea  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
START, END = "<!-- projects:start -->", "<!-- projects:end -->"
MAX_SUMMARY = 160


def summary(body: str) -> str:
    """First sentence of the idea's Problem section, as one safe table cell."""
    text = " ".join(idea.sections(body).get("problem", "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    text = m.group(1) if m else text
    if len(text) > MAX_SUMMARY:
        text = text[:MAX_SUMMARY].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return html.escape(text, quote=False).replace("|", "\\|")


def rows(paths: list[pathlib.Path], owner: str) -> list[str]:
    out = []
    pages = owner.lower()
    for p in sorted(paths, key=lambda p: p.stem):
        fields, body = idea.parse(p)
        name = fields["name"]
        links = [f"[site](https://{pages}.github.io/{name}/)", f"[idea](ideas/{name}.md)"]
        what = (html.escape(fields["summary"], quote=False).replace("|", "\\|")
                if fields.get("summary") else summary(body))
        out.append(f"| [{name}](https://github.com/{owner}/{name}) | {what} | {' · '.join(links)} |")
    return out


def block(paths: list[pathlib.Path], owner: str) -> str:
    n = len(paths)
    lines = [START,
             f"{n} project{'s' if n != 1 else ''} so far. Live status of each (stage, CI, activity): "
             "[the status page](https://krmayankk.github.io/factory/).",
             "",
             "| Project | What it is | Links |",
             "|---|---|---|",
             *rows(paths, owner),
             END]
    return "\n".join(lines)


def render(readme: str, paths: list[pathlib.Path], owner: str) -> str:
    if START not in readme or END not in readme:
        raise SystemExit(f"README.md needs the markers {START} and {END}")
    before, rest = readme.split(START, 1)
    _, after = rest.split(END, 1)
    return before + block(paths, owner) + after


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    owner = idea.load_config()["projects_owner"]
    current = README.read_text(encoding="utf-8")
    wanted = render(current, idea.all_ideas(), owner)
    if args.check:
        if current != wanted:
            print("README.md's project index is out of date: run `make index` and commit it.")
            return 1
        print("README.md's project index is up to date")
        return 0
    README.write_text(wanted, encoding="utf-8")
    print(f"README.md index: {len(idea.all_ideas())} project(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
