#!/usr/bin/env python3
"""Merge modes (PLAN.md F1.8, rule S2): merge a project's pull requests without the
owner, when — and only when — every rule below holds.

Runs only in this repository's .github/workflows/auto-merge.yml, never in a project, so
project code cannot change what merges it.

A project is in auto mode when ALL hold:
  - its idea on main says `merge: auto` (which idea.py allows only with `cloud: none`);
  - its environments are only the standard ones: ALLOWED_ENVIRONMENTS, and `live` while
    it has a required reviewer. Code merged to main runs inside the project's
    workflows, so in a project with any other environment an unreviewed merge could
    reach that environment's secrets.

In an auto project a pull request merges when ALL hold:
  - it targets main from a branch of the same repository, and is not a draft;
  - it was opened by the build agent or the owner (owner = the owner's own sessions);
  - it does not carry the `hold` label;
  - it changes no protected path (PROTECTED): workflows, factory files, agent rules;
  - the `checks` job passed on its head commit, nothing else failed or is still running,
    and no review asks for changes.

Everything else waits for the owner, exactly as in manual mode.

Subcommands:
  rules --owner ORG --app-slug SLUG   make each project's `only admin merges` ruleset
                                      match its mode (GH_TOKEN reads public data;
                                      ADMIN_TOKEN: Administration write, used for the
                                      ruleset calls alone)
  merge --owner ORG --approver LOGIN [--dry-run]
                                      evaluate, then merge (GH_TOKEN reads public data;
                                      MERGE_TOKEN: Contents write, used for the merge
                                      call alone)

Stdlib only. Every value from a pull request is data: compared, never executed.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import idea  # noqa: E402

AGENT = "claude[bot]"
HOLD_LABEL = "hold"
REQUIRED_CHECK = "checks"
RULESET = "only admin merges"
# github-pages: the Pages deployment login, no secrets. agent: the build agent's Claude
# token, used by a workflow that runs the agent, not project code.
ALLOWED_ENVIRONMENTS = frozenset({"github-pages", "agent"})
# live: every project has it (gate #2). Allowed only while it has a required reviewer —
# then a job that uses it waits for the owner, so no merge reaches it unapproved.
GATED_ENVIRONMENT = "live"
# Compared lowercase. Directories end with "/".
PROTECTED = (".github/", ".factory/", "proposed-workflows/", "claude.md")
PASSING = frozenset({"success", "skipped", "neutral"})
MAX_FILES = 3000  # GitHub lists at most this many files for a pull request


class ApiError(Exception):
    pass


def gh(method: str, path: str, body: dict | None = None, token: str | None = None):
    """One GitHub REST call through the `gh` CLI. Returns parsed JSON (None if empty)."""
    cmd = ["gh", "api", "-X", method, path]
    env = dict(os.environ)
    if token is not None:
        env["GH_TOKEN"] = token
    if body is not None:
        cmd += ["--input", "-"]
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None,
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise ApiError(f"{method} {path}: {(r.stderr or r.stdout).strip()[:300]}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def paged(api, path: str, key: str | None = None, limit: int = MAX_FILES) -> list:
    """Every item of a list endpoint, 100 a page."""
    out: list = []
    sep = "&" if "?" in path else "?"
    page = 1
    while len(out) <= limit:
        data = api("GET", f"{path}{sep}per_page=100&page={page}")
        items = data[key] if key else data
        out.extend(items)
        if len(items) < 100:
            break
        page += 1
    return out


# ---- which projects are in auto mode -------------------------------------------------

def idea_modes() -> dict[str, str]:
    """Project name -> 'auto' | 'manual', from the validated ideas on this checkout."""
    cfg = idea.load_config()
    modes: dict[str, str] = {}
    for path in idea.all_ideas():
        if idea.validate(path, cfg):
            continue  # CI rejects invalid ideas; never act on one
        fields = idea.parse(path)[0]
        modes[fields["name"]] = fields.get("merge", idea.OPTIONAL["merge"])
    return modes


def extra_environments(environments: list[dict]) -> list[str]:
    """Environments whose secrets merged code could reach without the owner."""
    extra = []
    for e in environments:
        name = e.get("name", "?")
        if name in ALLOWED_ENVIRONMENTS:
            continue
        gated = any(r.get("type") == "required_reviewers"
                    for r in e.get("protection_rules") or [])
        if name == GATED_ENVIRONMENT and gated:
            continue
        extra.append(name if name != GATED_ENVIRONMENT else f"{name} (no required reviewer)")
    return sorted(extra)


def project_mode(api, repo: str, declared: str) -> tuple[str, str]:
    """('auto' | 'manual' | 'absent', why). Auto needs the idea AND a secret-free repo."""
    try:
        envs = paged(api, f"repos/{repo}/environments", "environments")
    except ApiError as e:
        if "Not Found" in str(e) or "HTTP 404" in str(e):
            return "absent", "repository does not exist"
        raise
    if declared != "auto":
        return "manual", "idea says merge: manual (or does not say)"
    extra = extra_environments(envs)
    if extra:
        return "manual", ("has environment(s) that can hold secrets: " + ", ".join(extra)
                          + " — merged code could reach them, so the owner merges")
    return "auto", "idea says merge: auto"


# ---- one pull request ----------------------------------------------------------------

def protected_paths(files: list[dict]) -> list[str]:
    """Changed paths (old and new names) that only the owner may change."""
    hits = set()
    for f in files:
        for name in (f.get("filename"), f.get("previous_filename")):
            if name and name.lower().startswith(PROTECTED):
                hits.add(name)
    return sorted(hits)


def checks_verdict(check_runs: list[dict], status: dict) -> str | None:
    """None when CI is green on the head commit; otherwise why not."""
    running = sorted(c["name"] for c in check_runs if c.get("status") != "completed")
    if running:
        return "still running: " + ", ".join(running)
    failed = sorted(c["name"] for c in check_runs if c.get("conclusion") not in PASSING)
    if failed:
        return "not passing: " + ", ".join(failed)
    if not any(c["name"] == REQUIRED_CHECK and c.get("conclusion") == "success"
               for c in check_runs):
        return f"the `{REQUIRED_CHECK}` job has not passed on this commit"
    if status.get("total_count", 0) and status.get("state") != "success":
        return f"commit status is {status.get('state')}"
    return None


def reviews_verdict(reviews: list[dict]) -> str | None:
    """None unless someone's latest review asks for changes."""
    latest: dict[str, str] = {}
    for r in reviews:
        if r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[(r.get("user") or {}).get("login", "?")] = r["state"]
    asking = sorted(u for u, s in latest.items() if s == "CHANGES_REQUESTED")
    return ("changes requested by " + ", ".join(asking)) if asking else None


