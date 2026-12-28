"""Refresh assets/practice-{dark,light}.svg with live LeetCode and GitHub numbers.

Standard library only, so it runs in GitHub Actions without fonts or packages.
Glyph outlines live in scripts/glyphs.json (Fraunces and IBM Plex Mono).
LeetCode user: TnsoCxgwti.
GitHub owner: GITHUB_REPOSITORY_OWNER when running in Actions, otherwise abithasuresh21.
If a source cannot be reached, the last known numbers in scripts/leetcode.json are kept.
"""
import datetime
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LEETCODE_USER = "TnsoCxgwti"
GITHUB_USER = os.environ.get("GITHUB_REPOSITORY_OWNER") or "abithasuresh21"
GL = json.load(open(os.path.join(HERE, "glyphs.json")))
STATE = os.path.join(HERE, "leetcode.json")


def fetch_leetcode():
    query = {
        "query": "query($u:String!){matchedUser(username:$u){submitStatsGlobal{acSubmissionNum{difficulty count}} userCalendar{streak totalActiveDays}}}",
        "variables": {"u": LEETCODE_USER},
    }
    req = urllib.request.Request(
        "https://leetcode.com/graphql",
        data=json.dumps(query).encode(),
        headers={
            "Content-Type": "application/json",
            "Referer": "https://leetcode.com",
            "User-Agent": "Mozilla/5.0 (profile-readme-updater)",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    user = data["data"]["matchedUser"]
    counts = {row["difficulty"]: row["count"] for row in user["submitStatsGlobal"]["acSubmissionNum"]}
    cal = user.get("userCalendar") or {}
    return {
        "all": counts["All"],
        "easy": counts["Easy"],
        "medium": counts["Medium"],
        "hard": counts["Hard"],
        "streak": cal.get("streak") or 0,
        "active": cal.get("totalActiveDays") or 0,
    }


def fetch_github():
    req = urllib.request.Request(
        "https://api.github.com/users/" + GITHUB_USER,
        headers={"User-Agent": "profile-readme-updater", "Accept": "application/vnd.github+json"},
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    return int(data["public_repos"])


def text(font, s, size, x, y, fill, anchor="start", track=0.0):
    face = GL[font]
    scale = size / face["upem"]
    width = sum(face["glyphs"][ch][0] * scale for ch in s) + track * max(len(s) - 1, 0)
    if anchor == "end":
        x -= width
    elif anchor == "middle":
        x -= width / 2
    parts = []
    cx = 0.0
    for ch in s:
        adv, d = face["glyphs"][ch]
        if d:
            parts.append('<path transform="translate(%.1f 0)" d="%s"/>' % (cx / scale, d))
        cx += adv * scale + track
    return '<g fill="%s" transform="translate(%.2f %.2f) scale(%.6f %.6f)">%s</g>' % (
        fill, x, y, scale, -scale, "".join(parts)
    )


def render(theme, stats):
    colors = json.load(open(os.path.join(HERE, "theme-%s.json" % theme)))
    template = open(os.path.join(HERE, "practice-%s.template.svg" % theme)).read()
    total = "{:,}".format(stats["all"])
    bar = []
    x = 42.0
    width = 420.0
    for key, token in (("hard", "ver"), ("medium", "saf"), ("easy", "teal")):
        piece = max(width * stats[key] / max(stats["all"], 1), 6 if stats[key] else 0)
        bar.append('<rect x="%.1f" y="214" width="%.1f" height="14" fill="%s"/>' % (x, piece, colors[token]))
        x += piece
    bar_svg = (
        '<g><clipPath id="bc"><rect x="42" y="214" width="420" height="14" rx="7"/></clipPath>'
        '<rect x="42" y="214" width="420" height="14" rx="7" fill="%s"/>'
        '<g clip-path="url(#bc)">%s</g></g>' % (colors["surf2"], "".join(bar))
    )
    counts = "".join(
        text("monoM", str(stats[key]), 20, 42 + i * 146, 304, colors["text"])
        for i, key in enumerate(("hard", "medium", "easy"))
    )
    meta = text(
        "mono",
        "streak %s   active days %s   public repos %s" % (stats["streak"], stats["active"], stats["repos"]),
        12,
        42,
        338,
        colors["dim"],
        track=0.4,
    )
    date = text("mono", "updated %s" % stats["date"], 12, 958, 338, colors["dim"], "end", 1.0)
    label = (
        "LeetCode %s: %s problems solved (%s hard, %s medium, %s easy). "
        "Streak %s, active days %s. GitHub %s: %s public repositories."
        % (
            LEETCODE_USER,
            stats["all"],
            stats["hard"],
            stats["medium"],
            stats["easy"],
            stats["streak"],
            stats["active"],
            GITHUB_USER,
            stats["repos"],
        )
    )
    return (
        template.replace("{{TOTAL}}", text("disp", total, 92, 38, 158, colors["text"], track=-1))
        .replace("{{BAR}}", bar_svg)
        .replace("{{COUNTS}}", counts)
        .replace("{{META}}", meta)
        .replace("{{DATE}}", date)
        .replace("LEETCODE_LABEL", label.replace("&", "&amp;").replace('"', "&quot;"))
    )


def main():
    old = json.load(open(STATE)) if os.path.exists(STATE) else {}
    stats = dict(old)
    changed = False
    try:
        live = fetch_leetcode()
        for key, value in live.items():
            if stats.get(key) != value:
                changed = True
            stats[key] = value
    except Exception as err:
        print("LeetCode fetch failed, keeping last values:", err, file=sys.stderr)
    try:
        repos = fetch_github()
        if stats.get("repos") != repos:
            changed = True
        stats["repos"] = repos
    except Exception as err:
        print("GitHub fetch failed, keeping last values:", err, file=sys.stderr)
    if "all" not in stats:
        raise SystemExit("No cached LeetCode stats and the live fetch failed.")
    if changed or "date" not in stats:
        stats["date"] = datetime.date.today().isoformat()
    json.dump(stats, open(STATE, "w"), indent=1)
    for theme in ("dark", "light"):
        open(os.path.join(ROOT, "assets", "practice-%s.svg" % theme), "w").write(render(theme, stats))
    print("practice card:", stats)


if __name__ == "__main__":
    main()
