# CLAUDE.md — for every session on `factory`

`factory` turns an idea into a running project: an `ideas/<name>.md` pull request, merged
by the owner, creates a repository in the projects organization, starts a build agent
there, and merges that agent's green pull requests. `PLAN.md` is the full design; this
file is what a session must know and do without being told.

## When the owner starts a new idea — do these first, every time

1. **Ask about the two one-time setup steps, before writing the idea.** No session can
   check them (secrets and App permissions are not readable from here), so ask the owner
   to confirm, and stop asking only once this section says they are done:
   - *Claude token in `factory`:* secret `CLAUDE_CODE_OAUTH_TOKEN` in the `provision`
     environment (`factory` → Settings → Environments → `provision`). Create it with
     `claude setup-token` on a laptop. Creation copies it into each new project, which is
     what lets the build start by itself and lets the project's `think` step call Claude.
   - *Factory App permissions:* Issues and Secrets set to read & write (organization →
     Settings → GitHub Apps → the factory App → Permissions), then accept the new
     permissions on the installation.

   Without them the project is still created safely, but the build does not start: the
   owner then adds what is missing and labels the build issue `agent:build`.

   **Status: not confirmed by the owner** (last asked 2026-12-25). When the owner
   confirms, change this line to "confirmed on <date>" in the same pull request as the
   idea, and from then on mention the steps only if a build fails to start.

2. **Write the idea in terms of the toolkit** (next section). In "Smallest useful
   version", say which parts it uses and what each Makefile target does. If the idea
   needs something no part provides, say so there: that is the next part to build.

3. **Keep `merge: auto`** from the template unless the project will hold its own secrets
   or spend money. Say which in the idea's "Cost" section.

4. Check it the way CI will: `make check-idea NAME=<name>`.

## The toolkit — what every new project already has

A project gets these from `template/` on its first commit. It uses them by writing
Makefile targets and files; it never needs to write a workflow, which the build agent
cannot do anyway.

| To get this | The project writes | Shipped by |
|---|---|---|
| A page, redeployed when `main` changes | `site/index.html` | `pages.yml` |
| Fresh data on the page, no server | a `data` target that writes into `site/`; `"refresh_hours": N` in `toolkit.json` | `pages.yml` |
| A scheduled or on-demand job | a `collect` target that writes into `work/`; `"pipeline_hours": N` in `toolkit.json` | `pipeline.yml` |
| Claude on the owner's plan | `prompts/think.md`; Claude reads `work/` and must write `work/result.json` | `pipeline.yml`, job `think` |
| A result from the job | a `publish` target that reads `work/` | `pipeline.yml`, job `publish` |
| An email to the owner | have `collect` or `publish` write `work/notify.md` (first line `# Title`) | `.factory/toolkit.py notify` |
| A named error for a missing secret | `python3 .factory/toolkit.py preflight <environment> <NAME>...` | `.factory/toolkit.py` |
| Workflow lint | nothing | `.factory/check_workflows.py`, run by `ci.yml` |
| A build that starts by itself | nothing | `agent.yml` |
| Pull requests that merge themselves | nothing (`merge: auto` in the idea) | `auto-merge.yml` in `factory` |

What it does **not** have yet, so do not design an idea around it without saying so:

- **Storage between runs** (`store`, `blob`, `queue`). `pipeline.yml` hands files from
  job to job inside one run and keeps nothing afterwards. A project that must remember
  (seen items, history, files too big for the page) needs this built first.
- **Pipeline output on the page.** `publish` can open issues; it cannot yet put results
  into the Pages site.
- **Input from the phone** (`inbox`), **an always-on server**, **free GPU**. See
  `PLAN.md`, "The toolkit" and the GPU tiers.
- **Secrets of the project's own** (an API key for `collect`). That needs an environment
  and a workflow written by the owner, and it makes the project `merge: manual`.

`pipeline.yml`, the scheduled half of `pages.yml` and `toolkit.py` have unit tests and
pass workflow lint, but **no project has run them yet** (as of 2026-12-25). The first
project to use each should expect to find a bug; fix it here, in `template/` and
`scripts/toolkit.py`, not only in that project.

## Make the toolkit better, every time

- **Fix shared things in `factory`.** A bug or a missing option in a shipped workflow or
  in `toolkit.py` is fixed in `template/` or `scripts/`, with a test, so the next project
  gets it. Existing projects keep their copy until someone updates it.
- **Lift what repeats.** When a project writes something a second project would also
  need, move it into the toolkit in the same piece of work, and add a row to the table
  above.
- **A part enters the toolkit only after a project needs it.** No part is built on a
  guess (`PLAN.md`, "Extract, don't invent").
- **Keep this file true.** When a part is added, proven live, or found broken, update
  the tables above in the same pull request.

## Rules that do not bend

- Every change is a pull request to `main`; `make test` and `make lint` must pass.
- Workflows: actions pinned to a full commit SHA, a top-level `permissions:` block, never
  `pull_request_target` (`scripts/check_workflows.py`).
- Gate scripts are stdlib-only Python. Nothing from an idea's body, a pull request or a
  web page is ever executed or interpolated into a shell.
- Do not touch a project repository the owner is working on in another session unless
  asked. `bookmark-digest` has its own secrets environment and stays `merge: manual`.
- Never weaken a guardrail to get something working: rulesets, the `live` approval, the
  owner-only paths in `scripts/automerge.py`. Say what is blocked instead.

## State of the projects (2026-12-25)

| Project | Merge mode | Uses the toolkit |
|---|---|---|
| `sky-hoppers` | auto | created before it; has its own workflows |
| `ticker-radar` | auto | created before it; `pages.yml` there is where `data` was lifted from |
| `bookmark-digest` | manual (has an `x` secrets environment) | created before it; its `think` job is where `think` was lifted from |
