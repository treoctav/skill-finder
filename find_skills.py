#!/usr/bin/env python3
"""Find installed skills that match a task description.

Usage:
    python3 find_skills.py "make a powerpoint deck about Q3 sales" --top 5
    python3 find_skills.py --list            # list every installed skill

Output: JSON list of {name, description, path, score}, best first.
No third-party dependencies.
"""
import argparse
import glob
import json
import math
import os
import re
import sys

HOME = os.path.expanduser("~")

DEFAULT_ROOTS = [
    os.path.join(os.getcwd(), ".claude", "skills"),
    os.path.join(HOME, ".claude", "skills"),
    os.path.join(HOME, ".claude", "plugins"),
    "/mnt/skills",
    os.path.join(HOME, ".codex", "skills"),
    os.path.join(HOME, ".gemini", "skills"),
    os.path.join(HOME, ".agents", "skills"),
]

STOPWORDS = set("""
a an the and or of to for in on with by from as at is are be this that it its
into use used using when you your any all can will should would make create
build do does need want help please me my i we our skill skills task tasks
yang dan di ke dari untuk dengan ini itu buat buatkan bikin saya aku tolong
tentang soal mengenai sebuah satu agar supaya bisa mau ingin
""".split())

# Small synonym map so short or non-English task text still matches.
SYNONYMS = {
    "ppt": "pptx", "powerpoint": "pptx", "slides": "pptx", "deck": "pptx",
    "presentasi": "pptx", "excel": "xlsx", "spreadsheet": "xlsx",
    "sheet": "xlsx", "word": "docx", "dokumen": "docx", "document": "docx",
    "video": "video", "reels": "reels", "tiktok": "tiktok", "gambar": "image",
    "foto": "image", "photo": "image", "picture": "image", "iklan": "ads",
    "ad": "ads", "advertising": "ads", "website": "web", "situs": "web",
    "aplikasi": "app", "application": "app", "caption": "caption",
    "naskah": "script", "skrip": "script", "riset": "research",
    "penelitian": "research", "data": "data", "grafik": "chart",
    "chart": "chart", "graph": "chart", "desain": "design",
}


def tokenize(text):
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    out = []
    for w in words:
        if w in STOPWORDS or len(w) < 2:
            continue
        w = SYNONYMS.get(w, w)
        # crude stemming
        for suf in ("ing", "ers", "er", "es", "s"):
            if len(w) > 4 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


def parse_frontmatter(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read(20000)
    except OSError:
        return None
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    meta = {}
    if m:
        for line in m.group(1).splitlines():
            mm = re.match(r"^(\w[\w-]*):\s*(.*)$", line)
            if mm:
                meta[mm.group(1)] = mm.group(2).strip().strip('"').strip("'")
    name = meta.get("name") or os.path.basename(os.path.dirname(path))
    desc = meta.get("description", "")
    body = text[m.end():] if m else text
    return {"name": name, "description": desc, "path": path, "body": body[:3000]}


def discover(extra_roots):
    roots = list(DEFAULT_ROOTS)
    env = os.environ.get("SKILL_PATHS")
    if env:
        roots += [p for p in env.split(":") if p]
    roots += extra_roots
    seen, skills = set(), []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for p in glob.glob(os.path.join(root, "**", "SKILL.md"), recursive=True):
            real = os.path.realpath(p)
            if real in seen:
                continue
            seen.add(real)
            s = parse_frontmatter(p)
            if s:
                skills.append(s)
    return skills


def rank(task, skills):
    q = tokenize(task)
    if not q or not skills:
        return []
    docs = []
    for s in skills:
        name_tokens = tokenize(s["name"].replace("-", " "))
        desc_tokens = tokenize(s["description"])
        body_tokens = tokenize(s["body"])
        # weight: name x3, description x2, body x1
        docs.append(name_tokens * 3 + desc_tokens * 2 + body_tokens)
    n = len(docs)
    df = {}
    for d in docs:
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    qset = set(q)
    max_possible = sum(math.log(1 + n / df.get(t, 1)) for t in qset) or 1
    results = []
    for s, d in zip(skills, docs):
        counts = {}
        for t in d:
            counts[t] = counts.get(t, 0) + 1
        score = 0.0
        for t in qset:
            if t in counts:
                tf = 1 + math.log(counts[t])
                idf = math.log(1 + n / df[t])
                score += min(tf, 3) / 3 * idf
        relevance = score / max_possible
        # how much of the task is covered by the skill's name + description
        head = set(tokenize(s["name"].replace("-", " ")) + tokenize(s["description"]))
        coverage = len(qset & head) / len(qset)
        name_hit = 0.15 if qset & set(tokenize(s["name"].replace("-", " "))) else 0.0
        final = min(1.0, 0.5 * relevance + 0.5 * coverage + name_hit)
        results.append({
            "name": s["name"],
            "description": s["description"][:300],
            "path": s["path"],
            "score": round(final, 3),
        })
    results.sort(key=lambda r: r["score"], reverse=True)
    unique, seen = [], set()
    for r in results:  # same skill synced in several folders -> keep best
        if r["name"] in seen:
            continue
        seen.add(r["name"])
        unique.append(r)
    return unique


def main():
    ap = argparse.ArgumentParser(description="Find installed skills for a task")
    ap.add_argument("task", nargs="?", default="", help="task description")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--path", action="append", default=[], help="extra skills folder")
    ap.add_argument("--list", action="store_true", help="list all installed skills")
    args = ap.parse_args()

    skills = discover(args.path)
    if args.list or not args.task:
        out = [{"name": s["name"], "description": s["description"][:200],
                "path": s["path"]} for s in skills]
        print(json.dumps({"count": len(out), "skills": out}, indent=2, ensure_ascii=False))
        return
    ranked = rank(args.task, skills)[: args.top]
    best = ranked[0]["score"] if ranked else 0
    verdict = ("strong_match" if best >= 0.35 else
               "possible_match" if best >= 0.15 else "no_local_match")
    print(json.dumps({"task": args.task, "installed": len(skills),
                      "verdict": verdict, "matches": ranked},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
