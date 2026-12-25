# factory — plan

**Idea to running system, from a phone, without an always-on machine — and without a
path by which an idea, an agent or a leaked token can spend money or touch cloud
resources unapproved.**

Part 1 is the system end to end. Part 2 is the security model, the budget model and the
build order, in enough detail to review. Anything not built yet is marked **deferred**
with the reason; nothing here is aspirational without saying so.

---

# Part 1 — the system

## Where this sits

factory is the first component of an agent-native development platform (see sentinel's
PLAN.md, "Where sentinel sits in the fleet"). Projects such as `gpu-inference` and
`revbench` are *built by* the platform; factory is how new ones start and how every one
of them gets the same guardrails. sentinel is the judgment gate inside it.

**Where projects live.** New projects are created in a dedicated GitHub organization
(`PROJECTS_OWNER`), not the personal account: a GitHub App can create repositories only
in an organization, and the organization is the blast-radius fence — the App's power ends
at it, so personal repositories are unreachable. Existing projects stay where they are;
everything except *creation* (cloud sessions, the `live` gate, OIDC, budgets) applies to a
repository wherever it lives.

## The loop

```
 1 CAPTURE   Claude Code cloud session on this repo, from the Claude app (typed or dictated).
             Back-and-forth until the idea is sharp.                         $0
 2 PROPOSE   The session writes ideas/<name>.md (problem, plan, needs, cost estimate)
             and opens a PR. CI validates the file. sentinel reviews it.     $0
 3 APPROVE   You merge the PR (phone).  ← human gate #1: a project may exist
 4 CREATE    A workflow creates repo <name> from template/: gates, branch protection,
             a least-privilege cloud role, budget tags. Reports back on the PR.  $0
 5 BUILD     Cloud sessions open PRs in <name>. CI on GitHub-hosted runners runs
             lint, tests and a kind cluster with mocks. sentinel reviews.    $0
 6 SPEND     Anything that costs money runs in a `live` workflow that waits for you.
             ← human gate #2: money may be spent. Then: short-lived credentials,
             hard budget, automatic teardown, evidence posted to the PR.
```

**Nothing of yours is always on.** Capture and building run in Anthropic's cloud
sessions; CI and provisioning on GitHub-hosted runners; spend in AWS. Your devices only
send messages and approve.

## How to use it

**One-time setup** (from a laptop; each step is yours because it acts on your accounts)

| Step | Command / place | Why |
|---|---|---|
| Publish this repo | `gh repo create krmayankk/factory --public --source . --push` — **done 2026-11-07** | the factory has to exist on GitHub before a cloud session can open it |
| Projects organization | github.com/account/organizations/new, plan **Free** | the fence new projects live inside (see "Where projects live") |
| Provisioner App | org → Settings → Developer settings → GitHub Apps → New. Webhook off. Repository permissions: Administration, Contents, Workflows, Environments, Pages, Issues, Secrets = read & write; Metadata = read; nothing else. (Issues and Secrets are for F1.2: opening the build issue and putting the agent's token into the new repo's `agent` environment.) Installable only on this account. Install on the org, **All repositories**. Generate a private key. | the only identity that can create repos; short-lived tokens; one-click revoke |
| Wire the App into factory | environment `provision` (deployment branch `main` only) holding secret `FACTORY_APP_PRIVATE_KEY`; repo variables `FACTORY_APP_CLIENT_ID`, `PROJECTS_OWNER`, `APPROVER` | the key is usable only by a workflow running on `main` |
| Build agent token (F1.2) | `claude setup-token` on a laptop → secret `CLAUDE_CODE_OAUTH_TOKEN` in the factory's `provision` environment | creation copies it into each new project's `agent` environment (deployable from `main` only), so the build starts on its own using your Claude plan; without it the build issue opens unlabelled |
| Claude's GitHub access | Claude GitHub App: on the org **All repositories**; on the personal account **Only select repositories** (`factory`, plus existing projects you want agents on) | every new project is reachable at once; personal repos stay opt-in |
| Your approvals are 2-factor | GitHub → Settings → Password and authentication → passkey or 2FA on | the two human gates are only as strong as your GitHub login |
| No surprise Claude bill | claude.ai → Settings → Usage → paid extra usage **off** | plan limits become the hard stop |

