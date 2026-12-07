---
type: Agent Instructions
title: AGENTS.md — repository guide
description: Rules for agents adding, editing, or reviewing skills in the dartmouth-skills repo.
tags: [agents, conventions, skills, okf]
generated: { by: claude-cowork/claude-opus-5-5, at: 2026-12-07T09:20:00-05:00 }
verified: { by: human:f003q1r, at: 2026-10-12T17:09:45-04:00 }
stale_after: 2027-03-07T00:00:00Z
status: draft
sources:
  - id: agentskills-spec
    resource: https://agentskills.io/specification
    title: Agent Skills specification
  - id: okf-spec
    resource: https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md
    title: Open Knowledge Format v0.3
---

# Rules (in priority order)

1. **One skill per directory:** `skills/<name>/SKILL.md`. `name` must equal `<name>`: lowercase letters, digits and hyphens, at most 64 characters.[^agentskills-spec]
2. **`description` tells agents when to use the skill.** Say what it does and when to use it, in one line under 1024 characters. It also serves as the OKF description.
3. **Every `.md` needs OKF frontmatter with a `type`.** OKF v0.3 itself lets a `.md` without `type` sit in a bundle as a non-concept; this repo is stricter. The `skills/` directory is the OKF bundle root. The only exceptions are `index.md`, `log.md` and the root `README.md` (kept clean for GitHub).[^okf-spec] Use:
   - `Agent Skill` for `SKILL.md`
   - `Reference` for `references/*.md`
   - `Agent Instructions` for repo docs such as this file

   Only the bundle-root `skills/index.md` has frontmatter (`okf_version: "0.3"`, `title`, `description`, `license`); keep it when regenerating the index. Other `index.md` files and `log.md` have none.
4. **Provenance and trust fields:**
   - `generated: { by: <actor>, at: <timestamp> }`. `by` is required. Actors are `<agent>/<model>` for agents, `human:<netid>` for people, `team:<id>` for groups, `process:<id>` for automation.
   - `generated.at` is the last *meaningful* change. Bump it (and set `status: draft`) when an edit changes what the file says. Do not bump it for formatting, whitespace or link repairs.
   - A verification counts only if its `at` is on or after `generated.at`. So an agent rewrite after a human review makes the file unverified again, automatically. Keep the old `verified` entries as history; do not delete them.
   - Only a human review adds `verified: { by: human:<netid>, at: <timestamp> }` (append to the list if one exists) and sets `status: stable`. Every entry needs both `by` and `at`. `verified` is a mapping or a list of such mappings, never a plain name. Only the `human:` prefix gives the human-reviewed tier; `team:` and `process:` give machine-confirmed.
   - `status` is `draft`, `stable` or `deprecated`. To retire or rename a file, keep it as `status: deprecated` with `superseded_by: <path>` to the replacement.
   - Timestamps are RFC 3339 date-times with an explicit UTC offset (`2026-12-07T09:20:00-05:00`), or `YYYY-MM-DD` dates where only the day matters.
5. **Sources:**
   - Every `sources` entry has an `id` and a `resource`.
   - Cite key claims with footnotes keyed by that `id` (`[^rc-faq]`).
   - Set `last_modified` to the source page's own "last modified" date. Omit it if the page shows none.
   - `author` is an actor too (`team:dartmouth-rcd`, `human:<netid>`).
6. **Freshness:**
   - `stale_after` is an absolute timestamp. Set it no more than 3 months out for content that names models or prices. Otherwise omit it when no review date is known.
   - Stale means "re-check", not "wrong": when a file is past `stale_after`, re-check its sources before trusting it.
7. **Links and custom keys:**
   - Links without a leading `/` resolve from the file's own directory, and also render on GitHub, so prefer them. A leading `/` means the bundle root (`skills/`), which GitHub does not understand.
   - Agent Skills keys (`name`, `license`, `allowed-tools`, ...) are fine as-is. Name any other new key `x-dartmouth-<name>`.
8. **Keep the `SKILL.md` body lean (target under 300 lines, excluding frontmatter).** Move long configs and walkthroughs into `references/` and link to them by relative path.
9. **Public information only.** No internal infrastructure details, secrets, keys, or non-public vendor terms. Skills dealing with internal APIs or data belong in the Dartmouth-only sibling repo https://github.com/dartmouth/dartmouth-internal-skills, not here.
10. **Record every change.** Add an entry to `skills/log.md` (newest first, `## YYYY-MM-DD`). Update `skills/index.md` when adding a skill.

# Validate

```bash
uv run --with pyyaml python3 scripts/validate.py
```

The script needs PyYAML, so `uv run --with pyyaml` avoids installing it globally. It checks the Agent Skills rules and OKF v0.3: frontmatter syntax (YAML 1.2 style, no duplicate keys), actors, timestamps, current verifications, status and `superseded_by`, sources and footnotes, links, and the `index.md`/`log.md` formats. Errors fail the run; warnings (stale, missing `generated`, stable without a current human review, broken link) need a look.

```bash
# alternative if PyYAML is already installed
python3 scripts/validate.py
```

[^agentskills-spec]: Agent Skills specification
[^okf-spec]: Open Knowledge Format v0.3
