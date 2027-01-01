# ideas/

One file per idea, `ideas/<name>.md`, created from [`_template.md`](_template.md)
(`make idea NAME=<name>`). An idea becomes a repository only when its PR is merged.

**What CI checks** (`make check-idea NAME=<name>` runs the same thing locally):
- front matter: `name`, `visibility`, `cloud`, `monthly_cap_usd`, and optionally
  `merge` (`auto` or `manual`; `auto` only with `cloud: none`); the name is a
  safe repo name that matches the file name and is not taken; private is refused until
  the organization's plan guards private repos; the cap is within the account cap, and
  zero when `cloud: none`;
- body: the five sections — Problem, Smallest useful version, How we'll know it works,
  Cost, Kill criteria — each with something specific in it.

Only the front matter is machine-read. The body is for you and for the agents that build
the project; nothing in it is ever executed.

**The project index.** The README's *What it has built* table lists every idea. An idea
PR adds its row in the same PR with `make index` (the optional `summary:` line in the
front matter is what the table shows), and CI fails the PR if the index is stale.

Merged ideas are history: editing one later never re-creates or changes its repository.
The one exception is `merge`: it is read from `main` every time, so changing it switches
who merges that project's pull requests (see PLAN.md, "Merge modes").
