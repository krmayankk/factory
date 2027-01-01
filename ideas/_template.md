---
name: my-idea              # becomes the repo name: 3-40 chars, [a-z0-9-]
visibility: public         # public (private needs the org on Team — see PLAN.md)
cloud: none                # none | aws
monthly_cap_usd: 0         # 0 when cloud: none; never above the account cap
merge: auto                # auto (cloud: none only) | manual — who merges pull requests
summary: One line saying what it is, for the factory's project index
---

## Problem
Who has it, and what goes wrong today. One paragraph.

## Smallest useful version
The least you could build that someone would actually use or learn from.

## How we'll know it works
The runtime check — a command, a page that loads, a number that matches. "It
compiles" does not count.

## Cost
Where it runs (Pages, artifact, serverless free tier, AWS) and the worst-case monthly
spend. The cheapest row that works.

## Kill criteria
What would make us stop and archive it.
