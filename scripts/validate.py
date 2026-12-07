#!/usr/bin/env python3
"""Validate skills (Agent Skills spec) and OKF v0.3 frontmatter. Requires PyYAML.

The OKF bundle root is skills/ (its index.md declares okf_version). Repo-level docs such as
AGENTS.md also carry OKF frontmatter by house rule; README.md stays clean for GitHub.
ERROR = breaks the spec or a house rule. WARN = review it (stale, unreviewed, broken link, ...).
"""
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.parse

import yaml

OKF_VERSION = "0.3"
ROOT = pathlib.Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "skills"
RESERVED = {"index.md", "log.md"}
NO_FRONTMATTER = {ROOT / "README.md"}  # kept clean so GitHub renders it
STATUSES = {"draft", "stable", "deprecated"}
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# OKF §7: <producer>/<version> for agents and tools, <scheme>:<id> for everything else.
ACTOR_RE = re.compile(r"^(?:[^\s/:]+/\S+|[a-z][a-z0-9+.-]*:\S+)$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$")
LINK_RE = re.compile(r"!?\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
NOW = dt.datetime.now(dt.timezone.utc)
errors, warnings = [], []


# --- YAML: approximate the 1.2 core schema OKF §4 requires --------------------------------------
class Loader(yaml.SafeLoader):
    "Rejects duplicate keys; keeps timestamps as strings; only true/false are booleans (not yes/no/on/off)."

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
            seen.add(key)
        return super().construct_mapping(node, deep)


Loader.yaml_implicit_resolvers = {
    ch: [(tag, rx) for tag, rx in rs if tag not in ("tag:yaml.org,2002:timestamp", "tag:yaml.org,2002:bool")]
    for ch, rs in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
Loader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))


def frontmatter(path, rel):
    "Return (mapping | None | False, body). None: no frontmatter block. False: unusable (error logged)."
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines[0].rstrip("\r") != "---":
        return None, "\n".join(lines)
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r") == "---":
            head, body = "\n".join(lines[1:i]), "\n".join(lines[i + 1:])
            break
    else:
        errors.append(f"{rel}: frontmatter has no closing '---' line")
        return False, ""
    try:
        fm = yaml.load(head, Loader=Loader)
    except yaml.YAMLError as e:
        errors.append(f"{rel}: frontmatter is not valid YAML ({str(e).splitlines()[0]})")
        return False, body
    if fm is None:
        return {}, body
    if not isinstance(fm, dict):
        errors.append(f"{rel}: frontmatter must be a YAML mapping")
        return False, body
    return fm, body


def empty(v):
    "OKF §11.2: null, empty string and empty list are the same as an absent key."
    return v is None or v == "" or v == [] or v == {}


def as_list(v):
    "OKF §11.2: one item counts as a list with one item."
    return [] if empty(v) else v if isinstance(v, list) else [v]


def timestamp(v, rel, key):
    "Parse an OKF §5 timestamp: RFC 3339 date-time with offset, or date only (start of that day, UTC)."
    if empty(v):
        return None
    if isinstance(v, dt.datetime):
        if v.tzinfo is None:
            errors.append(f"{rel}: {key} '{v}' has no UTC offset")
            return None
        return v
    if isinstance(v, dt.date):
        return dt.datetime(v.year, v.month, v.day, tzinfo=dt.timezone.utc)
    s = str(v).strip()
    try:
        if DATE_RE.match(s):
            d = dt.date.fromisoformat(s)
            return dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc)
        if DATETIME_RE.match(s):
            return dt.datetime.fromisoformat(re.sub(r"[Zz]$", "+00:00", s.replace("t", "T")))
    except ValueError:
        pass
    errors.append(f"{rel}: {key} '{s}' is not an RFC 3339 date-time with offset or a YYYY-MM-DD date")
    return None


def actor(v, rel, key, level=errors):
    if not isinstance(v, str) or not ACTOR_RE.match(v):
        level.append(f"{rel}: {key} '{v}' is not an actor (<agent>/<model>, human:<id>, team:<id>, process:<id>)")


def strip_code(text):
    return re.sub(r"```.*?```|~~~.*?~~~|`[^`\n]*`", "", text, flags=re.S)


