#!/usr/bin/env python3
"""Check every skills/<name>/SKILL.md against the Agent Skills spec and the
stricter rules Claude's skill loaders apply.

  python3 tools/validate_skills.py            # all skills
  python3 tools/validate_skills.py grill      # one or more by name

Errors (exit 1):
  - a skill folder with no SKILL.md, or frontmatter that is missing, unclosed,
    not valid YAML, or not a mapping
  - frontmatter keys outside name, description, license, compatibility,
    metadata, allowed-tools
  - name: missing, not lowercase letters/digits/single hyphens, over 64
    characters, or different from the folder name
  - description: missing, empty, over 1,024 characters, or containing < or >
    (Claude's skill upload rejects angle brackets; the listing escapes them)
  - compatibility over 500 characters; license / allowed-tools not strings;
    metadata not a string-to-string mapping
  - an empty body
  - a bundled file the body points at (references/, scripts/, assets/) that
    doesn't exist
  - invisible or direction-changing Unicode in any text file of the skill,
    which can hide instructions from a human reader (a zero-width joiner
    inside an emoji sequence is allowed)

Warnings: a body over 500 lines (the spec's guidance for SKILL.md).

On GitHub Actions each problem is also printed as an annotation on its line.
Needs PyYAML (`pip install pyyaml`).
"""
import os
import re
import sys
import unicodedata
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("validate_skills.py needs PyYAML: pip install pyyaml")

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"

ALLOWED_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX, DESCRIPTION_MAX, COMPATIBILITY_MAX, BODY_LINES_GUIDE = 64, 1024, 500, 500

# A path into the skill's own bundle, in backticks or a markdown link.
BUNDLED_REF = re.compile(r"(?:`|\]\()((?:references|scripts|assets)/[^`)\s]+)(?:`|\))")
# Zero-width, bidi-control and other invisible characters (Unicode category Cf),
# minus the ones that legitimately appear in text.
ALLOWED_FORMAT_CHARS = {"­"}  # soft hyphen
TEXT_SUFFIXES = {".md", ".py", ".mjs", ".js", ".ts", ".json", ".html", ".yml", ".yaml", ".txt", ".sh"}

IN_ACTIONS = os.environ.get("GITHUB_ACTIONS") == "true"


class Report:
    def __init__(self):
        self.errors = 0
        self.warnings = 0

    def _emit(self, level, path, line, msg):
        rel = path.relative_to(ROOT) if path.is_absolute() else path
        where = f"{rel}:{line}" if line else f"{rel}"
        print(f"{level.upper():7} {where}  {msg}")
        if IN_ACTIONS:
            loc = f"file={rel}" + (f",line={line}" if line else "")
            text = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::{level} {loc}::{text}")

    def error(self, path, msg, line=None):
        self.errors += 1
        self._emit("error", path, line, msg)

    def warning(self, path, msg, line=None):
        self.warnings += 1
        self._emit("warning", path, line, msg)


