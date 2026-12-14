"""Regenerate the profile's own SVGs.

  * renders the animated ASCII portrait (assets/portrait-*.svg) from assets/portrait*.txt
  * draws a weekly-contributions graph (assets/activity-*.svg) from the GitHub GraphQL API

Needs a token in GITHUB_TOKEN (or GH_TOKEN). Standard library only.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime
from html import escape
from pathlib import Path

USER = os.environ.get("PROFILE_USER", "nevil06")
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# --------------------------------------------------------------------------- api
def gql(query: str, **variables) -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN or GH_TOKEN")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-readme-updater"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]


STATS_Q = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount date } }
      }
    }
  }
}"""

# --------------------------------------------------------------------------- portrait
THEMES = {
    "dark": dict(bg="#0d1117", bar="#161b22", border="#30363d", text="#c9d1d9",
                 key="#58a6ff", dim="#7d8590", accent="#3fb950"),
    "light": dict(bg="#ffffff", bar="#f6f8fa", border="#d0d7de", text="#24292f",
                  key="#0969da", dim="#57606a", accent="#1a7f37"),
}


def render_portrait(theme: dict, art: list[str]) -> str:
    """ASCII portrait in a terminal window; each row types itself out."""
    cols = max((len(l) for l in art), default=1)
    fs, lh, pad, top = 12.9, 15, 20, 48
    cw = 8  # must match CELL_ASPECT in make_portrait.py
    text_w = cols * cw
    W = int(text_w + pad * 2)
    H = int(top + len(art) * lh + 34)
    char_t = 0.0016  # seconds per character (~7s for the whole portrait)
    row_gap = 0.02  # pause at each line break
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{theme["bg"]}" stroke="{theme["border"]}"/>',
        f'<path d="M0.5 30 V12.5 a12 12 0 0 1 12 -12 H{W - 12.5} a12 12 0 0 1 12 12 V30 Z" fill="{theme["bar"]}"/>',
        f'<line x1="0" y1="30" x2="{W}" y2="30" stroke="{theme["border"]}"/>',
        '<circle cx="20" cy="15" r="5" fill="#ff5f56"/><circle cx="36" cy="15" r="5" fill="#ffbd2e"/>'
        '<circle cx="52" cy="15" r="5" fill="#27c93f"/>',
        f'<text x="{W / 2}" y="19" fill="{theme["dim"]}" font-size="12" text-anchor="middle">'
        f'nevil@github: ~$ cat portrait.txt</text>',
    ]
    # Typewriter: rows are printed one after another, one character at a time, with a
    # block cursor riding along. Every animation starts at 0s and holds its "hidden"
    # value until its row's turn, so nothing flashes before it is typed. Without SMIL
    # the clips keep their full width, so the portrait still shows.
    t = 0.4  # short pause after the command line before output starts
    for i, line in enumerate(art):
        y = top + i * lh
        lead = len(line) - len(line.lstrip(" "))
        n = len(line) - lead
        row_dur = max(char_t * 4, n * char_t)
        start, end = t, t + row_dur
        t = end + row_gap
        if n == 0:
            continue
        # Discrete steps: width 0 until the row starts, then one character per step.
        widths = [0] + [(lead + k) * cw for k in range(1, n + 1)]
        times = [0.0] + [start + (k - 1) * row_dur / n for k in range(1, n + 1)]
        total = max(times[-1] + 0.001, 0.001)
        key = ";".join(f"{x / total:.4f}" for x in times)
        out.append(
            f'<clipPath id="c{i}"><rect x="{pad}" y="{y - lh + 2}" width="{text_w + 2:.0f}" height="{lh}">'
            f'<animate attributeName="width" values="{";".join(str(w) for w in widths)}" keyTimes="{key}" '
            f'dur="{total:.3f}s" calcMode="discrete" fill="freeze"/>'
            f'</rect></clipPath>'
            f'<text clip-path="url(#c{i})" x="{pad}" y="{y}" fill="{theme["text"]}" font-size="{fs}" '
            f'textLength="{len(line) * cw}" lengthAdjust="spacing" '
            f'xml:space="preserve">{escape(line)}</text>'
        )
        # Cursor for this row: hidden, visible while the row types, hidden again.
        xs = [pad + w for w in widths]
        out.append(
            f'<rect x="{pad}" y="{y - 11}" width="7" height="13" fill="{theme["accent"]}" opacity="0">'
            f'<animate attributeName="x" values="{";".join(str(x) for x in xs)}" keyTimes="{key}" '
            f'dur="{total:.3f}s" calcMode="discrete" fill="freeze"/>'
            f'<animate attributeName="opacity" values="0;1;0" keyTimes="0;{start / (end + 0.001):.4f};1" '
            f'dur="{end + 0.001:.3f}s" calcMode="discrete" fill="freeze"/></rect>'
        )
    done = t
    py = top + len(art) * lh + 12
    out.append(
        f'<text x="{pad}" y="{py}" font-size="12"><tspan fill="{theme["accent"]}">nevil@github</tspan>'
        f'<tspan fill="{theme["dim"]}">:</tspan><tspan fill="{theme["key"]}">~</tspan>'
        f'<tspan fill="{theme["dim"]}">$ </tspan></text>'
        f'<rect x="{pad + 15 * cw:.1f}" y="{py - 10}" width="7" height="13" fill="{theme["text"]}" opacity="0">'
        f'<animate attributeName="opacity" values="1;0;1" dur="1s" begin="{done:.2f}s" repeatCount="indefinite"/></rect>'
    )
    out.append("</svg>")
    return "\n".join(out)