def resolve(target, md):
    "OKF §6: '/' resolves from the bundle root, anything else from the file's directory. None = external."
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
        return None
    path = urllib.parse.unquote(target.split("#", 1)[0].split("?", 1)[0])
    if not path:
        return None
    base = (BUNDLE if md.is_relative_to(BUNDLE) else ROOT) if path.startswith("/") else md.parent
    return (base / path.lstrip("/")).resolve()


def check_links(md, rel, body):
    prose = strip_code(body)
    for target in LINK_RE.findall(prose):
        p = resolve(target, md)
        if p is not None and not p.exists():
            warnings.append(f"{rel}: broken link '{target}'")
    if re.search(r"\[\[[^\]]+\]\]", prose):
        warnings.append(f"{rel}: [[wikilinks]] are not links in OKF; use [text](path)")


def check_bundle_index(md, rel, fm):
    "OKF §8.1: only the bundle-root index.md may carry frontmatter (bundle metadata)."
    if fm is None or "okf_version" not in fm:
        warnings.append(f"{rel}: bundle-root index.md should declare okf_version: \"{OKF_VERSION}\"")
        return
    v = fm["okf_version"]
    if not isinstance(v, str):
        errors.append(f"{rel}: okf_version must be a quoted string, e.g. \"{OKF_VERSION}\"")
    elif v != OKF_VERSION:
        warnings.append(f"{rel}: okf_version is \"{v}\"; this validator checks OKF {OKF_VERSION}")
    for key in ("title", "description", "license"):
        if empty(fm.get(key)):
            warnings.append(f"{rel}: bundle metadata has no '{key}'")


def check_log(rel, body):
    "OKF §9: date headings are YYYY-MM-DD, newest first."
    dates = []
    for h in re.findall(r"^##\s+(.+?)\s*$", strip_code(body), flags=re.M):
        if not DATE_RE.match(h):
            errors.append(f"{rel}: log heading '## {h}' must be YYYY-MM-DD")
        else:
            dates.append(h)
    if dates != sorted(dates, reverse=True):
        warnings.append(f"{rel}: log dates are not newest first")


