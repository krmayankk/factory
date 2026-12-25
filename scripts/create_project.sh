#!/usr/bin/env bash
# create_project.sh IDEA_FILE — create one project repository from template/.
#
# Runs only inside .github/workflows/create-project.yml (environment `provision`, branch
# main) with GH_TOKEN = a one-hour GitHub App installation token fenced to $OWNER.
# Optional CLAUDE_CODE_OAUTH_TOKEN (from `provision`) is copied into the new repo's
# `agent` environment so the build agent can start on its own (F1.2).
# Every value used here comes from validated front matter (scripts/idea.py) or from
# repository variables; nothing from the idea body reaches this shell.
set -euo pipefail

idea="$1"
: "${OWNER:?}" "${APPROVER:?}" "${GH_TOKEN:?}" "${FACTORY_REPO:?}" "${APP_SLUG:?}"
root="$(cd "$(dirname "$0")/.." && pwd)"
# Both are rendered into the project's .factory/agent.json; keep them to login charset.
[[ "$APPROVER" =~ ^[A-Za-z0-9-]+$ && "$APP_SLUG" =~ ^[a-z0-9-]+$ ]] ||
  { echo "::error::APPROVER or APP_SLUG has unexpected characters"; exit 1; }

name="$(python3 "$root/scripts/idea.py" field "$idea" name)"
visibility="$(python3 "$root/scripts/idea.py" field "$idea" visibility)"
idea_url="https://github.com/${FACTORY_REPO}/blob/main/ideas/${name}.md"
repo="${OWNER}/${name}"
# GitHub Pages addresses are lowercase.
pages_url="https://$(printf %s "$OWNER" | tr '[:upper:]' '[:lower:]').github.io/${name}/"

# Invariant: a project repository never stays reachable without its guardrails.
# Creation is all-or-nothing — if any step after the repo exists fails, the repo is
# archived (read-only, kept for forensics) before this script exits non-zero.
work="$(mktemp -d)"
created=0
finish() {
  status=$?
  rm -rf "$work"
  if [ "$status" -ne 0 ] && [ "$created" -eq 1 ]; then
    echo "::error::guardrails incomplete for ${repo}; archiving it"
    gh api -X PATCH "repos/${repo}" -F archived=true --silent ||
      echo "::error::ARCHIVE FAILED — ${repo} may be unguarded; archive it by hand"
  fi
  exit "$status"
}
trap finish EXIT

echo "::group::create ${repo} (${visibility})"
# Fails loudly if the repo exists: CI's collision check should have caught that, and the
# factory never adopts a repository it did not create.
gh api -X POST "orgs/${OWNER}/repos" \
  -f name="${name}" -f visibility="${visibility}" \
  -f description="factory project — see ${idea_url}" \
  -F has_wiki=false -F has_projects=false -F delete_branch_on_merge=true \
  -F allow_squash_merge=true -F allow_merge_commit=true -F allow_rebase_merge=false \
  --silent
created=1
echo "::endgroup::"

echo "::group::seed from template/"
cp -R "$root/template/." "$work/"
mkdir -p "$work/.factory"
cp "$root/scripts/check_workflows.py" "$work/.factory/check_workflows.py"
cp "$root/scripts/agent_gate.py" "$work/.factory/agent_gate.py"
cp "$root/scripts/toolkit.py" "$work/.factory/toolkit.py"
# Render *.tmpl. Substituted values are validated names and fixed URLs only.
while IFS= read -r -d '' t; do
  sed -e "s|{{NAME}}|${name}|g" -e "s|{{OWNER}}|${OWNER}|g" \
      -e "s|{{IDEA_URL}}|${idea_url}|g" -e "s|{{FACTORY_REPO}}|${FACTORY_REPO}|g" -e "s|{{PAGES_URL}}|${pages_url}|g" \
      -e "s|{{APPROVER}}|${APPROVER}|g" -e "s|{{APP_SLUG}}|${APP_SLUG}|g" \
      "$t" > "${t%.tmpl}"
  rm "$t"
done < <(find "$work" -name '*.tmpl' -print0)

bot_id="$(gh api "users/${APP_SLUG}%5Bbot%5D" --jq .id)"
auth="$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)"
git -C "$work" init -q -b main
git -C "$work" add -A
git -C "$work" -c user.name="${APP_SLUG}[bot]" \
  -c user.email="${bot_id}+${APP_SLUG}[bot]@users.noreply.github.com" \
  commit -q -m "Seed from factory template (idea: ${idea_url})"
git -C "$work" -c http.extraheader="AUTHORIZATION: basic ${auth}" \
  push -q "https://github.com/${repo}.git" main