def render_activity(theme: dict, weeks: list[dict]) -> str:
    """Weekly contributions for the last year as an area chart."""
    counts = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    starts = [w["contributionDays"][0]["date"] for w in weeks]
    W, H, L, R, T, B = 900, 230, 44, 20, 46, 36
    pw, ph = W - L - R, H - T - B
    peak = max(counts + [1])
    step = pw / max(len(counts) - 1, 1)
    pts = [(L + i * step, T + ph - c / peak * ph) for i, c in enumerate(counts)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{L},{T + ph} {line} {L + pw},{T + ph}"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="ui-monospace, SFMono-Regular, Consolas, monospace">',
        "<defs><linearGradient id=\"f\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\">"
        f'<stop offset="0" stop-color="{theme["key"]}" stop-opacity=".45"/>'
        f'<stop offset="1" stop-color="{theme["key"]}" stop-opacity="0"/></linearGradient></defs>',
        "<style>.p{stroke-dasharray:4000;stroke-dashoffset:4000;animation:d 2.2s ease-out forwards}"
        "@keyframes d{to{stroke-dashoffset:0}}"
        "@media (prefers-reduced-motion:reduce){.p{animation:none;stroke-dashoffset:0}}</style>",
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="10" fill="{theme["bg"]}" stroke="{theme["border"]}"/>',
        f'<text x="{L}" y="28" fill="{theme["text"]}" font-size="14" font-weight="700">Contributions per week</text>',
        f'<text x="{W - R}" y="28" fill="{theme["dim"]}" font-size="12" text-anchor="end">'
        f'{sum(counts)} in the last year · best week {peak}</text>',
    ]
    for frac in (0, 0.5, 1):
        y = T + ph - frac * ph
        out.append(f'<line x1="{L}" x2="{L + pw}" y1="{y:.1f}" y2="{y:.1f}" stroke="{theme["border"]}" stroke-dasharray="3 4"/>')
        out.append(f'<text x="{L - 8}" y="{y + 4:.1f}" fill="{theme["dim"]}" font-size="11" text-anchor="end">{round(peak * frac)}</text>')
    seen = set()
    for i, d in enumerate(starts):
        m = d[:7]
        if m not in seen and i % 4 == 0:
            seen.add(m)
            label = datetime.strptime(d, "%Y-%m-%d").strftime("%b")
            out.append(f'<text x="{L + i * step:.1f}" y="{H - 14}" fill="{theme["dim"]}" font-size="11" text-anchor="middle">{label}</text>')
    out.append(f'<polygon points="{area}" fill="url(#f)"/>')
    out.append(f'<polyline class="p" points="{line}" fill="none" stroke="{theme["key"]}" stroke-width="2" stroke-linejoin="round"/>')
    x, y = pts[-1]
    out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{theme["accent"]}"/>')
    out.append("</svg>")
    return "\n".join(out)


# --------------------------------------------------------------------------- main
def main() -> None:
    u = gql(STATS_Q, login=USER)["user"]

    def load_art(fname: str) -> list[str]:
        f = ASSETS / fname
        return f.read_text(encoding="utf-8").rstrip("\n").split("\n") if f.exists() else []

    weeks = u["contributionsCollection"]["contributionCalendar"]["weeks"]
    for name, theme in THEMES.items():
        art = load_art("portrait-light.txt" if name == "light" else "portrait.txt") or load_art("portrait.txt")
        if art:
            (ASSETS / f"portrait-{name}.svg").write_text(render_portrait(theme, art), encoding="utf-8")
        (ASSETS / f"activity-{name}.svg").write_text(render_activity(theme, weeks), encoding="utf-8")
    print(f"rendered portrait and {len(weeks)} weeks of activity")


if __name__ == "__main__":
    main()