def check_concept(md, rel, fm, body):
    if empty(fm.get("type")):
        errors.append(f"{rel}: OKF requires non-empty 'type'")

    if md.name == "SKILL.md":
        name, desc = fm.get("name", ""), fm.get("description", "")
        if name != md.parent.name:
            errors.append(f"{rel}: name '{name}' must match directory '{md.parent.name}'")
        if not NAME_RE.match(str(name or "")) or len(str(name)) > 64:
            errors.append(f"{rel}: invalid skill name '{name}'")
        if not desc or len(str(desc)) > 1024:
            errors.append(f"{rel}: description missing or > 1024 chars")
        lines = body.count("\n")
        if lines > 500:
            warnings.append(f"{rel}: body is {lines} lines; move detail to references/")

    # Trust: generated + verified (OKF §5.2–5.3, §7)
    gen, gen_at = fm.get("generated"), None
    if empty(gen):
        warnings.append(f"{rel}: no generated: {{ by, at }} (house rule: record who wrote it and when)")
    else:
        if not isinstance(gen, dict) or empty(gen.get("by")):
            errors.append(f"{rel}: generated.by is required when generated is present")
        else:
            actor(gen["by"], rel, "generated.by")
            gen_at = timestamp(gen.get("at"), rel, "generated.at")
    current = []
    for i, ev in enumerate(as_list(fm.get("verified"))):
        if not isinstance(ev, dict) or empty(ev.get("by")) or empty(ev.get("at")):
            errors.append(f"{rel}: verified[{i}] needs both 'by' and 'at' (a plain name is not a verification)")
            continue
        actor(ev["by"], rel, f"verified[{i}].by")
        at = timestamp(ev["at"], rel, f"verified[{i}].at")
        if at is not None and (gen_at is None or at >= gen_at):
            current.append(str(ev["by"]))
    human_reviewed = any(b.startswith("human:") for b in current)

    # Lifecycle: status, superseded_by, stale_after (OKF §5.4–5.5)
    status = fm.get("status")
    status = "stable" if empty(status) else status
    if status not in STATUSES:
        errors.append(f"{rel}: status '{status}' is not one of {sorted(STATUSES)} (consumers treat it as not stable)")
    if status == "stable" and not human_reviewed:
        why = "no human: verification" if not as_list(fm.get("verified")) else \
              "no human: verification on or after generated.at (content changed since review)"
        warnings.append(f"{rel}: status stable but {why}; set status: draft or get a human review")
    sup = fm.get("superseded_by")
    if not empty(sup):
        if status != "deprecated":
            warnings.append(f"{rel}: superseded_by only has meaning with status: deprecated")
        p = resolve(str(sup), md)
        if p is not None and not p.exists():
            errors.append(f"{rel}: superseded_by '{sup}' does not exist")
    if "stale_after" in fm and not empty(fm["stale_after"]):
        n = len(errors)
        stale = timestamp(fm["stale_after"], rel, "stale_after")
        if stale is None and len(errors) > n:
            errors[-1] += " — a malformed stale_after is never fresh"
        elif stale is not None and stale <= NOW:
            warnings.append(f"{rel}: stale since {stale.isoformat()} — re-check sources")

    # Provenance: sources (OKF §5.1)
    def usage_window(uw, key):
        if isinstance(uw, dict):
            timestamp(uw.get("from"), rel, f"{key}.from")
            timestamp(uw.get("to"), rel, f"{key}.to")
        elif not empty(uw):
            errors.append(f"{rel}: {key} must be a {{ from, to }} mapping")

    ids = set()
    usage_window(fm.get("usage_window"), "usage_window")
    for i, s in enumerate(as_list(fm.get("sources"))):
        if not isinstance(s, dict) or empty(s.get("resource")):
            errors.append(f"{rel}: sources[{i}] missing resource")
            continue
        if not empty(s.get("id")):
            if s["id"] in ids:
                errors.append(f"{rel}: duplicate sources id '{s['id']}'")
            ids.add(s["id"])
        if not empty(s.get("author")):
            actor(s["author"], rel, f"sources[{i}].author", warnings)
        timestamp(s.get("last_modified"), rel, f"sources[{i}].last_modified")
        usage_window(s.get("usage_window"), f"sources[{i}].usage_window")
    for ref in set(re.findall(r"\[\^([\w-]+)\]", strip_code(body))):
        if ref not in ids:
            errors.append(f"{rel}: footnote [^{ref}] has no matching sources[].id")


for md in sorted(ROOT.rglob("*.md")):
    rel = md.relative_to(ROOT)
    if any(p.startswith(".") for p in rel.parts):
        continue  # OKF §3.2: dot-paths are not part of the bundle
    if md.is_symlink() and not md.resolve().is_relative_to(ROOT):
        warnings.append(f"{rel}: symlink leaves the repo; consumers will not follow it")
        continue
    fm, body = frontmatter(md, rel)
    if fm is False:
        continue
    in_bundle = md.is_relative_to(BUNDLE)
    check_links(md, rel, body)

    if md in NO_FRONTMATTER:
        if fm is not None:
            warnings.append(f"{rel}: kept frontmatter-free so GitHub renders it cleanly")
        continue
    if in_bundle and md.name in RESERVED:
        if md == BUNDLE / "index.md":
            check_bundle_index(md, rel, fm)
        elif fm is not None:
            errors.append(f"{rel}: {md.name} must not have frontmatter (OKF §8–9)")
        if md.name == "log.md":
            check_log(rel, body)
        continue
    if fm is None:
        errors.append(f"{rel}: missing YAML frontmatter (house rule: every .md is an OKF concept)")
        continue
    check_concept(md, rel, fm, body)

for js in (ROOT / ".claude-plugin").glob("*.json"):
    try:
        json.loads(js.read_text())
    except json.JSONDecodeError as e:
        errors.append(f"{js.relative_to(ROOT)}: invalid JSON ({e})")

for w in warnings:
    print(f"WARN  {w}")
for e in errors:
    print(f"ERROR {e}")
print(f"{'FAIL' if errors else 'OK'}: {len(errors)} error(s), {len(warnings)} warning(s) — OKF {OKF_VERSION}")
sys.exit(1 if errors else 0)
