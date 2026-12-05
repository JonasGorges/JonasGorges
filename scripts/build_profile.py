#!/usr/bin/env python3
"""Builds the SVG cards in ../assets and the live numbers in ../README.md.

Data comes from the GitHub GraphQL API when GITHUB_TOKEN is set (the daily
workflow does that), otherwise from scripts/data.json. Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import re
import urllib.request
from xml.sax.saxutils import escape as esc

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SCRIPTS = ROOT / "scripts"

# ------------------------------------------------------------------ data
QUERY = """
query($login: String!) {
  user(login: $login) {
    name location
    followers { totalCount }
    contributionsCollection {
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
    repositories(first: 50, ownerAffiliations: OWNER, privacy: PUBLIC, orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes { name description isFork stargazerCount pushedAt primaryLanguage { name } }
    }
  }
}"""


def load_data():
    data = json.loads((SCRIPTS / "data.json").read_text())
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return data
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": data["login"]}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    try:
        u = json.load(urllib.request.urlopen(req, timeout=30))["data"]["user"]
    except Exception as e:  # keep the last snapshot if the API is unavailable
        print("GitHub API unavailable, using data.json:", e)
        return data
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = {d["date"]: d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]}
    data.update(
        name=u["name"] or data["name"],
        location=u["location"] or data["location"],
        followers=u["followers"]["totalCount"],
        total_contributions=cal["totalContributions"],
        today=max(days),
        calendar={k: v for k, v in days.items() if v},
        repos=[
            {
                "name": r["name"],
                "description": r["description"] or "",
                "language": (r["primaryLanguage"] or {}).get("name"),
                "stars": r["stargazerCount"],
                "fork": r["isFork"],
                "pushed": r["pushedAt"][:10],
            }
            for r in u["repositories"]["nodes"]
        ],
    )
    (SCRIPTS / "data.json").write_text(json.dumps(data, indent=2) + "\n")
    return data


def stats(d):
    own = [r for r in d["repos"] if not r["fork"]]
    today = dt.date.fromisoformat(d["today"])
    cal = d["calendar"]
    streak, day = 0, today
    if not cal.get(day.isoformat()):
        day -= dt.timedelta(days=1)
    while cal.get(day.isoformat()):
        streak += 1
        day -= dt.timedelta(days=1)
    return {
        "repos": len(own),
        "stars": sum(r["stars"] for r in d["repos"]),
        "contributions": d["total_contributions"],
        "followers": d["followers"],
        "active_days": len(cal),
        "streak": streak,
    }


# ------------------------------------------------------------------ style
BG, CARD, LINE = "#070b16", "#0a0f1d", "#1c2640"
TEXT, MUTED, DIM = "#e6edf3", "#7d8aa6", "#2a3555"
ACC, ACC2, GLOW = "#6e9bff", "#a9c1ff", "#3b6cff"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono','Liberation Mono',monospace"

BASE_CSS = f"""
  text {{ font-family: {MONO}; }}
  .lbl {{ font-size: 10px; letter-spacing: 3px; fill: {MUTED}; }}
  .ttl {{ font-size: 21px; font-weight: 700; fill: {TEXT}; }}
  .t {{ fill: {TEXT}; }} .m {{ fill: {MUTED}; }} .acc {{ fill: {ACC}; }}
  .fade {{ }}
  @keyframes fade {{ from {{ opacity: 0; transform: translateY(6px); }} to {{ opacity: 1; transform: none; }} }}
  .pulse {{ animation: pulse 2.4s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }}
  @keyframes pulse {{ 50% {{ opacity: .35; transform: scale(.8); }} }}
  @media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; opacity: 1 !important; }} }}
"""


def card(w, h, label, title, body, extra_css="", defs=""):
    head = ""
    if label:
        head = (
            f'<text class="lbl" x="34" y="44">{esc(label.upper())}</text>'
            f'<text class="ttl" x="34" y="78">{esc(title)}</text>'
            f'<line x1="34" x2="{w-34}" y1="104" y2="104" stroke="{DIM}" stroke-dasharray="6 10"/>'
        )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title or label)}">
<defs>
  <pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" fill="none" stroke="#111a30" stroke-width="1"/></pattern>
  <radialGradient id="halo"><stop offset="0" stop-color="{GLOW}" stop-opacity=".35"/><stop offset="1" stop-color="{GLOW}" stop-opacity="0"/></radialGradient>
  <clipPath id="frame"><rect width="{w}" height="{h}" rx="20"/></clipPath>
  {defs}
</defs>
<style>{BASE_CSS}{extra_css}</style>
<g clip-path="url(#frame)">
  <rect width="{w}" height="{h}" fill="{CARD}"/>
  <rect width="{w}" height="{h}" fill="url(#grid)" opacity=".6"/>
  {head}
  {body}
</g>
<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="20" fill="none" stroke="{LINE}"/>
</svg>
"""