def split_frontmatter(text):
    """Return (frontmatter_text, body_text, body_first_line) or raise ValueError."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != "---":
        raise ValueError("SKILL.md must start with a '---' frontmatter line")
    for i, line in enumerate(lines[1:], start=1):
        if line.rstrip("\r") == "---":
            return "\n".join(lines[1:i]), "\n".join(lines[i + 1:]), i + 2
    raise ValueError("frontmatter has no closing '---' line")


def line_of(text, needle, offset=0):
    idx = text.find(needle)
    return text.count("\n", 0, idx) + 1 + offset if idx >= 0 else None


def check_frontmatter(rep, skill_md, folder, fm):
    for key in sorted(set(fm) - ALLOWED_KEYS):
        rep.error(skill_md, f"frontmatter key '{key}' isn't allowed (allowed: {', '.join(sorted(ALLOWED_KEYS))})")

    name = fm.get("name")
    if not isinstance(name, str) or not name.strip():
        rep.error(skill_md, "frontmatter 'name' is missing or not a string")
    else:
        if not NAME_RE.match(name):
            rep.error(skill_md, f"name '{name}' must be lowercase letters, digits and single hyphens, "
                                "not starting or ending with a hyphen")
        if len(name) > NAME_MAX:
            rep.error(skill_md, f"name is {len(name)} characters; the limit is {NAME_MAX}")
        if name != folder:
            rep.error(skill_md, f"name '{name}' must match its folder name '{folder}'")

    desc = fm.get("description")
    if not isinstance(desc, str) or not desc.strip():
        rep.error(skill_md, "frontmatter 'description' is missing, empty or not a string")
    else:
        if len(desc) > DESCRIPTION_MAX:
            rep.error(skill_md, f"description is {len(desc)} characters; the limit is {DESCRIPTION_MAX} "
                                f"(trim {len(desc) - DESCRIPTION_MAX})")
        bad = sorted({c for c in desc if c in "<>"})
        if bad:
            rep.error(skill_md, f"description contains {' and '.join(repr(c) for c in bad)}; "
                                "Claude's skill upload rejects angle brackets (write <slug> as {slug} or SLUG)")

    compat = fm.get("compatibility")
    if compat is not None and (not isinstance(compat, str) or len(compat) > COMPATIBILITY_MAX):
        rep.error(skill_md, f"compatibility must be a string of at most {COMPATIBILITY_MAX} characters")
    for key in ("license", "allowed-tools"):
        if key in fm and not isinstance(fm[key], str):
            rep.error(skill_md, f"'{key}' must be a string")
    meta = fm.get("metadata")
    if meta is not None and (not isinstance(meta, dict)
                             or not all(isinstance(k, str) and isinstance(v, str) for k, v in meta.items())):
        rep.error(skill_md, "metadata must map string keys to string values")


def check_body(rep, skill_dir, skill_md, body, first_line):
    if not body.strip():
        rep.error(skill_md, "SKILL.md has no instructions after the frontmatter")
        return
    n = body.count("\n") + 1
    if n > BODY_LINES_GUIDE:
        rep.warning(skill_md, f"body is {n} lines; the spec suggests keeping SKILL.md under {BODY_LINES_GUIDE} "
                              "and moving detail into references/")


def check_bundled_refs(rep, skill_dir, md_file, text):
    for m in BUNDLED_REF.finditer(text):
        ref = m.group(1).split("#", 1)[0].rstrip(".,;:")
        if any(c in ref for c in "<>*{}$") or ref.endswith("/"):
            continue  # a placeholder or a folder mention, not a file
        if not (skill_dir / ref).exists():
            rep.error(md_file, f"points at '{ref}', which isn't in the skill",
                      line=text.count("\n", 0, m.start()) + 1)


def is_emoji_joiner(line, i):
    """A zero-width joiner between two emoji (as in a family emoji) is how emoji are encoded."""
    def emoji(c):
        return unicodedata.category(c) == "So" or 0x1F000 <= ord(c) <= 0x1FAFF
    before = line[i - 1] if i > 0 else ""
    after = line[i + 1] if i + 1 < len(line) else ""
    if before == "️" and i > 1:
        before = line[i - 2]
    return bool(before) and bool(after) and emoji(before) and emoji(after)


def check_hidden_unicode(rep, path):
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        rep.error(path, "isn't valid UTF-8")
        return
    for lineno, line in enumerate(text.split("\n"), start=1):
        hidden = sorted({c for i, c in enumerate(line)
                         if unicodedata.category(c) == "Cf" and c not in ALLOWED_FORMAT_CHARS
                         and not (c == "﻿" and lineno == 1 and i == 0)
                         and not (c == "‍" and is_emoji_joiner(line, i))})
        if hidden:
            names = ", ".join(f"U+{ord(c):04X} {unicodedata.name(c, '?')}" for c in hidden)
            rep.error(path, f"contains invisible or direction-changing characters: {names}", line=lineno)


def check_skill(rep, skill_dir):
    folder = skill_dir.name
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        rep.error(skill_dir, "skill folder has no SKILL.md")
        return
    for f in sorted(skill_dir.rglob("*")):
        if f.is_file() and f.suffix in TEXT_SUFFIXES and "__pycache__" not in f.parts:
            check_hidden_unicode(rep, f)
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    try:
        fm_text, body, first_line = split_frontmatter(text)
    except ValueError as e:
        rep.error(skill_md, str(e), line=1)
        return
    try:
        fm = yaml.safe_load(fm_text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        rep.error(skill_md, f"frontmatter isn't valid YAML: {getattr(e, 'problem', e)}",
                  line=(mark.line + 2) if mark else 2)
        return
    if not isinstance(fm, dict):
        rep.error(skill_md, "frontmatter must be a YAML mapping (key: value lines)", line=2)
        return
    check_frontmatter(rep, skill_md, folder, fm)
    check_body(rep, skill_dir, skill_md, body, first_line)
    for md in sorted(skill_dir.rglob("*.md")):
        check_bundled_refs(rep, skill_dir, md, md.read_text(encoding="utf-8", errors="replace"))


def main(argv):
    if not SKILLS.is_dir():
        sys.exit(f"no skills/ folder at {SKILLS}")
    names = argv[1:]
    dirs = [SKILLS / n for n in names] if names else sorted(p for p in SKILLS.iterdir() if p.is_dir())
    rep = Report()
    for d in dirs:
        if not d.is_dir():
            rep.error(d, "no such skill folder")
            continue
        check_skill(rep, d)
    print(f"\n{len(dirs)} skill(s) checked: {rep.errors} error(s), {rep.warnings} warning(s)")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