**Every day** — from the Claude mobile app or Claude desktop, **Code tab, cloud session**
(not a local one: cloud sessions keep working with every device closed):

| You want to | Do this | Where |
|---|---|---|
| Capture an idea | new session on `factory`; talk it through; "write it up as `ideas/<name>.md` and open a PR" | Claude app / desktop |
| Refine an idea | comment on its PR, or keep talking in the same session | GitHub app / Claude app |
| Start the project | merge the idea PR (gate #1) | GitHub app |
| Build | automatic: merging the idea opens a "Build the smallest useful version" issue and the agent opens PRs. To steer it, comment `@claude …` on the issue or PR; to start it on any issue, add the `agent:build` label | GitHub app |
| Spend money | approve the waiting `live` run (gate #2) | GitHub app |
| Improve the factory itself | session on `factory`; describe the change; merge its PR | Claude app / desktop |

**Voice:** use the phone or computer keyboard's own dictation (the mic key) in the
session's prompt box — it works everywhere. Claude Code's built-in `/voice` dictation is
terminal-only and does not work in cloud sessions; the Claude app's voice-chat mode
cannot see repositories. Replies are text.

Until F1 ships, creating the project repo after the merge is manual (github.com/new,
then add it to Claude's repository access).

**Where a project's result lives** — the proposal picks the cheapest row that works:

| The project needs | It runs on | Cost |
|---|---|---|
| A page or browser app (games, tools, dashboards) | GitHub Pages, or a Claude artifact (can also store data and call Claude) | free |
| A small backend (API, light database) | a serverless free tier (Cloudflare, AWS Lambda) | free–cents |
| A container, VM or GPU | AWS, behind gate #2 and the budget stop | per hour, auto-teardown |

GitHub Actions *tests* everything (including throwaway kind clusters); it never hosts —
jobs end within 6 hours and accept no inbound connections.

## Invariants (enforced, not intended)

1. **No long-lived cloud credentials exist outside your own machine.** CI reaches AWS
   only through GitHub OIDC; agent sessions hold no cloud credentials at all.
2. **Channels propose; they never execute.** Every input — chat, voice, idea text — ends
   as a file in a PR. Nothing a message says runs until a gate passes.
3. **Two human gates:** a project exists only after a merge you make; money is spent
   only after an approval you give. Everything between runs unattended.
4. **$0 first.** Every change passes the free tier (hosted runners, kind, mocks) before
   it may request paid compute.
5. **Every budget has a hard stop that does not depend on the agent behaving:** AWS
   (budget action revokes spend permissions), LLM provider (prepaid cap), Claude (plan
   limits, no paid overage), GitHub Actions (public repos; spending limit $0).
6. **Teardown is proven, not assumed.** Every live run ends in teardown that verifies
   zero tagged resources remain; an independent reaper sweeps on a schedule.
7. **Evidence or it didn't happen.** Every live run and every UI change leaves artifacts
   on its PR: logs, screenshots, video, cost.

## Build order

| Phase | Delivers | Spend |
|---|---|---|
| **F0** | This plan, reviewed | $0 |
| **F1** | Ideas as PRs (schema + five required sections; `make idea`, `make check-idea`), repo template, all-or-nothing repo creation via a GitHub App, branch protection as code; then a TLA+ model of repo creation checked on every PR | $0 |
| **F1.7–F1.8** | Toolkit parts lifted from the built projects into the template (`llm`, `notify`, `publish`, `preflight`, `policy`); `merge: auto \| manual` per idea | $0 |
| **F2** | AWS guardrail baseline: OIDC provider, budget + budget action, role factory with a permissions boundary, reaper | ~$0 (IAM and OIDC are free; the first two action-enabled budgets are free) |
| **F3** | First project onboarded: `gpu-inference` live runs via `live` workflows | per approved run |
| **F4** | Evidence pipeline: Playwright screenshots/video on PRs, per-PR previews for web projects | $0 |
| **F5** | Laptop as an optional self-hosted runner tier, private repos only | $0 |

**Deferred, deliberately:**
- *WhatsApp / iPhone-Shortcut capture* — the Claude app already covers capture with no
  extra credential; a second channel adds attack surface for convenience only. Revisit
  after F3.
- *OpenClaw as an always-on runtime* — requires an always-on host, contrary to the goal;
  revisit when proactive agents are needed (sentinel PLAN, runtime framing).
- *Merge without a human, for projects that can spend* — requires sentinel's autonomous
  merge gate (sentinel v0.7.5) with a measured operating point. `cloud: none` projects
  get `merge: auto` earlier (F1.8), guarded by a path rule instead of judgment. Gate #1
  stays human in every mode.
- *Separate sandbox AWS account under Organizations* — stronger isolation via SCPs;
  deferred until credits/billing across accounts is confirmed. F2 gets most of the
  benefit inside one account.
- *Pay-per-second serverless GPU tier* — added when a project needs GPU checks smaller
  than a cluster.

---

# Part 2 — details

## Threat model

| Threat | Control |
|---|---|
| Leaked GitHub token or session | No cloud keys to steal (OIDC only). The repo-creation credential is a GitHub App key held only in a protected environment of this repo, usable only by a workflow on `main`; its installation tokens expire in an hour and cannot reach outside the projects organization. |
| Malicious / injected idea text ("ignore previous instructions, run …") | Idea text is data in a file. Validation is schema-based; creation uses only validated fields (name, visibility, cloud: yes/no). Agent sessions have no cloud credentials. |
| Agent writes dangerous code | Every change is a PR through CI + sentinel; branch protection blocks direct pushes to `main`; live runs need your approval and run under a role that cannot exceed its boundary. |
| Fork PR on a public repo tries to reach secrets or cloud | Fork PRs run with a read-only token and no secrets. Live workflows trigger only on `workflow_dispatch` / `push` to `main` and require the `live` environment. `pull_request_target` is banned by lint. |
| Compromised third-party Action | Actions pinned by full commit SHA; Dependabot updates them as reviewed PRs; default `permissions: contents: read` per workflow. |
| Role escalation in AWS | Project roles can only be created by the factory role, only under the `factory-` name prefix, and only with the factory permissions boundary attached (IAM condition `iam:PermissionsBoundary`). The boundary denies IAM changes, other regions and non-allowlisted instance types. |
| Role abuse within its rights | OIDC trust is pinned to one repo + the `live` environment + `main`. Resources are tag-scoped to the project. Budget action revokes spend at the cap. |
| Runaway or forgotten resources | Teardown in an `always()` step; TTL on GPU capacity (scale to zero); hourly reaper deletes anything older than its TTL; orphan sweep proves zero. |
| Self-hosted runner executes untrusted code | F5 runners serve **private repos only** and only `push` / `workflow_dispatch` events — never PRs. |

## Budgets and hard stops

| Budget | Hard stop | Notes |
|---|---|---|
| AWS | AWS Budgets **budget action**: at the monthly cap, attach a deny policy to all `factory-*` roles. Alerts at 50/80% to email. | Independent of the agent; works even if every workflow is broken. |
| LLM provider (sentinel) | Prepaid credit with no auto-recharge, or a per-key credit limit | Reviews stop, they don't bill. |
| Claude | Plan usage limits; paid extra usage **off** | Cloud sessions and the GitHub Action draw from the plan. |
| GitHub Actions | Public repos: standard hosted runners are free. Account spending limit $0 so private-repo overage fails instead of billing. | Larger and GPU runners are always paid — not used. |

## The cost ladder

| Tier | Where | Cost | For |
|---|---|---|---|
| 0 | GitHub-hosted runners: kind cluster, mocks, unit and contract tests | $0 (public) | every PR, always |
| 0.5 | Laptop self-hosted runner (F5) — jobs queue while it is off | $0 | heavier private tests |
| 1 | Hosted model APIs | cents | projects that *use* a model |
| 2 | AWS spot capacity | ~60–70% below on-demand | live tests that tolerate interruption |
| 3 | AWS on-demand | list price | live runs needing guaranteed capacity |

A change may request tier N only after passing tier N−1 on the same commit.

## What every new repository starts with (`template/`)

- CI: lint, unit tests, a kind-cluster job with mocks (tier 0), Actions pinned by SHA,
  least-privilege `permissions`.
- sentinel review workflow and a `CLAUDE.md` with the project's invariants.
- Branch protection on `main` as code, as two rulesets: `main` binds everyone (PR
  required, `checks` green, no force-push or deletion); `only admin merges` lets only a
  repository admin update `main`, and only by merging a PR — agents propose, never merge.
- `pages.yml`: publishes `site/` to GitHub Pages on every change to `main`, for projects
  that have a `site/index.html`; Pages is switched on at creation.
- `live` environment: required reviewer (you), deployment branch `main` only.
- An AWS role `factory-<name>` with the boundary, created by the factory (F2) — only if
  the idea declares `cloud: aws`.
- `Makefile` contract: `up`, `down`, `verify`, `evidence` — the same shape as
  `gpu-inference`.
- Cost tags (`Project=<name>`, `Ephemeral=true`) wired as provider defaults.
- A stage label (`stage: experiment` → `active` → `archived`) as a repository topic and
  a README banner — work in public is labelled honestly; dead ideas are archived, not
  deleted.

**Visibility rule:** public by default. On GitHub Free, private repositories get neither
rulesets nor environment protection rules — no gate #2 — so a private idea is **rejected
by validation** unless the organization is on a plan that provides both (Team). Never
private without guardrails.

## The idea file (`ideas/<name>.md`)

Front matter is the only machine-read part; the body is for you.

```yaml
---
name: spot-price-tracker        # becomes the repo name; [a-z0-9-], unique
visibility: public              # public | private (private: org on Team plan only)
cloud: none                     # none | aws
monthly_cap_usd: 5              # must be <= the account-wide cap
---
```

CI rejects an idea PR whose front matter fails the schema or whose repo name exists.

## GitHub Actions: what is free (checked 2026-10-31)

- **Public repositories:** standard GitHub-hosted runners are free.
- **Private repositories:** a monthly free-minute quota (2,000 on the Free plan per
  third-party guides — confirm on GitHub's billing page), then per-minute; hosted runner
  prices were cut up to 39% on 2026-01-01.
- **Self-hosted runners:** no GitHub fee today; a proposed $0.002/min charge for
  private repos was postponed with no new date.
- **Larger and GPU runners:** always paid; factory does not use them.

## Decisions

1. **Repo creation: a GitHub App, in a dedicated organization** (decided 2026-11-07). A
   fine-grained personal token would need admin over *every* personal repository and live
   for months; the App has only the permissions listed above, mints hour-long tokens, and
   is fenced to the organization. Apps cannot create repositories in personal accounts,
   which is what forces — and justifies — the organization.
2. **Visibility: public by default** (decided 2026-11-07). Private only once the
   organization is on Team (~$4/user/month), so private never means unguarded.
3. **AWS monthly cap: open** — decided in F2 (suggest $30 while credits last).
4. **Languages: Python (stdlib only) for gates; Go for services** (decided 2026-11-07).
   Gate scripts run on hosted runners with no build step and no dependencies to
   compromise. Anything long-running — a `factory` CLI, the operator agent — is Go.
   Bash only as glue between steps, never for logic.

## Next: fully automatic, safe by construction

First end-to-end run (2026-11-09): an idea typed in the Claude app became factory PR
#5, was merged on a phone, and `ideafactory-labs/sky-hoppers` was created with every
guardrail. Building still needs a manual session. The target loop is: **say the idea →
merge → play the preview → merge.**

| Step | What happens automatically | Phase |
|---|---|---|
| Build starts on merge | Repo creation opens a "build the smallest useful version" issue and labels it `agent:build`; the project's `agent.yml` runs the Claude GitHub Action, which builds and opens a PR. **Built** (see below) | F1.2 |
| Agent fixes its own red CI | A failed check on an agent PR re-invokes the agent, a bounded number of times | F1.3 |
| Preview + evidence on every PR | Playwright screenshot/short video and a playable preview link posted on the PR | F1.4 |
| One status page | Every idea: stage, latest PR, preview, spend | F1.5 |
| Guardrail reconciler | Hourly: every repo in the org has its guardrails, or is archived and reported — whoever created it | F1.6 |

### F1.2 as built

- **Start.** `create_project.sh` makes an `agent` environment (deployable from `main` only),
  copies `CLAUDE_CODE_OAUTH_TOKEN` into it, opens the build issue, and adds the `agent:build`
  label last; the label is what starts the run. Any failure here warns and leaves a fully
  guarded repo with the issue open, so the build can be started by hand.
- **Gate (S7).** A project's `agent.yml` first runs `.factory/agent_gate.py`: only the owner
  and the factory bot named in `.factory/agent.json` can start it, and only by the label, an
  `@claude` comment (on a pull request only if the agent or the owner wrote it, because the
  agent runs that pull request's code), or a manual run. Event text reaches it through environment variables,
  never a shell.
- **Run (S2, S3, S6).** The Claude GitHub Action, on the owner's Claude plan, pushes as the
  Claude GitHub App, which the `only admin merges` ruleset keeps from merging. One run per
  repository at a time, 30 minutes and 60 turns at most, an explicit tool allowlist with
  `gh pr merge`, `gh api`, `gh secret` and force pushes denied.
- **Limit.** The Claude GitHub App cannot change files under `.github/workflows`, so the agent
  writes any workflow it needs to `proposed-workflows/` and says so in its PR; the owner moves
  it. A **builder** App with workflow write (below) would remove that step.
- **Existing projects** (created before F1.2) get the same by a PR that adds `agent.yml`,
  `.factory/agent_gate.py` and `.factory/agent.json`, plus the `agent` environment by hand.

### Safety rules for automation

Threat model: nobody outside can drive the factory App (its key is usable only by
workflows on `main`, which only the owner can change). The realistic risks are a bug, a
confused agent, or injected text steering an agent. Each rule below holds against those.

| # | Rule | Enforced by | Verified by |
|---|---|---|---|
| S1 | No dollar is spent without the owner's approval | cloud credentials exist only via OIDC into the `live` environment (owner is required reviewer); no keys anywhere | TLA+ over every actor → credential path; IAM Access Analyzer on the boundary (F2) |
| S2 | Only the owner merges to `main` — except, in a `merge: auto` project, a pull request that passed every rule in "Merge modes" | `main` + `only admin merges` rulesets; the build agent authenticates as its own App, not as the owner; the merger runs from `factory`, checks the changed paths itself, and its App is on the bypass list only while the project is in auto mode | `tests/test_automerge.py`: a pull request touching `.github/`, from a stranger or a fork, or with a red check is left for the owner; a project with a secrets environment is skipped. Empirical, on every template change: an agent attempts to merge its own PR and must be refused |
| S3 | No secret is reachable by unmerged code | agent credentials live in an `agent` environment restricted to `main` — never org- or repo-wide secrets; policy lint rejects workflows reading secrets outside an environment | lint + reconciler audit |
| S4 | No project is ever unguarded | all-or-nothing creation; reconciler archives any unguarded repo, including ones created outside the factory | failure-injection tests; TLA+ of creation + reconciler |
| S5 | Nothing is deleted | factory code archives, never deletes (lint bans delete calls); org setting: members cannot delete repositories; 90-day owner restore as the net | lint; reconciler reports any repo count drop |
| S6 | Agent effort is bounded | per-run turn and time limits, one agent run per repo at a time, plan usage limits with paid overage off | workflow lint on limits |
| S7 | Only the owner and the factory bot can start an agent | trigger filters on actor; forks and strangers' comments ignored | empirical: a comment from another account must not start a run |

**Least privilege, staged.** GitHub's "Administration: write" also allows deleting
repositories; there is no write-without-delete. Today S5 covers that in code and org
settings. Once building is automatic, the factory App splits in two: a **creator**
(administration, used only during repository creation) and a **builder** (contents and
pull requests only, for everything after) — each job holding only what it needs.

**Formal verification gates F2.** No AWS automation ships until S1, S4 and the F2
boundary rules are model-checked or proved.

## Next: a toolkit, and fewer merges (proposed 2026-12-22)

**What changes for the owner.** Today each idea re-invents the same plumbing, and every
agent PR waits for a merge.

| | Today | With this phase |
|---|---|---|
| Writing an idea | describe the workflows, the storage and the credentials by hand (`bookmark-digest` spends half its length on this) | name the parts: "every 6h, `llm`, `notify`, `publish`" |
| After the idea merges | open a session per project and ask it to build | the build starts by itself (F1.2) from parts that already work |
| Each PR, the agent's or your sessions' | you merge it | merges itself when the checks pass; you merge only changes to workflows and guardrails |
| What you touch | idea merge, every PR, every spend approval | idea merge, the result link, every spend approval |
| Security review per project | each idea argues its own credential split | argued once, in the toolkit; projects inherit it |

It does **not** give an always-on server, request/response APIs on Actions, or free GPU
on Actions. Those stay on the cost ladder below.

### The toolkit (F1.7)

Parts are shipped in `template/` as reusable workflows and stdlib-Python scripts, so
every new repository has them from its first commit. An idea names the parts it needs;
creation wires only those.

**Built 2026-12-25 — lifted from the two built projects, shipped to every new one.**
A project uses them by writing Makefile targets and files, never a workflow, which also
removes the hand-off the build agent needed for workflow files. The table a session
works from is in `CLAUDE.md`.

| Part | What it gives a project | Lifted from | Lives in |
|---|---|---|---|
| `llm` | Claude on the owner's subscription: reads and edits `work/` only, no shell, no web, no project code in the job; must write `work/result.json` | `bookmark-digest` `digest.yml`, job `think` | `template/.github/workflows/pipeline.yml`, job `think` |
| `notify` | an email to the owner with no mail service: `work/notify.md` becomes an issue, the previous one is closed | `bookmark-digest` `bd/render.py`, `ticker-radar` `digest.yml` | `scripts/toolkit.py notify` |
| `publish` | a `data` target runs before each deploy; `toolkit.json` sets a redeploy schedule | `ticker-radar` `pages.yml` | `template/.github/workflows/pages.yml` |
| `preflight` | fail fast, by name, when an environment's secrets are missing | `bookmark-digest` `digest.yml` | `scripts/toolkit.py preflight` |
| `policy` | workflow lint | already copied into every project | `.factory/check_workflows.py` |

`pipeline.yml` (`collect` → `think` → `publish`) is the one new shape: `collect` and
`publish` are the project's Makefile targets, with no secret; `think` holds only the
Claude token and runs none of the project's code, so the auto-merge rule about secrets
still holds. Schedules are hourly crons gated by `toolkit.json`, because a project
cannot edit a cron line.

Unit-tested and lint-clean, but **not yet run by any project**; existing projects keep
their own workflows.

**Not built until a project needs it** — no project uses these yet, so they are designs,
not deliverables:

| Part | What it would give | Built on | Known limit |
|---|---|---|---|
| `store` | small JSON state kept between runs | today each project improvises: `bookmark-digest` keeps encrypted state in the Actions cache, `ticker-radar` re-reads its last published page. A `data` branch if a third pattern appears | about 1 GB a repository; one writer at a time |
| `blob` | large files: audio, datasets, model outputs | Releases | about 2 GB a file |
| `queue` | work handed between runs as files | files on the `data` branch | GitHub API rate limits |
| `inbox` | input from the phone without a server | an issue form; `issues` event filtered to the owner (S7) | needs a GitHub login — owner-only by design |

Scheduling needs no part: `schedule` and `workflow_dispatch` are one line each. Known
limits: 6 h a run; schedules run late under load; a schedule stops after 60 days without
repository activity.

Rules the toolkit keeps so projects don't have to:

- **One credential per job.** A job that reads the web holds no AI token; the `llm` job
  holds only the AI token; the job that writes holds only `GITHUB_TOKEN`. Jobs pass
  files. Text from outside can therefore never run anything or reach a secret.
- **Extract, don't invent.** A part enters the template only after a project has it
  working. The first table is that list; the second waits.
- **Own-project use only.** Parts run a repository's own jobs on its own allowance. No
  part tunnels traffic into a runner or spreads load across accounts. The toolkit is
  published under the repository's license; how it is used is each user's agreement
  with GitHub.

Not on Actions, by design: request-time logic goes to one Cloudflare Worker on the free
tier (holding a token that can only dispatch named workflows); GPU goes to the tiers
below, behind gate #2.

| GPU need | Tier | Cost |
|---|---|---|
| Whisper-size models | the runner's CPU | free |
| Occasional training or batch inference | a Kaggle notebook started from a workflow | free, weekly quota, queued |
| Anything with a deadline | pay-per-second rental (Modal, RunPod, Vast.ai), auto-teardown | per second, gate #2, counted against `monthly_cap_usd` |

### Merge modes (F1.8) — built 2026-12-22

An idea may declare `merge: auto` or `merge: manual`. New ideas get `auto` from the
template; an idea without the key is `manual`, so projects created before this keep the
owner merging everything. `auto` is refused unless `cloud: none`. The key is read from
`main` on every run, so editing it in a merged idea switches the project.

**A project is in auto mode** when its idea says so **and** its only environments are
`github-pages`, `agent`, and `live` while `live` has a required reviewer (a job that
uses it waits for the owner, so no merge reaches it unapproved). Code merged to `main` runs inside the project's workflows,
with whatever secrets those jobs hold; a project with any other environment (for example
`bookmark-digest`'s `x`) therefore stays manual whatever its idea says.

**In an auto project a pull request merges without the owner when all hold:**

1. it targets `main` from a branch of the same repository and is not a draft;
2. it was opened by the build agent or by the owner (the owner's own Claude sessions
   open pull requests as the owner — most pull requests come from there);
3. it does not carry the `hold` label;
4. it changes nothing under `.github/`, `.factory/` or `proposed-workflows/`, and not
   `CLAUDE.md`;
5. the `checks` job passed on its head commit, no other check failed or is still
   running, and no review asks for changes (this is where sentinel blocks).

Anything else waits for the owner, exactly as now.

**How it runs.** `.github/workflows/auto-merge.yml` in `factory` — never in the project,
so project code cannot change what merges it:

| Job | When | Holds | Does |
|---|---|---|---|
| `look` | every 10 minutes | nothing | reads public data; lists the pull requests that qualify |
| `merge` | only when `look` found one | a one-hour App token limited to *Contents: write* | checks every rule again, then merges with the commit it checked (GitHub refuses if the branch moved) |
| `rules` | when an idea changes, and daily | a one-hour App token limited to *Administration: write* | adds the factory App to the project's `only admin merges` bypass list (pull requests only) iff the project is in auto mode; removes it otherwise |

The `main is protected` ruleset has no bypass, so GitHub itself still requires a pull
request and a green `checks` for every merge, the merger's included. One App, with a
token cut down per job, replaces the separate merger App first sketched here: same
least privilege, no second key to guard.

**What auto mode can cost.** An agent's mistake reaches `main` unread. In an auto
project `main` can publish a page and open issues in its own repository, nothing else,
and a revert undoes it. It cannot reach a secret (rule 4 and the environment rule) or
spend (gate #2, and `cloud: none`).

**Not yet proven live.** The rules are unit-tested and the script was run end to end
against a stand-in for GitHub. Two things can only be confirmed on the first real auto
project: that GitHub accepts the App as a pull-request bypass actor for the merge call,
and that this repository's token can read a project's environments. If either fails the
merger reports it and merges nothing.

Gate #1 (the idea merge) and gate #2 (spend) do not change in either mode.

## Beyond pages: real apps to production on a minimum budget

Pages proves the loop; the goal is **real applications** — backends, databases, auth,
payments — taken from idea to production at the lowest possible cost, with guardrails
at every step.

**The production ladder.** Each rung is free or cheapest-first, and a project climbs
only after passing the rung below on the same commit:

| Rung | Where | Cost | Proves |
|---|---|---|---|
| 0 | kind on GitHub-hosted runners: the real app, its real manifests, a real database in a container | $0 | it works end to end |
| 1 | Discovered free tiers (static, serverless, containers, managed databases) | $0 | it runs somewhere real |
| 2 | Cheapest paid capacity that fits (spot, ARM, small providers) | cents–dollars | it runs under real load |
| 3 | AWS / GKE when the project needs them | per approval | production at scale |

**Promotion is a reviewed decision; every spend is a separate approval.** A project
declares its rung (and, for paid rungs, provider and monthly cap) in a file in its repo.
Moving up is a PR that changes it — merged only by the owner. Each paid run then still
waits in the `live` environment for the owner's approval. Two different gates: *may this
project use AWS at all* (merge), and *may this run spend now* (approval).

**Where MFA fits.** An automated run cannot present an AWS MFA code — GitHub's OIDC
login carries no MFA, and adding one would require stored long-lived keys. The equivalent
protection: the organization **requires two-factor authentication** for every member, so
every merge and every approval comes from a 2FA-protected account. The owner's
MFA-protected AWS user remains the break-glass path for direct work in AWS.

**Hosting discovery.** A catalog in this repo lists hosting and service providers —
what is free, its limits, whether a card is required, how credentials work (OIDC
preferred), and how to cap or stop spend — each entry with the date it was last checked.
An idea's proposal picks its rung and provider from the catalog; agents keep the catalog
current as PRs. A provider without a hard spend cap, or that needs long-lived keys, is
marked as such and needs explicit approval.

Three steps, with the human in the middle:

| Step | Who | Output |
|---|---|---|
| Discover | an agent — on a monthly schedule, when an idea fits no onboarded provider, or on request | a catalog PR: limits, card required, credential type, spend cap, setup checklist, date checked. Read-only research; no accounts created |
| Onboard | the owner, once per provider | account created, spend cap set, keyless login connected, following the entry's checklist — then a factory deploy workflow for that provider |
| Choose | the factory | each idea's proposal picks only from onboarded providers, or states that it needs one |

No account, card or credential ever appears without the owner creating it.

**Manual steps are part of the safety.** Some setup will always be human — creating a
provider account, linking a card, verifying a domain, turning on live payments. These
are deliberate gates, recorded per provider, done once. Payments stay in test mode until
a **launch gate**: domain, privacy policy, monitoring, budget alarms, and live payments,
each approved by the owner.

**Fail with learnings.** GitHub Actions plus GitHub Apps is the current bet, not a
commitment. If it hits a wall — runner limits, permission gaps, a security property it
cannot hold — record what broke and why in `docs/learnings.md`, and change the
implementation. The invariants above outlive any one implementation of them.

## Verification: formal where it must never break, empirical everywhere

- **Empirical** (every PR): unit tests, workflow policy, actionlint, shellcheck, and
  failure-injection tests that prove all-or-nothing creation with a fake `gh`. Each
  check is shown failing on a deliberately broken variant before it is trusted.
- **Formal** (the few invariants that must never break):
  - *A project repository is never reachable without its guardrails* — a TLA+ model of
    `create_project.sh` (every crash point, two merges at once), model-checked by TLC
    on every PR (F1).
  - *No project role can touch IAM, other regions or non-allowlisted instance types* —
    proved with IAM Access Analyzer custom policy checks (automated reasoning) on the
    permissions boundary (F2).
- Each formal check names the code it covers and the commit it was last confirmed
  against, and says what it does not cover. (Approach from pstack's formal-verification
  skills by Lauren Tan.)