def save(name, svg):
    (ASSETS / name).write_text(svg)


# ------------------------------------------------------------------ hero
def hero(d, s):
    st = json.loads((SCRIPTS / "hero_static.json").read_text())
    W, H = 1000, 560
    X0 = 64
    # wordmark: dotted face over an extruded body
    wm = (
        f'<path id="w1" d="{st["line1"]}" transform="translate({X0} 196)"/>'
        f'<path id="w2" d="{st["line2"]}" transform="translate({X0} 300)"/>'
    )
    depth = []
    n = 14
    for i in range(n, 0, -1):
        t = (i - 1) / (n - 1)
        c = tuple(round(a + (b - a) * t) for a, b in zip((0x2c, 0x47, 0x9e), (0x0a, 0x10, 0x26)))
        depth.append(
            f'<g transform="translate({i*0.8:.1f} {i*0.95:.1f})" fill="#{c[0]:02x}{c[1]:02x}{c[2]:02x}">'
            '<use href="#w1"/><use href="#w2"/></g>'
        )
    # portrait inside the orbit
    CX, CY, R = 770, 252, 168
    rows = st["portrait"]
    FS, CW, LH = 7.4, 4.44, 8.7
    cols = max(len(r) for r in rows)
    px0 = CX - cols * CW / 2
    py0 = CY - len(rows) * LH / 2 + 18
    ramp = " .'`,:;-~=+!*?%#&$@"
    lines = []
    for i, r in enumerate(rows):
        body = r.strip(" ")
        if not body:
            continue
        if body[0] in "$@&#%?":
            body = "-" + body[1:]
        if body[-1] in "$@&#%?":
            body = body[:-1] + "-"
        lead = len(r) - len(r.lstrip(" "))
        spans, run, lvl = [], "", None
        for ch in body:
            k = 0 if ch == " " else min(5, ramp.index(ch) * 6 // len(ramp))
            if k != lvl and run:
                spans.append(f'<tspan class="p{lvl}">{esc(run)}</tspan>')
                run = ""
            lvl, run = k, run + ch
        spans.append(f'<tspan class="p{lvl}">{esc(run)}</tspan>')
        lines.append(
            f'<text class="pt" style="animation-delay:{0.4+i*0.04:.2f}s" x="{px0+lead*CW:.1f}" y="{py0+i*LH:.1f}" '
            f'textLength="{len(body)*CW:.1f}" lengthAdjust="spacingAndGlyphs">{"".join(spans)}</text>'
        )
    ticks = "".join(
        f'<line x1="{CX}" y1="{CY-R-10}" x2="{CX}" y2="{CY-R-(16 if k%6==0 else 13)}" stroke="{ACC}" '
        f'stroke-opacity="{.8 if k%6==0 else .35}" transform="rotate({k*5} {CX} {CY})"/>'
        for k in range(72)
    )
    statrow = ""
    items = [("Repositories", s["repos"]), ("Stars", s["stars"]), ("Contributions", s["contributions"]), ("Followers", s["followers"])]
    for i, (k, v) in enumerate(items):
        x = X0 + i * 222
        statrow += (
            f'<text class="lbl" x="{x}" y="478">{k.upper()}</text>'
            f'<circle class="pulse" style="animation-delay:{i*.4}s" cx="{x+190}" cy="474" r="3" fill="{ACC}"/>'
            f'<text x="{x}" y="516" font-size="26" font-weight="700" fill="{TEXT}">{v}</text>'
        )
    css = f"""
  .pt {{ font-size: {FS}px; font-weight: 700; white-space: pre; animation: fade .5s ease-out backwards; }}
  .p0 {{ fill: {ACC}; fill-opacity: .25; }} .p1 {{ fill: {ACC}; fill-opacity: .45; }} .p2 {{ fill: {ACC2}; fill-opacity: .6; }}
  .p3 {{ fill: {ACC2}; fill-opacity: .8; }} .p4 {{ fill: #dfe8ff; }} .p5 {{ fill: #ffffff; }}
  .spin {{ animation: spin 40s linear infinite; transform-origin: {CX}px {CY}px; }}
  .spin2 {{ animation: spin 26s linear infinite reverse; transform-origin: {CX}px {CY}px; }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
  .wm {{ animation: fade 1s ease-out both; }}
  .cur {{ animation: blink 1.1s steps(1) infinite; }} @keyframes blink {{ 50% {{ opacity: 0; }} }}
"""
    defs = f"""
  <pattern id="dotfill" width="4.2" height="4.2" patternUnits="userSpaceOnUse"><circle cx="2.1" cy="2.1" r="1.45" fill="#eef3ff"/></pattern>
  <linearGradient id="sheen" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <clipPath id="wmclip"><use href="#w1"/><use href="#w2"/></clipPath>
  <clipPath id="orb"><circle cx="{CX}" cy="{CY}" r="{R-6}"/></clipPath>
  {wm}
"""
    body = f"""
  <rect width="{W}" height="{H}" fill="{BG}" opacity=".55"/>
  <circle cx="{CX}" cy="{CY}" r="{R+60}" fill="url(#halo)" opacity=".6"/>
  <text class="lbl" x="{X0}" y="56">{esc(d["login"].upper())} / LIVING IDENTITY</text>
  <text x="{W-X0}" y="56" text-anchor="end" font-size="11" class="m">@{esc(d["login"].lower())}</text>
  <text class="lbl acc" x="{X0}" y="112" style="fill:{ACC}">HELLO, WORLD. I'M</text>
  <rect class="cur" x="{X0+168}" y="102" width="7" height="12" fill="{ACC}"/>
  <g class="wm">
    {"".join(depth)}
    <g><use href="#w1" fill="#0d1530"/><use href="#w2" fill="#0d1530"/></g>
    <g><use href="#w1" fill="url(#dotfill)"/><use href="#w2" fill="url(#dotfill)"/></g>
    <g fill="none" stroke="#dfe8ff" stroke-opacity=".55" stroke-width=".9"><use href="#w1"/><use href="#w2"/></g>
    <g clip-path="url(#wmclip)"><rect x="-200" y="80" width="120" height="260" fill="url(#sheen)" opacity=".5" transform="skewX(-18)">
      <animate attributeName="x" values="-200;-200;700" keyTimes="0;.6;1" dur="8s" repeatCount="indefinite"/></rect></g>
  </g>
  <text x="{X0}" y="368" font-size="17" font-weight="700" class="t">Robotic Proof of Concept Engineer</text>
  <text x="{X0}" y="394" font-size="12" class="m">{esc(d["location"])}  ·  M.Sc. ITECH, University of Stuttgart</text>

  <circle cx="{CX}" cy="{CY}" r="{R}" fill="#0b1328" fill-opacity=".7" stroke="{ACC}" stroke-opacity=".35"/>
  <g class="spin"><circle cx="{CX}" cy="{CY}" r="{R+22}" fill="none" stroke="{ACC}" stroke-opacity=".55" stroke-width="1.2" stroke-dasharray="140 70 30 70 220 90"/></g>
  <g class="spin2">{ticks}</g>
  <g clip-path="url(#orb)">{"".join(lines)}</g>

  <line x1="{X0}" x2="{W-X0}" y1="440" y2="440" stroke="{LINE}"/>
  {statrow}
  <text x="{W-X0}" y="540" text-anchor="end" font-size="9" class="m">auto-updated daily</text>
"""
    save("hero.svg", card(W, H, None, "Jonas Gorges, Robotic Proof of Concept Engineer", body, css, defs))


# ------------------------------------------------------------------ focus
FOCUS = [
    ("Robot integration", "Commissioning & testing", "on site, in the field"),
    ("Vision & calibration", "Camera + hand-eye", "ChArUco, perception"),
    ("Learning & simulation", "RL for pick-and-place", "PyBullet, KUKA"),
    ("Computational design", "Algorithmic workflows", "architecture, ITECH"),
]


def focus():
    W, H = 1000, 330
    body = ""
    for i, (t, a, b) in enumerate(FOCUS):
        x = 40 + i * 236
        body += f"""
  <g class="fade" style="animation-delay:{.2+i*.15}s">
    <text x="{x}" y="160" font-size="26" class="acc" style="fill:{ACC}">{i+1:02d}</text>
    <line x1="{x}" x2="{x+196}" y1="182" y2="182" stroke="{LINE}"/>
    <rect x="{x}" y="181" width="{60+i*30}" height="2" fill="{ACC}"></rect>
    <text x="{x}" y="216" font-size="14" font-weight="700" class="t">{esc(t)}</text>
    <text x="{x}" y="242" font-size="11" class="m">{esc(a)}</text>
    <text x="{x}" y="260" font-size="11" class="m">{esc(b)}</text>
  </g>"""
    save("focus.svg", card(W, H, "Current focus", "Where the work happens", body))


# ------------------------------------------------------------------ tools
TOOLS = [
    ("Python", "language", 1.0),
    ("OpenCV", "computer vision", 1),
    ("PyBullet", "simulation", 1),
    ("KUKA", "industrial robots", 1),
    ("Rhino / Grasshopper", "computational design", 1),
    ("Git", "workflow", 1),
]


def tools(d):
    W, H = 1000, 330
    langs = {}
    for r in d["repos"]:
        if r["language"] and not r["fork"]:
            langs[r["language"]] = langs.get(r["language"], 0) + 1
    tot = sum(langs.values()) or 1
    body = ""
    for i, (name, kind, lvl) in enumerate(TOOLS):
        col, row = i % 3, i // 3
        x, y = 40 + col * 312, 150 + row * 104
        note = f"{round(100*langs[name]/tot)}% of public code" if name in langs else kind
        body += f"""
  <g class="fade" style="animation-delay:{.15+i*.1}s">
    <rect x="{x}" y="{y-22}" width="18" height="18" rx="5" fill="none" stroke="{ACC}" stroke-opacity=".8"/>
    <circle cx="{x+9}" cy="{y-13}" r="3" fill="{ACC}"/>
    <text x="{x+30}" y="{y-8}" font-size="14" font-weight="700" class="t">{esc(name)}</text>
    <text x="{x+30}" y="{y+12}" font-size="10.5" class="m">{esc(note)}</text>
    <rect x="{x}" y="{y+28}" width="250" height="3" rx="1.5" fill="{DIM}"/>
    <rect x="{x}" y="{y+28}" width="{250*lvl:.0f}" height="3" rx="1.5" fill="{ACC}"></rect>
  </g>"""
    save("tools.svg", card(W, H, "Technology spectrum", "The tools behind the work", body))


# ------------------------------------------------------------------ constellation
def constellation(d):
    W, H = 1000, 400
    repos = d["repos"][:8]
    hub = next((i for i, r in enumerate(repos) if not r["fork"] and r["name"] != d["login"]), 0)
    order = [hub] + [i for i in range(len(repos)) if i != hub]
    pos = {}
    slots = [(430, 220), (160, 190), (720, 170), (850, 300), (230, 320), (640, 330)][: len(order)]
    for idx, slot in zip(order, slots):
        pos[idx] = slot
    links = ""
    x1, y1 = pos[hub]
    for k in order[1:]:
        x2, y2 = pos[k]
        links += f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{ACC}" stroke-opacity=".35" stroke-dasharray="3 6"><animate attributeName="stroke-dashoffset" values="0;-36" dur="3s" repeatCount="indefinite"/></line>'
    nodes = ""
    for i, (x, y) in pos.items():
        r = repos[i]
        big = i == hub
        rad = 46 if big else (28 if not r["fork"] else 20)
        op = 1 if not r["fork"] else .65
        lim = 34 if big else 24
        name = r["name"] if len(r["name"]) <= lim else r["name"][: lim - 1] + "…"
        meta = f'{r["language"] or "Open source"} · {r["stars"]} ★' + (" · fork" if r["fork"] else "")
        nodes += f"""
  <g class="fade" style="animation-delay:{.2+i*.12}s" opacity="{op}">
    <circle cx="{x}" cy="{y}" r="{rad+12}" fill="none" stroke="{ACC}" stroke-opacity=".3" stroke-dasharray="4 6"/>
    <circle cx="{x}" cy="{y}" r="{rad}" fill="#12204a" stroke="{ACC}" stroke-opacity=".6"/>
    <circle class="pulse" cx="{x}" cy="{y}" r="{max(5, rad/5):.0f}" fill="{ACC2}"/>
    <text x="{x}" y="{y+rad+30}" text-anchor="middle" font-size="12" font-weight="700" class="t">{esc(name)}</text>
    <text x="{x}" y="{y+rad+46}" text-anchor="middle" font-size="9.5" class="m">{esc(meta)}</text>
  </g>"""
    save("constellation.svg", card(W, H + 40, "Project constellation", "A universe of work", links + nodes))


# ------------------------------------------------------------------ timeline
def timeline(d):
    W, H = 1000, 340
    repos = sorted(d["repos"], key=lambda r: r["pushed"])[-6:]
    n = len(repos)
    y = 210
    body = f'<line x1="60" x2="{W-60}" y1="{y}" y2="{y}" stroke="{LINE}"/>'
    body += f'<line x1="60" x2="{W-60}" y1="{y}" y2="{y}" stroke="{ACC}" stroke-dasharray="10 12" stroke-opacity=".6"><animate attributeName="stroke-dashoffset" values="0;-44" dur="2s" repeatCount="indefinite"/></line>'
    for i, r in enumerate(repos):
        x = 110 + i * (W - 220) / max(1, n - 1)
        up = i % 2 == 0
        dte = dt.date.fromisoformat(r["pushed"]).strftime("%b %Y")
        name = r["name"] if len(r["name"]) <= 22 else r["name"][:21] + "…"
        ty = y - 58 if up else y + 48
        body += f"""
  <g class="fade" style="animation-delay:{.2+i*.18}s">
    <line x1="{x:.0f}" x2="{x:.0f}" y1="{y}" y2="{y-30 if up else y+22}" stroke="{ACC}" stroke-opacity=".4"/>
    <circle cx="{x:.0f}" cy="{y}" r="14" fill="#12204a" stroke="{ACC}" stroke-dasharray="3 4"/>
    <circle class="pulse" cx="{x:.0f}" cy="{y}" r="5" fill="{ACC2 if not r['fork'] else ACC}"/>
    <text x="{x:.0f}" y="{ty-16}" text-anchor="middle" font-size="9.5" class="m">{i+1:02d} / {dte}</text>
    <text x="{x:.0f}" y="{ty}" text-anchor="middle" font-size="11.5" font-weight="700" class="t">{esc(name)}</text>
    <text x="{x:.0f}" y="{ty+15}" text-anchor="middle" font-size="9" class="m" style="fill:{ACC}">{esc((r['language'] or 'Open source') + (' · fork' if r['fork'] else ''))}</text>
  </g>"""
    body += f'<text x="34" y="{H-26}" font-size="10" class="m">{n} repositories · ordered by last activity</text>'
    save("timeline.svg", card(W, H, "Project launch sequence", "Where the work went next", body))


# ------------------------------------------------------------------ momentum
def momentum(s):
    W, H = 1000, 300
    items = [("Repositories", s["repos"]), ("Stars", s["stars"]), ("Contributions", s["contributions"]), ("Followers", s["followers"])]
    body = ""
    for i, (k, v) in enumerate(items):
        x = 40 + i * 236
        body += f"""
  <g class="fade" style="animation-delay:{.15+i*.15}s">
    <text x="{x}" y="186" font-size="40" font-weight="700" class="t">{v}</text>
    <text class="lbl" x="{x}" y="214">{k.upper()}</text>
    <circle class="pulse" style="animation-delay:{i*.5}s" cx="{x+8}" cy="252" r="7" fill="#1a2a5c" stroke="{ACC}" stroke-opacity=".7"/>
    <line x1="{x+26}" x2="{x+200}" y1="252" y2="252" stroke="{DIM}" stroke-dasharray="6 8"/>
  </g>"""
    save("momentum.svg", card(W, H, "Profile signal", "Momentum, made visible", body))


# ------------------------------------------------------------------ contribution trail
def trail(d, s):
    W, H = 1000, 380
    today = dt.date.fromisoformat(d["today"])
    start = today - dt.timedelta(days=today.weekday() + 1 + 52 * 7)  # Sunday, 53 weeks back
    cal = d["calendar"]
    mx = max(cal.values() or [1])
    dots = ""
    for wk in range(53):
        for wd in range(7):
            day = start + dt.timedelta(days=wk * 7 + wd)
            if day > today:
                continue
            x, y = 50 + wk * 17.2, 150 + wd * 26
            c = cal.get(day.isoformat(), 0)
            if c:
                r = 4 + 5 * (c / mx)
                dots += (
                    f'<circle cx="{x:.1f}" cy="{y}" r="{r*2.4:.1f}" fill="url(#halo)"/>'
                    f'<circle class="pulse" style="animation-delay:{wk*.05:.2f}s" cx="{x:.1f}" cy="{y}" r="{r:.1f}" fill="{ACC2}"><title>{c} on {day}</title></circle>'
                )
            else:
                dots += f'<circle cx="{x:.1f}" cy="{y}" r="1.4" fill="{DIM}"/>'
    sweep = (f'<rect x="40" y="132" width="2" height="176" fill="{ACC}" opacity=".5">'
             f'<animate attributeName="x" values="40;960" dur="9s" repeatCount="indefinite"/></rect>')
    body = dots + sweep + (
        f'<text x="34" y="{H-28}" font-size="10" class="m">{s["contributions"]} contributions in the last year · '
        f'brighter stars mark busier days</text>'
    )
    save("trail.svg", card(W, H, "Contribution energy", "Every day leaves a trace", body))


# ------------------------------------------------------------------ contact
def contact(d):
    W, H = 1000, 300
    CX, CY = 840, 180
    body = f"""
  <circle cx="{CX}" cy="{CY}" r="80" fill="#121d42" stroke="{ACC}" stroke-opacity=".5"/>
  <circle cx="{CX}" cy="{CY}" r="56" fill="none" stroke="{ACC}" stroke-opacity=".35" stroke-dasharray="40 14"><animateTransform attributeName="transform" type="rotate" from="0 {CX} {CY}" to="360 {CX} {CY}" dur="18s" repeatCount="indefinite"/></circle>
  <circle cx="{CX}" cy="{CY}" r="10" fill="none" stroke="{ACC2}"><animate attributeName="r" values="10;78" dur="3s" repeatCount="indefinite"/><animate attributeName="opacity" values="1;0" dur="3s" repeatCount="indefinite"/></circle>
  <circle cx="{CX}" cy="{CY}" r="5" fill="{ACC2}"/>
  <g class="fade" style="animation-delay:.2s">
    <circle cx="50" cy="150" r="11" fill="none" stroke="{ACC}"/><circle cx="50" cy="150" r="4" fill="{ACC}"/>
    <text class="lbl" x="76" y="154">GITHUB</text>
    <text x="200" y="155" font-size="13" font-weight="700" class="t">@{esc(d["login"].lower())}</text>
  </g>
  <g class="fade" style="animation-delay:.4s">
    <circle cx="50" cy="196" r="11" fill="none" stroke="{ACC}"/><circle cx="50" cy="196" r="4" fill="{ACC}"/>
    <text class="lbl" x="76" y="200">BASED IN</text>
    <text x="200" y="201" font-size="13" font-weight="700" class="t">{esc(d["location"])}</text>
  </g>
  <g class="fade" style="animation-delay:.6s">
    <circle cx="50" cy="242" r="11" fill="none" stroke="{ACC}"/><circle class="pulse" cx="50" cy="242" r="4" fill="#3fb950"/>
    <text class="lbl" x="76" y="246">INTERESTS</text>
    <text x="200" y="247" font-size="13" font-weight="700" class="t">Robotics · automation · computational design</text>
  </g>"""
    save("contact.svg", card(W, H, "Open channel", "Build the next chapter", body))


# ------------------------------------------------------------------ README live block
def readme(s):
    p = ROOT / "README.md"
    txt = p.read_text()
    block = (
        f"**{s['repos']}** repos<br>\n**{s['stars']}** stars<br>\n"
        f"**{s['contributions']}** contributions<br>\n**{s['followers']}** followers"
    )
    txt = re.sub(r"(<!--live:start-->\n).*?(\n<!--live:end-->)", lambda m: m.group(1) + block + m.group(2), txt, flags=re.S)
    streak = f"{s['streak']} day current streak · {s['active_days']} active days"
    txt = re.sub(r"(<!--streak:start-->).*?(<!--streak:end-->)", lambda m: m.group(1) + streak + m.group(2), txt, flags=re.S)
    p.write_text(txt)


def main():
    ASSETS.mkdir(exist_ok=True)
    d = load_data()
    s = stats(d)
    hero(d, s)
    focus()
    tools(d)
    constellation(d)
    timeline(d)
    momentum(s)
    trail(d, s)
    contact(d)
    readme(s)
    print("built", s)


if __name__ == "__main__":
    main()