def pr_shape_verdict(pr: dict, repo: str, authors: set[str]) -> str | None:
    """Checks that need nothing but the pull request itself."""
    if pr.get("draft"):
        return "draft"
    if pr["base"]["ref"] != "main":
        return f"targets {pr['base']['ref']}, not main"
    head_repo = (pr["head"].get("repo") or {}).get("full_name", "")
    if head_repo.lower() != repo.lower():
        return "comes from a fork"
    author = (pr.get("user") or {}).get("login", "")
    if author not in authors:
        return f"opened by {author}, not the build agent or the owner"
    if any(l.get("name") == HOLD_LABEL for l in pr.get("labels", [])):
        return f"has the `{HOLD_LABEL}` label"
    return None


def decide(api, repo: str, pr: dict, authors: set[str]) -> tuple[bool, str]:
    """(merge?, why). Cheapest checks first; any doubt means the owner merges."""
    why = pr_shape_verdict(pr, repo, authors)
    if why:
        return False, why
    n, sha = pr["number"], pr["head"]["sha"]
    files = paged(api, f"repos/{repo}/pulls/{n}/files")
    if not files:
        return False, "changes no files"
    if len(files) >= MAX_FILES:
        return False, "too many files to check"
    hits = protected_paths(files)
    if hits:
        shown = ", ".join(hits[:3]) + (" …" if len(hits) > 3 else "")
        return False, f"changes owner-only path(s): {shown}"
    why = checks_verdict(paged(api, f"repos/{repo}/commits/{sha}/check-runs", "check_runs"),
                         api("GET", f"repos/{repo}/commits/{sha}/status"))
    if why:
        return False, why
    why = reviews_verdict(paged(api, f"repos/{repo}/pulls/{n}/reviews"))
    if why:
        return False, why
    return True, "all rules hold"


def merge_all(api, merge_api, owner: str, approver: str, modes: dict[str, str],
              dry_run: bool) -> list[tuple[str, str, str]]:
    """Returns rows of (pull request, outcome, why). `merge_api` holds the merge token."""
    rows: list[tuple[str, str, str]] = []
    authors = {AGENT, approver}
    for name in sorted(n for n, m in modes.items() if m == "auto"):
        repo = f"{owner}/{name}"
        mode, why = project_mode(api, repo, "auto")
        if mode != "auto":
            rows.append((repo, "skipped", why))
            continue
        for pr in paged(api, f"repos/{repo}/pulls?state=open&base=main"):
            ref = f"{repo}#{pr['number']}"
            ok, why = decide(api, repo, pr, authors)
            if not ok:
                rows.append((ref, "waits for the owner", why))
            elif dry_run:
                rows.append((ref, "would merge", why))
            else:
                try:
                    # `sha` makes GitHub refuse if the branch moved since it was checked.
                    merge_api("PUT", f"repos/{repo}/pulls/{pr['number']}/merge",
                              {"merge_method": "squash", "sha": pr["head"]["sha"]})
                    rows.append((ref, "merged", why))
                except ApiError as e:
                    rows.append((ref, "merge refused", str(e)))
    return rows