echo "::endgroup::"

echo "::group::guardrails"
# Stage label, honestly public.
gh api -X PUT "repos/${repo}/topics" -f 'names[]=factory' -f 'names[]=stage-experiment' --silent
# Secret scanning + push protection: a commit containing a credential is rejected.
gh api -X PATCH "repos/${repo}" --silent --input - <<'JSON'
{"security_and_analysis": {"secret_scanning": {"status": "enabled"},
                           "secret_scanning_push_protection": {"status": "enabled"}}}
JSON
# Gate #2: environment `live` — required reviewer, deployable from main only.
approver_id="$(gh api "users/${APPROVER}" --jq .id)"
gh api -X PUT "repos/${repo}/environments/live" --silent --input - <<JSON
{"wait_timer": 0, "prevent_self_review": false,
 "reviewers": [{"type": "User", "id": ${approver_id}}],
 "deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
JSON
gh api -X POST "repos/${repo}/environments/live/deployment-branch-policies" \
  -f name=main -f type=branch --silent
# Branch protection last, so the seed push above was allowed. Two rulesets: `main`
# binds everyone (PR, green CI, no force-push or deletion); `only admin merges` lets
# only a repository admin update main, and only by merging a PR — agents propose,
# they never merge.
gh api -X POST "repos/${repo}/rulesets" --input "$root/config/ruleset.json" --silent
gh api -X POST "repos/${repo}/rulesets" --input "$root/config/ruleset-only-admin-merges.json" --silent
echo "::endgroup::"

# Pages is a convenience, not a guardrail: failing to enable it warns and continues
# (the repo is fully guarded at this point). Deploys come from template pages.yml.
echo "::group::pages"
if ! gh api -X POST "repos/${repo}/pages" -f build_type=workflow --silent; then
  echo "::warning::could not enable Pages for ${repo} (does the App have Pages: write?)"
fi
# The play link in the repo's About box, so it is one tap from the repo page.
if ! gh api -X PATCH "repos/${repo}" -f homepage="${pages_url}" --silent; then
  echo "::warning::could not set the homepage link for ${repo}"
fi
echo "::endgroup::"

# F1.2: start the build agent. Not a guardrail either: the repo is fully guarded by now,
# so a failure here warns and leaves the build to be started by hand. The Claude token
# goes only into an environment deployable from main (S3), and only once that policy
# is in place; the build issue is labelled last, which is what starts the agent.
echo "::group::build agent"
# Environment `agent`, deployable from main only; the secret goes in only after that.
setup_agent() {
  gh api -X PUT "repos/${repo}/environments/agent" --silent --input - <<'JSON' || return 1
{"deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
JSON
  gh api -X POST "repos/${repo}/environments/agent/deployment-branch-policies" \
    -f name=main -f type=branch --silent || return 1
  printf %s "$CLAUDE_CODE_OAUTH_TOKEN" |
    gh secret set CLAUDE_CODE_OAUTH_TOKEN --env agent --repo "$repo" || return 1
}
agent_ready=0
if [ -z "${CLAUDE_CODE_OAUTH_TOKEN:-}" ]; then
  echo "::warning::no CLAUDE_CODE_OAUTH_TOKEN in the provision environment; build not started"
elif setup_agent; then
  agent_ready=1
else
  echo "::warning::could not set up the agent environment for ${repo} (does the App have Environments and Secrets: write?)"
fi
if gh api -X POST "repos/${repo}/labels" -f name=agent:build -f color=5319e7 \
     -f description="Starts the build agent" --silent &&
   issue="$(gh api -X POST "repos/${repo}/issues" --jq .number \
     -f title="Build the smallest useful version" \
     -f body="Build the **Smallest useful version** from [the idea file](${idea_url}), in small pull requests. If it depends on outside services, start with a probe that proves each one works from a GitHub-hosted runner, as the idea's *How we'll know it works* says. Every PR needs the evidence CLAUDE.md asks for. The owner merges; the agent never does.")"; then
  if [ "$agent_ready" -eq 1 ]; then
    gh api -X POST "repos/${repo}/issues/${issue}/labels" -f 'labels[]=agent:build' --silent ||
      echo "::warning::could not label issue #${issue}; label it agent:build to start the build"
    echo "::notice::build agent starting on ${repo} issue #${issue}"
  else
    echo "::notice::build issue ${repo}#${issue} opened; add the agent secret, then label it agent:build"
  fi
else
  echo "::warning::could not open the build issue for ${repo} (does the App have Issues: write?)"
fi
echo "::endgroup::"

echo "https://github.com/${repo}"
