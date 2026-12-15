#!/usr/bin/env python3
"""Markdown summary of package changes between two conda `versions.yml` exports.

Usage: diff_versions.py OLD.yml NEW.yml [--label-old X] [--label-new Y]
                        [--spec-old OLD_environment.yml --spec-new NEW_environment.yml]

Default: every package in the two locks (dependencies included).
With --spec-old/--spec-new (release notes for users): only the packages requested in the two specs, as four
tables (added, major updates, minor updates, removed), versions from the locks; the full lock diff follows in a
collapsed section.
"""
import argparse
import re
import sys

LINE = re.compile(r"^  - ([^=\s]+)=([^=\s]+)=(\S+)$")
SPEC_ITEM = re.compile(r"^\s+-\s+[\"']?([A-Za-z0-9_.\-]+)(.*?)[\"']?\s*$")


def load(path):
    pkgs = {}
    with open(path) as f:
        for line in f:
            m = LINE.match(line.rstrip("\n"))
            if m:
                pkgs[m.group(1)] = (m.group(2), m.group(3))
    return pkgs


def load_spec(path):
    """Requested packages from an environment.yml `dependencies:` list: {name: constraint text or ''}."""
    pkgs, in_deps = {}, False
    with open(path) as f:
        for line in f:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line[0].isspace():
                in_deps = line.startswith("dependencies:")
                continue
            if in_deps:
                m = SPEC_ITEM.match(line.split(" #")[0])
                if not m:
                    sys.exit(f"Error: {path}: cannot parse dependency line: {line.rstrip()}")
                pkgs[m.group(1)] = m.group(2).strip()
    return pkgs


def major(v):
    return v.split(".")[0]


def is_calver(v):
    m = major(v)
    return m.isdigit() and int(m) >= 2000


def is_major(a, b):
    # date-versioned packages (e.g. 2025.x -> 2026.x) are not counted as major bumps
    return major(a) != major(b) and not (is_calver(a) and is_calver(b))


def lock_diff(old, new, label_old, label_new, heading="###"):
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    changed = sorted(k for k in set(old) & set(new) if old[k][0] != new[k][0])
    majors = [k for k in changed if is_major(old[k][0], new[k][0])]

    print(f"{heading} {label_old} -> {label_new}\n")
    print(f"{len(old)} -> {len(new)} packages: {len(added)} added, {len(removed)} removed, "
          f"{len(changed)} version changes ({len(majors)} major)\n")
    if majors:
        print("**Major version bumps:** " + ", ".join(
            f"`{k}` {old[k][0]}→{new[k][0]}" for k in majors) + "\n")
    if added:
        print("**Added:** " + ", ".join(f"`{k}` {new[k][0]}" for k in added) + "\n")
    if removed:
        print("**Removed:** " + ", ".join(f"`{k}` {old[k][0]}" for k in removed) + "\n")
    minor = [k for k in changed if k not in majors]
    if minor:
        print("<details><summary>Other version changes</summary>\n")
        for k in minor:
            print(f"- `{k}` {old[k][0]} → {new[k][0]}")
        print("\n</details>\n")


def table(title, rows, header):
    print(f"### {title} ({len(rows)})\n")
    if not rows:
        print("None.\n")
        return
    print("| " + " | ".join(header) + " |")
    print("|" + "---|" * len(header))
    for r in rows:
        print("| " + " | ".join(r) + " |")
    print()


def update_note(a, b):
    """What a reader might otherwise miss about an old -> new version change."""
    key = lambda v: [int(x) if x.isdigit() else x for x in re.split(r"[._\-]", v)]
    try:
        if key(b) < key(a):
            return "downgrade"
    except TypeError:
        pass
    if major(a) == "0" or major(b) == "0":
        return "pre-1.0: minor versions may break"
    return ""


def release_notes(old, new, spec_old, spec_new, lo, ln):
    ver = lambda pkgs, k: pkgs[k][0] if k in pkgs else "not in lock"
    cons = spec_new
    spec_old, spec_new = set(spec_old), set(spec_new)
    added = sorted(spec_new - spec_old)
    removed = sorted(spec_old - spec_new)
    both = sorted(k for k in spec_old & spec_new if k in old and k in new and old[k][0] != new[k][0])
    majors = [k for k in both if is_major(old[k][0], new[k][0])]
    minors = [k for k in both if k not in majors]
    unchanged = len(spec_old & spec_new) - len(both)

    print(f"## {lo} -> {ln}: requested packages\n")
    print(f"Python {ver(old, 'python')} → {ver(new, 'python')}. {len(spec_new)} requested packages: "
          f"{len(added)} added, {len(majors)} major updates, {len(minors)} minor updates, {len(removed)} removed, "
          f"{unchanged} unchanged. Dependencies are in the full list at the end.\n")

    def note_added(k):     # requested now, but it may already have come in as a dependency
        notes = [f"pinned `{cons[k]}`"] if cons[k] and not cons[k].startswith("[") else []
        if k in old:
            notes.append(f"was a dependency ({old[k][0]})")
        return "; ".join(notes)

    def note_removed(k):   # no longer requested, but it may still come in as a dependency
        return f"still installed as a dependency ({new[k][0]})" if k in new else ""

    table("Added", [[f"`{k}`", ver(new, k), note_added(k)] for k in added], ["Package", ln, "Note"])
    table("Major updates", [[f"`{k}`", old[k][0], new[k][0], update_note(old[k][0], new[k][0])]
                            for k in majors], ["Package", lo, ln, "Note"])
    table("Minor updates", [[f"`{k}`", old[k][0], new[k][0], update_note(old[k][0], new[k][0])]
                            for k in minors], ["Package", lo, ln, "Note"])
    table("Removed", [[f"`{k}`", ver(old, k), note_removed(k)] for k in removed], ["Package", lo, "Note"])

    print("<details><summary>All packages, dependencies included</summary>\n")
    lock_diff(old, new, lo, ln, heading="####")
    print("</details>")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--label-old", default="old")
    p.add_argument("--label-new", default="new")
    p.add_argument("--spec-old", help="old environment.yml: limit to requested packages (needs --spec-new)")
    p.add_argument("--spec-new", help="new environment.yml")
    a = p.parse_args()
    if bool(a.spec_old) != bool(a.spec_new):
        p.error("--spec-old and --spec-new go together")
    old, new = load(a.old), load(a.new)
    if a.spec_old:
        release_notes(old, new, load_spec(a.spec_old), load_spec(a.spec_new), a.label_old, a.label_new)
    else:
        lock_diff(old, new, a.label_old, a.label_new)


if __name__ == "__main__":
    main()