# ---- the ruleset follows the mode ----------------------------------------------------

def desired_bypass(actors: list[dict], app_id: int, auto: bool) -> list[dict] | None:
    """The ruleset's bypass list with the factory App present iff auto. None = no change."""
    def is_app(a: dict) -> bool:
        return a.get("actor_type") == "Integration" and a.get("actor_id") == app_id
    keep = [{k: a[k] for k in ("actor_id", "actor_type", "bypass_mode")}
            for a in actors if not is_app(a)]
    present = [a for a in actors if is_app(a)]
    if auto:
        if len(present) == 1 and present[0].get("bypass_mode") == "pull_request":
            return None
        return keep + [{"actor_id": app_id, "actor_type": "Integration",
                        "bypass_mode": "pull_request"}]
    return keep if present else None


def sync_rules(api, admin_api, owner: str, app_id: int,
               modes: dict[str, str]) -> list[tuple[str, str, str]]:
    """`admin_api` holds the admin token: only it can see or change a bypass list."""
    rows: list[tuple[str, str, str]] = []
    for name, declared in sorted(modes.items()):
        repo = f"{owner}/{name}"
        mode, why = project_mode(api, repo, declared)
        if mode == "absent":
            continue
        found = [r for r in paged(admin_api, f"repos/{repo}/rulesets")
                 if r.get("name") == RULESET]
        if len(found) != 1:
            rows.append((repo, "left alone", f"expected one `{RULESET}` ruleset, found {len(found)}"))
            continue
        rs = admin_api("GET", f"repos/{repo}/rulesets/{found[0]['id']}")
        new = desired_bypass(rs.get("bypass_actors") or [], app_id, mode == "auto")
        if new is None:
            rows.append((repo, mode, why))
            continue
        admin_api("PUT", f"repos/{repo}/rulesets/{rs['id']}", {"bypass_actors": new})
        rows.append((repo, f"{mode} (ruleset updated)", why))
    return rows


def app_id_from(given: str, slug: str, admin_api) -> int:
    """The App id: the APP_ID variable when set, else looked up with the App's token."""
    if given:
        if not given.isdigit():
            raise ApiError(f"APP_ID {given!r} is not a number")
        return int(given)
    return int(admin_api("GET", f"apps/{slug}")["id"])


# ---- command line --------------------------------------------------------------------

def report(title: str, head: tuple[str, str, str], rows: list[tuple[str, str, str]]) -> None:
    lines = [f"### {title}", "", "| " + " | ".join(head) + " |", "|---|---|---|"]
    lines += ["| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |"
              for r in rows] or ["| — | nothing to do | |"]
    text = "\n".join(lines) + "\n"
    print(text)
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(text)


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rules")
    r.add_argument("--owner", required=True); r.add_argument("--app-slug", required=True)
    m = sub.add_parser("merge")
    m.add_argument("--owner", required=True); m.add_argument("--approver", required=True)
    m.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)

    try:
        modes = idea_modes()
        if a.cmd == "rules":
            admin = os.environ.get("ADMIN_TOKEN", "")
            if not admin:
                print("::error::ADMIN_TOKEN is not set")
                return 1
            # The App's id is what a ruleset's bypass list names. This repository's own
            # token may not look an App up; the App's token may look itself up.
            app_id = app_id_from(os.environ.get("APP_ID", ""), a.app_slug,
                                 lambda *x: gh(*x, token=admin))
            report("Merge mode per project", ("Project", "Mode", "Why"),
                   sync_rules(gh, lambda *x: gh(*x, token=admin), a.owner, app_id, modes))
            return 0
        token = os.environ.get("MERGE_TOKEN", "")
        if not a.dry_run and not token:
            print("::error::MERGE_TOKEN is not set (use --dry-run to only evaluate)")
            return 1
        rows = merge_all(gh, lambda *x: gh(*x, token=token), a.owner, a.approver, modes,
                         a.dry_run)
        report("Auto-merge", ("Pull request", "Outcome", "Why"), rows)
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a", encoding="utf-8") as f:
                f.write(f"candidates={sum(1 for x in rows if x[1] == 'would merge')}\n")
        return 1 if any(x[1] == "merge refused" for x in rows) else 0
    except ApiError as e:
        print(f"::error::{e}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
