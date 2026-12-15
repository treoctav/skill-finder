#!/usr/bin/env python3
"""Search public GitHub repositories for skills (folders with a SKILL.md).

Usage:
    python3 search_github.py "pdf form filling" --top 5

Set GITHUB_TOKEN to raise rate limits and enable code search
(code search on GitHub requires a token).
Output: JSON list of candidates {repo, path, name, description, stars, updated, url}.
No third-party dependencies.
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request

API = "https://api.github.com"
TRUSTED_REPOS = ["anthropics/skills"]  # always checked first


def gh(url):
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": "skill-finder"}
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def raw(repo, branch, path):
    url = f"https://raw.githubusercontent.com/{repo}/{branch}/{path}"
    req = urllib.request.Request(url, headers={"User-Agent": "skill-finder"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", errors="ignore")


def frontmatter(text):
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    meta = {}
    if m:
        for line in m.group(1).splitlines():
            mm = re.match(r"^(\w[\w-]*):\s*(.*)$", line)
            if mm:
                meta[mm.group(1)] = mm.group(2).strip().strip('"').strip("'")
    return meta


def skills_in_repo(repo, limit=200):
    """List every SKILL.md in a repo via the git tree API."""
    info = gh(f"{API}/repos/{repo}")
    branch = info.get("default_branch", "main")
    tree = gh(f"{API}/repos/{repo}/git/trees/{branch}?recursive=1")
    paths = [t["path"] for t in tree.get("tree", [])
             if t["path"].endswith("SKILL.md")][:limit]
    return info, branch, paths


def score(text, words):
    t = text.lower()
    return sum(1 for w in words if w in t)


def main():
    ap = argparse.ArgumentParser(description="Search GitHub for skills")
    ap.add_argument("query", help="3-6 keywords")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--repos", type=int, default=8, help="repos to inspect")
    args = ap.parse_args()

    words = [w for w in re.findall(r"[a-z0-9]+", args.query.lower()) if len(w) > 2]
    candidates, errors = [], []

    repos = list(TRUSTED_REPOS)
    try:
        q = urllib.parse.quote(f"{args.query} SKILL.md in:readme,description,name")
        res = gh(f"{API}/search/repositories?q={q}&sort=stars&per_page={args.repos}")
        repos += [r["full_name"] for r in res.get("items", [])]
        q2 = urllib.parse.quote("claude skills SKILL.md")
        res2 = gh(f"{API}/search/repositories?q={q2}&sort=stars&per_page=5")
        repos += [r["full_name"] for r in res2.get("items", [])]
    except Exception as e:  # noqa: BLE001
        errors.append(f"repo search: {e}")

    seen = set()
    for repo in repos:
        if repo in seen:
            continue
        seen.add(repo)
        try:
            info, branch, paths = skills_in_repo(repo)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{repo}: {e}")
            continue
        # cheap pre-filter on path names, then read the best few SKILL.md files
        ranked_paths = sorted(paths, key=lambda p: score(p, words), reverse=True)
        for p in ranked_paths[:6]:
            try:
                meta = frontmatter(raw(repo, branch, p))
            except Exception:  # noqa: BLE001
                continue
            text = f"{meta.get('name', '')} {meta.get('description', '')} {p}"
            s = score(text, words)
            if s == 0:
                continue
            folder = os.path.dirname(p)
            candidates.append({
                "repo": repo,
                "path": folder or ".",
                "name": meta.get("name", os.path.basename(folder) or repo),
                "description": meta.get("description", "")[:300],
                "match": s,
                "stars": info.get("stargazers_count", 0),
                "updated": info.get("pushed_at", ""),
                "trusted": repo in TRUSTED_REPOS,
                "url": f"https://github.com/{repo}/tree/{branch}/{folder}",
            })

    candidates.sort(key=lambda c: (c["match"], c["trusted"], c["stars"]), reverse=True)
    print(json.dumps({"query": args.query, "candidates": candidates[: args.top],
                      "errors": errors}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
