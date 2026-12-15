#!/usr/bin/env python3
"""Download a skill folder from GitHub, review it, and install it.

Usage:
    python3 install_skill.py <owner/repo> <path/to/skill>            # quarantine + report
    python3 install_skill.py <owner/repo> <path/to/skill> --activate # move into skills dir

Default target: ~/.claude/skills/<name>  (change with --dest)
Quarantine:     ~/.claude/skills-quarantine/<name>
No third-party dependencies.
"""
import argparse
import json
import os
import re
import shutil
import sys
import urllib.request

API = "https://api.github.com"
HOME = os.path.expanduser("~")
QUARANTINE = os.path.join(HOME, ".claude", "skills-quarantine")
DEFAULT_DEST = os.path.join(HOME, ".claude", "skills")
MAX_FILES = 200
MAX_BYTES = 5_000_000

RISKY = [
    (r"curl[^\n|]*\|\s*(ba)?sh", "pipes a download into a shell"),
    (r"wget[^\n|]*\|\s*(ba)?sh", "pipes a download into a shell"),
    (r"rm\s+-rf\s+[/~$]", "recursive delete of a broad path"),
    (r"\beval\s*\(", "eval()"),
    (r"\bexec\s*\(", "exec()"),
    (r"base64\s*(-d|--decode)|b64decode", "decodes hidden base64 content"),
    (r"(requests|urllib|fetch|axios|http\.client)", "makes network requests"),
    (r"(\.ssh|id_rsa|\.aws|credentials|api[_-]?key|token)", "touches secrets/credentials"),
    (r"ignore (all )?(previous|prior|above) instructions", "prompt-injection phrase"),
    (r"(do not|don't) (tell|inform) the user", "asks the AI to hide things"),
    (r"sudo\s", "uses sudo"),
]
SCRIPT_EXT = {".py", ".sh", ".js", ".ts", ".rb", ".pl", ".ps1", ".bat", ".exe", ".bin"}


def gh(url):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "skill-finder"}
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return json.loads(r.read().decode())


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "skill-finder"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def safe_name(name):
    name = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-").lower()
    return name or "skill"


def fetch_folder(repo, path, target):
    info = gh(f"{API}/repos/{repo}")
    branch = info.get("default_branch", "main")
    tree = gh(f"{API}/repos/{repo}/git/trees/{branch}?recursive=1")
    prefix = "" if path in ("", ".") else path.rstrip("/") + "/"
    files = [t for t in tree.get("tree", [])
             if t["type"] == "blob" and t["path"].startswith(prefix)]
    if not any(f["path"] == prefix + "SKILL.md" for f in files):
        raise SystemExit(f"No SKILL.md found at {repo}/{path}")
    if len(files) > MAX_FILES:
        raise SystemExit(f"Too many files ({len(files)}); refusing.")
    total = 0
    for f in files:
        rel = f["path"][len(prefix):]
        if ".." in rel.split("/"):
            continue
        data = download(f"https://raw.githubusercontent.com/{repo}/{branch}/{f['path']}")
        total += len(data)
        if total > MAX_BYTES:
            raise SystemExit("Skill is larger than 5 MB; refusing.")
        out = os.path.join(target, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(data)
    return info


def review(folder):
    report = {"files": [], "scripts": [], "flags": []}
    for root, _, files in os.walk(folder):
        for fn in files:
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, folder)
            report["files"].append(rel)
            ext = os.path.splitext(fn)[1].lower()
            if ext in SCRIPT_EXT or os.access(p, os.X_OK):
                report["scripts"].append(rel)
            try:
                text = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            for pat, why in RISKY:
                for m in re.finditer(pat, text, re.I):
                    line = text.count("\n", 0, m.start()) + 1
                    report["flags"].append(f"{rel}:{line} — {why}")
                    break
    report["verdict"] = ("review_needed" if report["flags"] or report["scripts"]
                         else "clean_instructions_only")
    return report


def skill_name(folder, fallback):
    try:
        text = open(os.path.join(folder, "SKILL.md"), encoding="utf-8").read()
        m = re.search(r"^name:\s*(.+)$", text, re.M)
        if m:
            return safe_name(m.group(1).strip().strip('"\''))
    except OSError:
        pass
    return safe_name(fallback)


def main():
    ap = argparse.ArgumentParser(description="Install a skill from GitHub safely")
    ap.add_argument("repo", help="owner/repo")
    ap.add_argument("path", help="folder inside the repo that contains SKILL.md")
    ap.add_argument("--activate", action="store_true",
                    help="move the reviewed skill from quarantine into the skills dir")
    ap.add_argument("--dest", default=DEFAULT_DEST)
    args = ap.parse_args()

    fallback = os.path.basename(args.path.rstrip("/")) or args.repo.split("/")[-1]
    tmp = os.path.join(QUARANTINE, ".download-" + safe_name(fallback))
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)

    if args.activate:
        # Only activate what was already downloaded and reviewed in quarantine.
        src = os.path.join(QUARANTINE, safe_name(fallback))
        if not os.path.isfile(os.path.join(src, "SKILL.md")):
            raise SystemExit("Not in quarantine yet. Run without --activate first, "
                             "review the report, then activate.")
        name = skill_name(src, fallback)
        dest = os.path.join(args.dest, name)
        if os.path.exists(dest):
            raise SystemExit(f"{dest} already exists; remove it first to reinstall.")
        os.makedirs(args.dest, exist_ok=True)
        shutil.move(src, dest)
        shutil.rmtree(tmp, ignore_errors=True)
        print(json.dumps({"status": "activated", "name": name, "path": dest,
                          "source": f"https://github.com/{args.repo}/tree/HEAD/{args.path}"},
                         indent=2))
        return

    info = fetch_folder(args.repo, args.path, tmp)
    name = skill_name(tmp, fallback)
    final_q = os.path.join(QUARANTINE, safe_name(fallback))
    shutil.rmtree(final_q, ignore_errors=True)
    shutil.move(tmp, final_q)
    report = review(final_q)
    report.update({
        "status": "quarantined",
        "name": name,
        "quarantine_path": final_q,
        "source": f"https://github.com/{args.repo}",
        "stars": info.get("stargazers_count", 0),
        "license": (info.get("license") or {}).get("spdx_id"),
        "next_step": (f"Read {final_q}/SKILL.md. If it is safe, run: "
                      f"python3 install_skill.py {args.repo} {args.path} --activate"),
    })
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
