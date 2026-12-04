#!/usr/bin/env python3
"""Run Snyk Agent Scan over skills/ and gate on what skills.sh would mark FAIL.

skills.sh shows Snyk's verdict on every published skill: PASS, WARN (medium
risks) or FAIL (high or critical). This script runs the same scanner and
applies the same split, so a pull request sees the verdict before users do.

  python3 tools/skill_security_scan.py                  # scan skills/ (needs SNYK_TOKEN)
  python3 tools/skill_security_scan.py --from-stdin < scan.json   # re-judge a saved scan

It takes no paths or commands from its arguments: it always runs
`snyk-agent-scan` from PATH over this repo's skills/ folder.

Fails (exit 1) when any skill has:
  - a risk skills.sh rates high or critical, at any score: prompt injection,
    a suspicious download URL, malicious code, a hardcoded secret, insecure
    credential handling, or an unverifiable dependency;
  - any other risk scored 600 or more (the scanner's High band);
  - a scan error, so a scan that didn't run never reads as clean.
Every other risk is a warning: printed, annotated, and listed in the step
summary, without failing the run. Exit 2 means the scan couldn't run at all
(no SNYK_TOKEN, scanner missing, unreadable output).

One scan error is a warning instead: Snyk's free-tier daily usage limit. The
run passes with a NOT SCANNED verdict, a warning annotation and a note in the
step summary, so an exhausted quota doesn't turn every pull request red. The
next push to main, the weekly run or a re-run of the job scans again.

Needs `pip install snyk-agent-scan` (Python 3.10+) and a SNYK_TOKEN from
https://app.snyk.io/account. The scanner sends each skill's files to Snyk's
analysis API.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IN_ACTIONS = os.environ.get("GITHUB_ACTIONS") == "true"

# Risks skills.sh rates high or critical (W007, W008, W012, E004-E006): any score fails.
BLOCKING_RISKS = {
    "prompt_injection_skill_instructions",
    "suspicious_download_url",
    "malicious_code",
    "secret_detection",
    "insecure_credential_handling",
    "unverifiable_dependencies",
}
HIGH_SCORE = 600  # the scanner's High band; Critical is 1000
LABELS = {
    "prompt_injection_skill_instructions": "Prompt injection",
    "suspicious_download_url": "Suspicious download URL",
    "malicious_code": "Malicious code",
    "insecure_credential_handling": "Insecure credential handling",
    "secret_detection": "Hardcoded secret",
    "direct_money_access": "Direct money access",
    "third_party_content_exposure": "Third-party content exposure",
    "unverifiable_dependencies": "Unverifiable dependency",
    "modifying_system_services": "Modifies system services",
    "missing_skill_md": "Missing SKILL.md",
}


def band(score):
    return "critical" if score >= 1000 else "high" if score >= 600 else "medium" if score >= 300 else "low"


def gh_escape(text):
    return str(text).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def rel(path):
    try:
        return str(Path(path).expanduser().resolve().relative_to(ROOT))
    except (ValueError, OSError):
        return str(path)


SCANNER = "snyk-agent-scan"
SKILLS_DIR = ROOT / "skills"
QUOTA_MARKER = "daily usage limit reached"
QUOTA_NOTE = ("Snyk's daily usage limit was reached, so these skills weren't scanned. Re-run this job "
              "after the limit resets; the next push to main and the weekly run scan again.")


def is_quota(message):
    return QUOTA_MARKER in str(message).lower()


def run_scan():
    exe = shutil.which(SCANNER)
    if not exe:
        print(f"error: '{SCANNER}' not found; pip install snyk-agent-scan", file=sys.stderr)
        sys.exit(2)
    # Without --ci the scanner never starts MCP servers and always exits 0 after a
    # scan, so the verdict below comes from the JSON alone.
    proc = subprocess.run([exe, "scan", "--json", str(SKILLS_DIR)], capture_output=True, text=True, timeout=1800)
    if proc.stderr.strip():
        print(proc.stderr.strip(), file=sys.stderr)
    if not proc.stdout.strip() and is_quota(proc.stderr):
        return None  # quota spent before any result: judged as NOT SCANNED, not as an error
    if proc.returncode != 0 or not proc.stdout.strip():
        print(f"error: the scanner exited {proc.returncode} without a result "
              "(an invalid or expired SNYK_TOKEN is the usual cause)", file=sys.stderr)
        sys.exit(2)
    return proc.stdout


def judge(data):
    """Return (rows, failures, warnings, errors, skipped) from the scanner's JSON.

    skipped holds what Snyk's daily usage limit kept from being scanned.
    """
    rows, failures, warnings, errors, skipped = [], [], [], [], []
    paths = data.get("scan_path_responses")
    if not isinstance(paths, list):
        raise ValueError("no scan_path_responses in the scanner output")
    for path in paths:
        if path.get("error") and path["error"].get("is_failure", True):
            msg = path["error"].get("message") or "scan failed"
            (skipped if is_quota(msg) else errors).append((rel(path.get("path", "?")), None, msg))
        for skill in path.get("skill_risks", []):
            name = skill.get("name", "?")
            skill_md = ROOT / "skills" / name / "SKILL.md"
            failed = bool(skill.get("error")) and skill["error"].get("is_failure", True)
            quota = failed and is_quota(skill["error"].get("message"))
            if failed:
                msg = f"{name}: {skill['error'].get('message') or 'scan failed'}"
                (skipped if quota else errors).append((rel(skill_md), None, msg))
            risks = {k: v for k, v in (skill.get("risk_indexes") or {}).items() if v}
            if not risks:
                result = "not scanned" if quota else "ERROR" if failed else "pass"
                rows.append((name, result, "", "", rel(skill_md) if failed else ""))
            for risk, info in sorted(risks.items()):
                if not info:
                    continue
                score = int(info.get("score", 0))
                blocking = risk in BLOCKING_RISKS or score >= HIGH_SCORE
                locs = info.get("locations") or []
                start = (locs[0] or {}).get("start", {}) if locs else {}
                where = rel(start["path"]) if start.get("path") else rel(skill_md)
                line = start.get("line")
                finding = (where, line, f"{name}: {LABELS.get(risk, risk)} ({band(score)}, score {score}). "
                                        f"{(info.get('evidence') or '').strip()}")
                (failures if blocking else warnings).append(finding)
                rows.append((name, "FAIL" if blocking else "warn", LABELS.get(risk, risk), score,
                             f"{where}:{line}" if line else where))
    return rows, failures, warnings, errors, skipped


def report(rows, failures, warnings, errors, skipped=()):
    for level, items in (("error", errors), ("error", failures), ("warning", warnings), ("warning", skipped)):
        for where, line, msg in items:
            print(f"{level.upper():7} {where}{':' + str(line) if line else ''}  {msg}")
            if IN_ACTIONS:
                loc = f"file={where}" + (f",line={line}" if line else "") if (ROOT / where).is_file() else ""
                print(f"::{level}{' ' + loc if loc else ''}::{gh_escape(msg)}")
    scanned = any(r[1] != "not scanned" for r in rows)
    verdict = ("FAIL" if failures or errors else "NOT SCANNED" if skipped and not scanned
               else "WARN" if warnings or skipped else "PASS")
    print(f"\nSnyk Agent Scan: {verdict} — {len(failures)} blocking, {len(warnings)} warning(s), "
          f"{len(errors)} scan error(s), {len(skipped)} not scanned (daily limit)")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"## Snyk Agent Scan: {verdict}\n\n")
            f.write(f"{len(failures)} blocking, {len(warnings)} warning(s), {len(errors)} scan error(s). "
                    "Blocking = what skills.sh marks FAIL.\n\n")
            if skipped:
                f.write(f"> [!WARNING]\n> {QUOTA_NOTE}\n\n")
            if rows:
                f.write("| Skill | Result | Risk | Score | Where |\n| --- | --- | --- | --- | --- |\n")
                order = {"ERROR": 0, "FAIL": 1, "warn": 2, "not scanned": 3, "pass": 4}
                for r in sorted(rows, key=lambda r: (order.get(r[1], 4), r[0])):
                    f.write("| " + " | ".join(str(c) for c in r) + " |\n")
            for where, _, msg in errors:
                f.write(f"\n- Scan error in `{where}`: {msg}")
            # Snyk's explanation for every finding, blocking first, so a WARN is as
            # readable here as a FAIL without opening the log.
            for title, items in (("Blocking findings", failures), ("Warnings", warnings)):
                if items:
                    f.write(f"\n### {title}\n\n")
                    for where, line, msg in items:
                        loc = f"{where}:{line}" if line else where
                        f.write(f"- `{loc}`: {' '.join(msg.split())}\n")
            f.write("\n")
    return 1 if failures or errors else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--from-stdin", action="store_true",
                    help="judge a saved scanner JSON read from stdin instead of scanning")
    args = ap.parse_args()

    if args.from_stdin:
        raw = sys.stdin.read()
    else:
        if not os.environ.get("SNYK_TOKEN"):
            print("error: SNYK_TOKEN isn't set; get one at https://app.snyk.io/account", file=sys.stderr)
            return 2
        raw = run_scan()
        if raw is None:
            return report([], [], [], [], [("skills", None, "Daily usage limit reached; nothing was scanned.")])
    try:
        data = json.loads(raw)
        return report(*judge(data))
    except (ValueError, AttributeError, TypeError) as e:
        print(f"error: couldn't read the scanner output: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
