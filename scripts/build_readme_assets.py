#!/usr/bin/env python3
"""Deterministic SVG asset generator for the shahmanager profile README.

Standard library only. Renderers are pure functions of their snapshot input,
so the same snapshot always produces byte-identical SVG output.

The GitHub GraphQL fetch is kept separate from every file write: a failed
fetch raises and can never overwrite data/profile.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
DATA_PATH = ROOT / "data" / "profile.json"
DEFAULT_LOGIN = "shahmanager"

MONO_FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
DISPLAY_FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"

BG = "#080b0a"
TILE_FILL = "#0d1310"
TILE_STROKE = "#243028"
CREAM = "#f4f1ea"
LIME = "#cee562"
MUTED = "#a8b4c0"
FAINT = "#6b7a70"
HAIRLINE = "#1c2620"
TRACK = "#1b2620"
WEEK_ZERO = "#18221c"

GRAPHQL_URL = "https://api.github.com/graphql"
GRAPHQL_QUERY = """query($login: String!){ user(login:$login){ followers { totalCount } repositories(privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER, first: 100) { totalCount nodes { stargazerCount } } contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } } } }"""

# Exact 12 x 12 portrait matrix reused from portfolio/index.html.
# Tuples are x, y, width, height, fill and keep original paint order.
PIXEL_PORTRAIT = [
    (3, 0, 6, 1, "#171716"),
    (1, 1, 10, 1, "#171716"),
    (1, 2, 2, 5, "#171716"),
    (9, 2, 2, 5, "#171716"),
    (3, 1, 6, 8, "#f2c99a"),
    (2, 2, 1, 6, "#171716"),
    (9, 2, 1, 6, "#171716"),
    (2, 4, 3, 2, "#171716"),
    (7, 4, 3, 2, "#171716"),
    (5, 4, 2, 1, "#171716"),
    (3, 5, 1, 1, "#f2c99a"),
    (8, 5, 1, 1, "#f2c99a"),
    (4, 7, 4, 1, "#171716"),
    (4, 8, 4, 1, "#f2c99a"),
    (1, 9, 10, 3, "#171716"),
    (4, 9, 4, 1, "#f2c99a"),
    (10, 1, 1, 1, "#cee562"),
]

HERO_CSS = """
.rain-col {
  font-family: @@MONO@@;
  font-size: 13px;
  fill: #a8b4c0;
  animation-name: fall;
  animation-timing-function: ease-in-out;
  animation-iteration-count: infinite;
  animation-direction: alternate;
}
@keyframes fall {
  from { transform: translateY(-34px); }
  to { transform: translateY(34px); }
}
.eyebrow {
  font-family: @@MONO@@;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 3.5px;
  fill: #cee562;
}
.char {
  font-family: @@MONO@@;
  font-size: 64px;
  font-weight: 700;
  fill: #f4f1ea;
  animation: rise 0.62s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
.rise {
  animation: rise 0.8s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
@keyframes rise {
  from { opacity: 0; transform: translateY(18px); }
  to { opacity: 1; transform: translateY(0); }
}
.headline-one {
  font-family: @@DISPLAY@@;
  font-size: 29px;
  font-weight: 700;
  fill: #f4f1ea;
}
.headline-two {
  font-family: @@DISPLAY@@;
  font-size: 22px;
  font-weight: 500;
  fill: #a8b4c0;
}
.meta-line {
  font-family: @@MONO@@;
  font-size: 12px;
  letter-spacing: 1.4px;
  fill: #6b7a70;
}
.card-title {
  font-family: @@MONO@@;
  font-size: 11px;
  letter-spacing: 1.2px;
  fill: #6b7a70;
}
.card-line {
  font-family: @@MONO@@;
  font-size: 13px;
  fill: #f4f1ea;
}
.card-output {
  font-family: @@MONO@@;
  font-size: 13px;
  fill: #a8b4c0;
}
.prompt { fill: #cee562; font-weight: 700; }
.cursor {
  fill: #cee562;
  animation: blink 1.05s steps(1, end) infinite;
}
@keyframes blink {
  0%, 45% { opacity: 1; }
  50%, 100% { opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .rain-col { animation: none !important; transform: none !important; }
  .char, .rise, .cursor {
    animation: none !important;
    opacity: 1 !important;
    transform: none !important;
  }
}
""".replace("@@MONO@@", MONO_FONT).replace("@@DISPLAY@@", DISPLAY_FONT)

STATS_CSS = """
.num {
  font-family: @@MONO@@;
  font-size: 32px;
  font-weight: 700;
  fill: #f4f1ea;
}
.lbl {
  font-family: @@MONO@@;
  font-size: 11.5px;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  fill: #a8b4c0;
}
.activity-label {
  font-family: @@MONO@@;
  font-size: 10.5px;
  letter-spacing: 2.2px;
  fill: #6b7a70;
}
.tile {
  animation: rise 0.7s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
@keyframes rise {
  from { opacity: 0; transform: translateY(14px); }
  to { opacity: 1; transform: translateY(0); }
}
.bar-fill {
  transform-box: fill-box;
  transform-origin: left center;
  animation: bar-grow 1s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
@keyframes bar-grow {
  from { transform: scaleX(0); }
  to { transform: scaleX(1); }
}
.week {
  animation: week-in 0.55s ease both;
}
@keyframes week-in {
  from { opacity: 0; }
  to { opacity: 1; }
}
@media (prefers-reduced-motion: reduce) {
  .tile, .bar-fill, .week {
    animation: none !important;
    opacity: 1 !important;
    transform: none !important;
  }
}
""".replace("@@MONO@@", MONO_FONT).replace("@@DISPLAY@@", DISPLAY_FONT)


def _esc(value: object) -> str:
    return xml_escape(str(value))


def compute_streaks(days: list[dict]) -> dict[str, int]:
    """Longest run of count > 0 and the run ending on the final day."""
    longest = 0
    running = 0
    for day in days:
        if int(day.get("count", 0)) > 0:
            running += 1
            if running > longest:
                longest = running
        else:
            running = 0

    current = 0
    for day in reversed(days):
        if int(day.get("count", 0)) > 0:
            current += 1
        else:
            break

    return {"longest": longest, "current": current}


def load_snapshot(path: Path = DATA_PATH) -> dict:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _snapshot_from_payload(login: str, data: dict, generated_at: str) -> dict:
    user = data["user"]
    calendar = user["contributionsCollection"]["contributionCalendar"]

    days: list[dict] = []
    for week in calendar.get("weeks", []):
        for day in week.get("contributionDays", []):
            days.append(
                {"date": day["date"], "count": int(day["contributionCount"])}
            )
    days.sort(key=lambda item: item["date"])

    repositories = user["repositories"]
    stars = sum(int(node.get("stargazerCount", 0)) for node in repositories.get("nodes", []))
    streaks = compute_streaks(days)

    return {
        "login": login,
        "generated_at": generated_at,
        "contributions": int(calendar["totalContributions"]),
        "contribution_days": days,
        "longest_streak": streaks["longest"],
        "current_streak": streaks["current"],
        "source_repos": int(repositories["totalCount"]),
        "stars": stars,
        "followers": int(user["followers"]["totalCount"]),
    }


def fetch_snapshot(login: str, token: str) -> dict:
    """Fetch live GitHub totals and return a snapshot dict. Never writes disk."""
    body = json.dumps(
        {"query": GRAPHQL_QUERY, "variables": {"login": login}}
    ).encode("utf-8")
    request = urllib.request.Request(
        GRAPHQL_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )

    try:
        response = urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(
            f"GitHub GraphQL request failed with HTTP {exc.code}: {detail}"
        ) from exc
    except Exception as exc:  # network failure or a mocked urlopen raising
        raise RuntimeError(f"GitHub GraphQL request failed: {exc}") from exc

    with response:
        raw = response.read().decode("utf-8")

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"GitHub GraphQL returned a non JSON response: {raw[:500]}"
        ) from exc

    if payload.get("errors"):
        raise RuntimeError(
            "GitHub GraphQL errors: "
            + json.dumps(payload["errors"], ensure_ascii=False)
        )
    if not payload.get("data"):
        raise RuntimeError(
            f"GitHub GraphQL response contained no data: {raw[:500]}"
        )

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return _snapshot_from_payload(login, payload["data"], generated_at)


def _pixel_portrait() -> str:
    rects = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>'
        for x, y, w, h, fill in PIXEL_PORTRAIT
    ]
    return (
        '<svg x="44" y="82" width="192" height="192" viewBox="0 0 12 12" '
        'shape-rendering="crispEdges" aria-hidden="true">'
        + "".join(rects)
        + "</svg>"
    )


def _rain_columns(columns: int = 18, rows: int = 26) -> str:
    pieces: list[str] = []
    for col in range(columns):
        x = 22 + col * 71
        duration = 9.0 + col * 0.37
        phase = col * 0.41
        delay = "0s" if phase < 0.05 else f"-{phase:.2f}s"
        opacity = 0.08 + (col % 4) * 0.03
        digits: list[str] = []
        for row in range(rows):
            digit = "1" if ((col * 31 + row * 17 + (col * row) // 3) % 2) else "0"
            dy = 14 if row == 0 else 16
            digits.append(f'<tspan x="{x}" dy="{dy}">{digit}</tspan>')
        pieces.append(
            f'<text class="rain-col" x="{x}" y="0" '
            f'style="animation-duration:{duration:.2f}s;'
            f'animation-delay:{delay};opacity:{opacity:.2f}">'
            + "".join(digits)
            + "</text>"
        )
    return "".join(pieces)


def _name_characters(name: str, x0: int, baseline: int, step: int) -> str:
    chars: list[str] = []
    for index, char in enumerate(name):
        x = x0 + index * step
        delay = 0.25 + index * 0.06
        if char == " ":
            body = ""
        else:
            body = _esc(char)
        chars.append(
            f'<text class="char" x="{x}" y="{baseline}" '
            f'style="animation-delay:{delay:.2f}s">{body}</text>'
        )
    return "".join(chars)


def render_hero() -> str:
    name = "Arya Shah"
    name_x = 312
    name_baseline = 168
    name_step = 40
    cursor_x = name_x + len(name) * name_step + 8

    title = "Arya Shah profile banner"
    desc = (
        "Arya Shah. Computer Engineer, NMIMS 2027. "
        "Curious by instinct, builder by choice. "
        "Dark terminal style banner with a 12 by 12 pixel portrait, "
        "low opacity binary rain, a blinking cursor, and staggered "
        "name and headline motion."
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="360" viewBox="0 0 1280 360" role="img" aria-labelledby="hero-title hero-desc">
<title id="hero-title">{_esc(title)}</title>
<desc id="hero-desc">{_esc(desc)}</desc>
<style>{HERO_CSS}</style>
<rect x="0" y="0" width="1280" height="360" fill="{BG}"/>
{_rain_columns()}
<rect x="16" y="16" width="1248" height="328" rx="20" fill="none" stroke="#152019" stroke-width="1"/>
<rect x="40" y="78" width="200" height="200" rx="16" fill="{TILE_FILL}" stroke="{TILE_STROKE}" stroke-width="1"/>
{_pixel_portrait()}
<text x="140" y="302" text-anchor="middle" class="meta-line" style="letter-spacing:2.4px">12 x 12 PIXEL AVATAR</text>
<rect x="300" y="82" width="4" height="16" rx="2" fill="{LIME}"/>
<text x="314" y="95" class="eyebrow rise" style="animation-delay:0.10s">MUMBAI &#183; BUILDER</text>
{_name_characters(name, name_x, name_baseline, name_step)}
<rect class="cursor" x="{cursor_x}" y="120" width="26" height="50" rx="3"/>
<text x="312" y="224" class="headline-one rise" style="animation-delay:0.55s">Computer Engineer, NMIMS 2027.</text>
<text x="312" y="262" class="headline-two rise" style="animation-delay:0.70s">Curious by instinct, builder by choice.</text>
<rect x="312" y="288" width="548" height="1" fill="{HAIRLINE}"/>
<rect x="312" y="313" width="7" height="7" rx="1.5" fill="{LIME}"/>
<text x="328" y="321" class="meta-line rise" style="animation-delay:0.85s">PYTHON &#183; TYPESCRIPT &#183; SQL &#183; AI AGENTS &#183; EMBEDDED</text>
<g class="rise" style="animation-delay:0.45s">
  <rect x="908" y="108" width="320" height="150" rx="12" fill="{TILE_FILL}" stroke="{TILE_STROKE}" stroke-width="1"/>
  <circle cx="930" cy="129" r="4" fill="#3a4a40"/>
  <circle cx="945" cy="129" r="4" fill="#3a4a40"/>
  <circle cx="960" cy="129" r="4" fill="{LIME}"/>
  <text x="976" y="133" class="card-title">shahmanager / arya</text>
  <rect x="924" y="144" width="288" height="1" fill="{HAIRLINE}"/>
  <text x="928" y="168" class="card-line"><tspan class="prompt">$</tspan><tspan dx="8">whoami</tspan></text>
  <text x="946" y="190" class="card-output">arya shah</text>
  <text x="928" y="214" class="card-line"><tspan class="prompt">$</tspan><tspan dx="8">focus</tspan></text>
  <text x="946" y="236" class="card-output">systems &#183; ai &#183; hardware</text>
</g>
</svg>
"""


def _weekly_totals(days: list[dict]) -> list[int]:
    totals: list[int] = []
    for start in range(0, len(days), 7):
        week = days[start:start + 7]
        totals.append(sum(int(day.get("count", 0)) for day in week))
    return totals


def _activity_strip(days: list[dict]) -> str:
    weeks = _weekly_totals(days)
    count = max(1, len(weeks))
    area_x = 28
    area_width = 1224
    gap = 4.0
    bar_width = (area_width - gap * (count - 1)) / count
    baseline = 168
    max_height = 28.0
    peak = max(weeks) if weeks else 0

    rects: list[str] = []
    for index, total in enumerate(weeks):
        x = area_x + index * (bar_width + gap)
        if total <= 0:
            height = 2.0
            y = baseline - height
            fill = WEEK_ZERO
            opacity = ""
        else:
            ratio = total / peak if peak else 0.0
            height = max(4.0, round(ratio * max_height, 2))
            y = baseline - height
            fill = LIME
            fill_opacity = round(0.28 + 0.72 * ratio, 2)
            opacity = f' fill-opacity="{fill_opacity:.2f}"'
        delay = min(index * 14, 720)
        rects.append(
            f'<rect class="week" x="{x:.2f}" y="{y:.2f}" '
            f'width="{bar_width:.2f}" height="{height:.2f}" rx="2" '
            f'fill="{fill}"{opacity} style="animation-delay:{delay}ms"/>'
        )
    return "".join(rects)


def render_stats(snapshot: dict) -> str:
    contributions = int(snapshot["contributions"])
    source_repos = int(snapshot["source_repos"])
    stars = int(snapshot["stars"])
    longest = int(snapshot["longest_streak"])
    days = snapshot.get("contribution_days", [])

    title = "GitHub contribution and repository stats"
    desc = (
        f"contributions: {contributions}; "
        f"source repositories: {source_repos}; "
        f"stars: {stars}; "
        f"longest streak: {longest} days."
    )

    tiles = [
        (str(contributions), "contributions"),
        (str(source_repos), "source repositories"),
        (str(stars), "stars"),
        (str(longest), "longest streak"),
    ]
    tile_width = 294
    tile_gap = 16
    tile_x0 = 28

    tile_markup: list[str] = []
    for index, (value, label) in enumerate(tiles):
        x = tile_x0 + index * (tile_width + tile_gap)
        number_delay = 0.10 + index * 0.10
        bar_delay = 0.35 + index * 0.12
        tile_markup.append(
            f'<g class="tile" style="animation-delay:{number_delay:.2f}s">'
            f'<rect x="{x}" y="16" width="{tile_width}" height="92" rx="14" '
            f'fill="{TILE_FILL}" stroke="{TILE_STROKE}" stroke-width="1"/>'
            f'<text class="num" x="{x + 22}" y="55">{_esc(value)}</text>'
            f'<text class="lbl" x="{x + 22}" y="80">{_esc(label)}</text>'
            f'<rect x="{x + 22}" y="92" width="250" height="4" rx="2" fill="{TRACK}"/>'
            f'<rect class="bar-fill" x="{x + 22}" y="92" width="250" height="4" rx="2" '
            f'fill="{LIME}" style="animation-delay:{bar_delay:.2f}s"/>'
            f"</g>"
        )

    day_count = len(days)
    strip = _activity_strip(days)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="180" viewBox="0 0 1280 180" role="img" aria-labelledby="stats-title stats-desc">
<title id="stats-title">{_esc(title)}</title>
<desc id="stats-desc">{_esc(desc)}</desc>
<style>{STATS_CSS}</style>
<rect x="0" y="0" width="1280" height="180" rx="18" fill="{BG}"/>
{''.join(tile_markup)}
<rect x="28" y="118" width="7" height="7" rx="1.5" fill="{LIME}"/>
<text x="42" y="126" class="activity-label">CONTRIBUTION ACTIVITY &#183; {day_count} DAYS</text>
{strip}
</svg>
"""


# ---------------------------------------------------------------------------
# Project cards (640 x 260).
#
# The PROJECTS table is the single source for card copy. The "link" value is
# stored scheme-less (host plus path) on purpose: the global asset rule bans
# absolute http(s) URLs inside SVG markup, while the card contract still needs
# a data-link destination key. Task 3 writes the full https URL in the README
# anchor, and the scheme-less value is a substring of that URL.
# ---------------------------------------------------------------------------

CARD_W = 640
CARD_H = 260

CARD_BASE_CSS = """
.@@P@@-tag{font-family:@@MONO@@;font-size:10.5px;font-weight:700;letter-spacing:1.8px;fill:#cee562}
.@@P@@-foot{font-family:@@MONO@@;font-size:9px;letter-spacing:1.3px;fill:#6b7a70}
.@@P@@-title{font-family:@@DISPLAY@@;font-size:19px;font-weight:700;fill:#f4f1ea}
.@@P@@-desc{font-family:@@DISPLAY@@;font-size:12.5px;fill:#a8b4c0}
.@@P@@-proof{font-family:@@MONO@@;font-size:11.5px;fill:#f4f1ea}
.@@P@@-vlabel{font-family:@@MONO@@;font-size:9.5px;font-weight:700;letter-spacing:1.1px;fill:#8b988e}
.@@P@@-vval{font-family:@@MONO@@;font-size:10.5px;font-weight:700;fill:#f4f1ea}
.@@P@@-micro{font-family:@@MONO@@;font-size:9px;letter-spacing:1.1px;fill:#6b7a70}
.@@P@@-node{font-family:@@MONO@@;font-size:10.5px;font-weight:700;letter-spacing:1.1px;fill:#f4f1ea}
.@@P@@-hot{fill:#cee562}
.@@P@@-soft{fill:#a8b4c0}
"""

BARS_CSS = """
.@@P@@-track{fill:#1b2620}
.@@P@@-fill{transform-box:fill-box;transform-origin:left center;animation:@@P@@-grow .9s cubic-bezier(.2,.7,.2,1) both}
@keyframes @@P@@-grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@media (prefers-reduced-motion: reduce){
.@@P@@-fill{animation:none!important;transform:none!important}
}
"""

GATE_CSS = """
.@@P@@-scan{animation:@@P@@-scan 3s ease-in-out .25s infinite alternate}
@keyframes @@P@@-scan{from{transform:translateY(-17px)}to{transform:translateY(17px)}}
.@@P@@-pulse{animation:@@P@@-pulse 1.8s ease-in-out infinite}
@keyframes @@P@@-pulse{0%,100%{opacity:1}50%{opacity:.2}}
@media (prefers-reduced-motion: reduce){
.@@P@@-scan,.@@P@@-pulse{animation:none!important}
}
"""

SQL_CSS = """
.@@P@@-type{animation:@@P@@-type 1.8s steps(40,end) .3s both}
@keyframes @@P@@-type{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0 0 0 0)}}
.@@P@@-row{animation:@@P@@-row .45s cubic-bezier(.2,.7,.2,1) both}
@keyframes @@P@@-row{from{opacity:0;transform:translateX(10px)}to{opacity:1;transform:translateX(0)}}
@media (prefers-reduced-motion: reduce){
.@@P@@-type{animation:none!important;clip-path:none!important}
.@@P@@-row{animation:none!important;opacity:1!important;transform:none!important}
}
"""

FLOW_CSS = """
.@@P@@-pulse{animation:@@P@@-flow 3.4s linear infinite}
@keyframes @@P@@-flow{0%{transform:translateX(0);opacity:0}10%{opacity:1}90%{opacity:1}100%{transform:translateX(468px);opacity:0}}
@media (prefers-reduced-motion: reduce){
.@@P@@-pulse{animation:none!important;opacity:0!important}
}
"""

PIPELINE_CSS = """
.@@P@@-sweep{animation:@@P@@-sweep 3.6s linear infinite}
@keyframes @@P@@-sweep{0%{transform:translateX(-130px);opacity:0}12%{opacity:1}88%{opacity:1}100%{transform:translateX(640px);opacity:0}}
@media (prefers-reduced-motion: reduce){
.@@P@@-sweep{animation:none!important;opacity:0!important}
}
"""

PROJECTS: list[dict] = [
    {
        "slug": "onto-ci",
        "prefix": "onto",
        "title": "OntoCI",
        "tag": "AI + CONSULTING",
        "description": "Ontology grounded answers on a real 5,006 round Indian startup funding sample.",
        "desc_lines": [
            "Ontology grounded answers on a real 5,006 round",
            "Indian startup funding sample.",
        ],
        "proof": "Three-arm LLM eval 21/30 to 24/30 to 27/30. Wrong verified status filters fell 15 to 5 to 0.",
        "proof_lines": [
            "Three-arm LLM eval 21/30 to 24/30 to 27/30.",
            "Wrong verified status filters fell 15 to 5 to 0.",
        ],
        "footer": "SAMPLE · LLM EVAL · 30 CASES",
        "link": "github.com/shahmanager/onto-ci",
        "viz": "bars",
        "bars": {
            "mode": "score",
            "rows": [
                {"label": "SCHEMA ONLY", "value": 21, "max": 30, "display": "21/30", "opacity": 0.45},
                {"label": "DOCS", "value": 24, "max": 30, "display": "24/30", "opacity": 0.72},
                {"label": "ONTOLOGY GROUNDED", "value": 27, "max": 30, "display": "27/30", "opacity": 1.0, "hot": True},
            ],
        },
    },
    {
        "slug": "querygate",
        "prefix": "qg",
        "title": "QueryGate",
        "tag": "AI INFRA",
        "description": "Policy checked read only SQL tools for AI agents over MCP.",
        "desc_lines": [
            "Policy checked read only SQL tools",
            "for AI agents over MCP.",
        ],
        "proof": "76/76 eval cases. 0 false allows. 0 false denies. 61 tests.",
        "proof_lines": [
            "76/76 eval cases. 0 false allows.",
            "0 false denies. 61 tests.",
        ],
        "footer": "AST GUARDRAIL · JSONL AUDIT",
        "link": "github.com/shahmanager/querygate",
        "viz": "gate",
    },
    {
        "slug": "queryscope",
        "prefix": "qs",
        "title": "QueryScope",
        "tag": "AI ENGINEERING",
        "description": "Natural language to safe read only SQL with zero LLM calls.",
        "desc_lines": [
            "Natural language to safe read only SQL",
            "with zero LLM calls.",
        ],
        "proof": "100% on 18 held out cases. 13/13 on a real 9,994 transaction dataset.",
        "proof_lines": [
            "100% on 18 held out cases.",
            "13/13 on a real 9,994 transaction dataset.",
        ],
        "footer": "34 TESTS · 5/6 UNSEEN PHRASINGS",
        "link": "github.com/shahmanager/queryscope",
        "viz": "sql",
        "sql": "SELECT merchant, amount FROM transactions LIMIT 3",
    },
    {
        "slug": "carddesk",
        "prefix": "cd",
        "title": "CardDesk",
        "tag": "PRODUCT · LIVE",
        "description": "Offline first lead capture and booth CRM for live exhibitions.",
        "desc_lines": [
            "Offline first lead capture and booth CRM",
            "for live exhibitions.",
        ],
        "proof": "500+ leads at 2 live exhibitions. Live since August 2026.",
        "proof_lines": [
            "500+ leads at 2 live exhibitions.",
            "Live since August 2026.",
        ],
        "footer": "OFFLINE CAPTURE · SAME DAY FOLLOW UP",
        "link": "aryashah.pages.dev/#carddesk",
        "viz": "flow",
        "nodes": ["SHOT", "QUEUE", "EXTRACT", "DESK"],
    },
    {
        "slug": "founders-office-radar",
        "prefix": "radar",
        "title": "Founder's Office Radar",
        "tag": "GTM + RESEARCH",
        "description": "Public job board CLI that turns open roles into sourced briefs.",
        "desc_lines": [
            "Public job board CLI that turns",
            "open roles into sourced briefs.",
        ],
        "proof": "2026-12-28 snapshot: Composio 12/18 GTM, Atlys 13/26 GTM, Prodigal 0 GTM with 4/9 support or ops.",
        "proof_lines": [
            "2026-12-28 snapshot: Composio 12/18 GTM, Atlys 13/26 GTM,",
            "Prodigal 0 GTM with 4/9 support or ops.",
        ],
        "footer": "SNAPSHOT 2026-12-28",
        "link": "github.com/shahmanager/founder-office-radar",
        "viz": "bars",
        "bars": {
            "mode": "share",
            "rows": [
                {"name": "Composio", "numerator": 12, "denominator": 18, "display": "12/18 GTM", "tone": "gtm"},
                {"name": "Atlys", "numerator": 13, "denominator": 26, "display": "13/26 GTM", "tone": "gtm"},
                {"name": "Prodigal", "numerator": 4, "denominator": 9, "display": "4/9 OPS", "tone": "ops"},
            ],
        },
    },
    {
        "slug": "gtm-pipeline-kit",
        "prefix": "gtm",
        "title": "GTM Pipeline Kit",
        "tag": "GTM ENGINEERING",
        "description": "Local first account pipeline with scored outreach kits and funnel metrics.",
        "desc_lines": [
            "Local first account pipeline with scored",
            "outreach kits and funnel metrics.",
        ],
        "proof": "30 real accounts. 0 network calls. 10 reused drafts, 20 labelled templates.",
        "proof_lines": [
            "30 real accounts. 0 network calls.",
            "10 reused drafts, 20 labelled templates.",
        ],
        "footer": "LOCAL FIRST · NO SENDING",
        "link": "github.com/shahmanager/gtm-pipeline-kit",
        "viz": "pipeline",
        "nodes": ["ACCOUNTS", "SCORE", "DRAFT", "TRACKER"],
    },
]

# Four evenly spaced 124 px nodes shared by the flow and pipeline visuals.
_NODE_XS = [24, 180, 336, 492]
_NODE_W = 124
_NODE_Y = 176
_NODE_H = 56
_NODE_CY = 204
_NODE_CENTERS = [x + _NODE_W // 2 for x in _NODE_XS]


def _card_css(prefix: str, viz_css: str) -> str:
    css = CARD_BASE_CSS + viz_css
    return (
        css.replace("@@P@@", prefix)
        .replace("@@MONO@@", MONO_FONT)
        .replace("@@DISPLAY@@", DISPLAY_FONT)
    )


def _desc_tspans(lines: list[str], x: int, first_y: int, dy: int) -> str:
    spans = [f'<tspan x="{x}" dy="0">{_esc(lines[0])}</tspan>']
    for line in lines[1:]:
        spans.append(f'<tspan x="{x}" dy="{dy}">{_esc(line)}</tspan>')
    return (
        f'<text class="@@P@@-desc" x="{x}" y="{first_y}">'
        + "".join(spans)
        + "</text>"
    )


def _proof_tspans(lines: list[str]) -> str:
    spans = [f'<tspan x="45" dy="0">{_esc(lines[0])}</tspan>']
    for line in lines[1:]:
        spans.append(f'<tspan x="45" dy="15">{_esc(line)}</tspan>')
    return (
        '<text class="@@P@@-proof" x="45" y="118">'
        + "".join(spans)
        + "</text>"
    )


def _viz_bars(project: dict) -> tuple[str, str]:
    prefix = project["prefix"]
    cfg = project["bars"]
    mode = cfg.get("mode", "score")
    body: list[str] = []

    if mode == "score":
        for index, row in enumerate(cfg["rows"]):
            baseline = 166 + index * 28
            bar_y = baseline + 5
            width = round(592 * row["value"] / row["max"], 1)
            delay = 0.25 + index * 0.18
            value_class = f"{prefix}-vval"
            if row.get("hot"):
                value_class += f" {prefix}-hot"
            body.append(
                f'<text class="{prefix}-vlabel" x="24" y="{baseline}">'
                f'{_esc(row["label"])}</text>'
            )
            body.append(
                f'<text class="{value_class}" x="616" y="{baseline}" '
                f'text-anchor="end">{_esc(row["display"])}</text>'
            )
            body.append(
                f'<rect class="{prefix}-track" x="24" y="{bar_y}" '
                f'width="592" height="8" rx="4"/>'
            )
            body.append(
                f'<rect class="{prefix}-fill" x="24" y="{bar_y}" '
                f'width="{width}" height="8" rx="4" fill="{LIME}" '
                f'fill-opacity="{row.get("opacity", 1):.2f}" '
                f'style="animation-delay:{delay:.2f}s"/>'
            )
    else:
        # Inline company rows: name, normalized share bar, fraction label.
        body.append(
            f'<circle cx="27" cy="154" r="3" fill="{LIME}"/>'
            f'<text class="{prefix}-micro" x="35" y="158">GTM ROLES</text>'
            f'<circle cx="108" cy="154" r="3" fill="{MUTED}"/>'
            f'<text class="{prefix}-micro" x="116" y="158">SUPPORT / OPS</text>'
            f'<text class="{prefix}-micro" x="616" y="158" text-anchor="end">'
            f'SHARE OF ROLES</text>'
        )
        bar_x = 118
        bar_w = 410
        for index, row in enumerate(cfg["rows"]):
            baseline = 181 + index * 24
            bar_y = baseline - 9
            fraction = row["numerator"] / row["denominator"]
            width = round(bar_w * fraction, 1)
            delay = 0.25 + index * 0.18
            fill = LIME if row["tone"] == "gtm" else MUTED
            body.append(
                f'<text class="{prefix}-vval" x="24" y="{baseline}">'
                f'{_esc(row["name"])}</text>'
            )
            body.append(
                f'<rect class="{prefix}-track" x="{bar_x}" y="{bar_y}" '
                f'width="{bar_w}" height="7" rx="3.5"/>'
            )
            body.append(
                f'<rect class="{prefix}-fill" x="{bar_x}" y="{bar_y}" '
                f'width="{width}" height="7" rx="3.5" fill="{fill}" '
                f'style="animation-delay:{delay:.2f}s"/>'
            )
            body.append(
                f'<text class="{prefix}-vval" x="616" y="{baseline}" '
                f'text-anchor="end">{_esc(row["display"])}</text>'
            )

    return BARS_CSS, "".join(body)


def _viz_gate(project: dict) -> tuple[str, str]:
    p = project["prefix"]
    body = f"""
<rect x="24" y="152" width="592" height="86" rx="10" fill="#0a100d" stroke="{HAIRLINE}"/>
<rect x="36" y="162" width="568" height="30" rx="8" fill="#0f1612" stroke="#1c2620"/>
<rect x="36" y="198" width="568" height="30" rx="8" fill="#0f1612" stroke="#1c2620"/>
<g class="{p}-scan">
  <rect x="40" y="190" width="560" height="10" rx="5" fill="{LIME}" opacity="0.08"/>
  <rect x="40" y="194" width="560" height="2" rx="1" fill="{LIME}" opacity="0.45"/>
</g>
<line x1="50" y1="173" x2="58" y2="181" stroke="#8a978d" stroke-width="1.8" stroke-linecap="round"/>
<line x1="58" y1="173" x2="50" y2="181" stroke="#8a978d" stroke-width="1.8" stroke-linecap="round"/>
<path d="M49.5 213.5 L53 217 L59 209.5" fill="none" stroke="{LIME}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
<text class="{p}-node" x="70" y="181" style="letter-spacing:1.6px;fill:#9aa79d">BLOCKED</text>
<text class="{p}-node" x="70" y="217" style="letter-spacing:1.6px">ALLOWED</text>
<text class="{p}-micro" x="576" y="181" text-anchor="end">BLOCKED QUERY</text>
<text class="{p}-micro" x="576" y="217" text-anchor="end">READ ONLY QUERY</text>
<circle cx="588" cy="177" r="3" fill="#33423a"/>
<circle class="{p}-pulse" cx="588" cy="213" r="3.5" fill="{LIME}"/>
"""
    return GATE_CSS, body


def _viz_sql(project: dict) -> tuple[str, str]:
    p = project["prefix"]
    query = project.get("sql", "SELECT merchant, amount FROM transactions LIMIT 3")
    row_bars = [
        [(36, 150, "#26352b"), (198, 96, "#1f2c24"), (500, 88, "#33462f")],
        [(36, 118, "#26352b"), (166, 130, "#1f2c24"), (520, 68, "#33462f")],
        [(36, 172, "#26352b"), (220, 70, "#1f2c24"), (486, 102, "#33462f")],
    ]
    rows: list[str] = []
    for index, bars in enumerate(row_bars):
        row_y = 200 + index * 14
        delay = 1.9 + index * 0.15
        inner = "".join(
            f'<rect x="{x}" y="{row_y + 3.5:.1f}" width="{w}" height="4" rx="2" fill="{color}"/>'
            for x, w, color in bars
        )
        rows.append(
            f'<g class="{p}-row" style="animation-delay:{delay:.2f}s">'
            f'<rect x="24" y="{row_y}" width="592" height="11" rx="4" fill="#0e1511" stroke="#16201a" stroke-width="1"/>'
            f'{inner}</g>'
        )
    body = f"""
<rect x="24" y="152" width="592" height="32" rx="8" fill="#0a0f0c" stroke="{HAIRLINE}"/>
<text x="38" y="173" font-family="{MONO_FONT}" font-size="12" font-weight="700" fill="{LIME}">&gt;</text>
<text class="{p}-type" x="52" y="173" font-family="{MONO_FONT}" font-size="11.5" fill="{CREAM}">{_esc(query)}</text>
<text class="{p}-micro" x="604" y="173" text-anchor="end">READ ONLY</text>
<text class="{p}-micro" x="24" y="195" style="letter-spacing:1.5px">RESULT SET</text>
{''.join(rows)}
"""
    return SQL_CSS, body


def _node_connectors(prefix: str) -> str:
    pieces: list[str] = []
    for index in range(3):
        x1 = _NODE_XS[index] + _NODE_W + 2
        x2 = _NODE_XS[index + 1] - 2
        mid = (x1 + x2) / 2
        pieces.append(
            f'<line x1="{x1}" y1="{_NODE_CY}" x2="{x2}" y2="{_NODE_CY}" '
            f'stroke="{TILE_STROKE}" stroke-width="2" stroke-linecap="round"/>'
        )
        pieces.append(
            f'<path d="M{mid - 3:.0f} {_NODE_CY - 4} l5 4 l-5 4" fill="none" '
            f'stroke="#33423a" stroke-width="1.6" stroke-linecap="round" '
            f'stroke-linejoin="round"/>'
        )
    return "".join(pieces)


def _node_boxes(prefix: str, nodes: list[str]) -> str:
    pieces: list[str] = []
    for index, (x, label) in enumerate(zip(_NODE_XS, nodes)):
        hot = index == len(nodes) - 1
        stroke = "#3d4f30" if hot else TILE_STROKE
        stroke_width = "1.2" if hot else "1"
        label_class = f"{prefix}-node" + (f" {prefix}-hot" if hot else "")
        center = _NODE_CENTERS[index]
        pieces.append(
            f'<rect x="{x}" y="{_NODE_Y}" width="{_NODE_W}" height="{_NODE_H}" '
            f'rx="12" fill="#101813" stroke="{stroke}" stroke-width="{stroke_width}"/>'
        )
        pieces.append(
            f'<text class="{label_class}" x="{center}" y="{_NODE_CY + 4}" '
            f'text-anchor="middle">{_esc(label)}</text>'
        )
    return "".join(pieces)


def _viz_flow(project: dict) -> tuple[str, str]:
    p = project["prefix"]
    connectors = _node_connectors(p)
    boxes = _node_boxes(p, project["nodes"])
    pulse = (
        f'<circle class="{p}-pulse" cx="{_NODE_CENTERS[0]}" cy="{_NODE_CY}" '
        f'r="4.5" fill="{LIME}"/>'
    )
    body = connectors + pulse + boxes
    return FLOW_CSS, body


def _viz_pipeline(project: dict) -> tuple[str, str]:
    p = project["prefix"]
    connectors = _node_connectors(p)
    boxes = _node_boxes(p, project["nodes"])
    sweep = f"""
<defs>
  <linearGradient id="{p}-sweep-grad" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{LIME}" stop-opacity="0"/>
    <stop offset="0.5" stop-color="{LIME}" stop-opacity="0.16"/>
    <stop offset="1" stop-color="{LIME}" stop-opacity="0"/>
  </linearGradient>
</defs>
<g class="{p}-sweep">
  <rect x="0" y="{_NODE_Y}" width="130" height="{_NODE_H}" rx="12" fill="url(#{p}-sweep-grad)"/>
</g>
"""
    body = connectors + boxes + sweep
    return PIPELINE_CSS, body


_VIZ_RENDERERS = {
    "bars": _viz_bars,
    "gate": _viz_gate,
    "sql": _viz_sql,
    "flow": _viz_flow,
    "pipeline": _viz_pipeline,
}


def render_card(project: dict) -> str:
    prefix = project["prefix"]
    title = project["title"]
    tag = project["tag"]
    footer = project["footer"]
    link = project["link"]
    description = project["description"]
    proof = project["proof"]
    desc_lines = project.get("desc_lines") or [description]
    proof_lines = project.get("proof_lines") or [proof]

    viz_css, viz_body = _VIZ_RENDERERS[project["viz"]](project)
    style = _card_css(prefix, viz_css)

    title_id = f"{prefix}-card-title"
    desc_id = f"{prefix}-card-desc"
    accessible = f"{tag}. {title}. {description} {proof} {footer}."

    desc_markup = _desc_tspans(desc_lines, 24, 78, 16).replace("@@P@@", prefix)
    proof_markup = _proof_tspans(proof_lines).replace("@@P@@", prefix)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_W}" height="{CARD_H}" viewBox="0 0 {CARD_W} {CARD_H}" role="img" aria-labelledby="{title_id} {desc_id}" data-link="{_esc(link)}">
<title id="{title_id}">{_esc(title)}</title>
<desc id="{desc_id}">{_esc(accessible)}</desc>
<style>{style}</style>
<rect x="0.5" y="0.5" width="639" height="259" rx="18" fill="{TILE_FILL}" stroke="{TILE_STROKE}" stroke-width="1"/>
<rect x="24" y="22" width="7" height="7" rx="1.5" fill="{LIME}"/>
<text class="{prefix}-tag" x="38" y="29">{_esc(tag)}</text>
<text class="{prefix}-foot" x="616" y="29" text-anchor="end">{_esc(footer)}</text>
<text class="{prefix}-title" x="24" y="56">{_esc(title)}</text>
{desc_markup}
<rect x="24" y="102" width="592" height="38" rx="10" fill="#101813" stroke="{HAIRLINE}"/>
<rect x="34" y="110" width="3" height="24" rx="1.5" fill="{LIME}"/>
{proof_markup}
<line x1="24" y1="147" x2="616" y2="147" stroke="{HAIRLINE}" stroke-width="1"/>
{viz_body}
</svg>
"""


def build_files(snapshot: dict) -> dict[str, str]:
    files: dict[str, str] = {
        "hero.svg": render_hero(),
        "stats.svg": render_stats(snapshot),
    }
    for project in PROJECTS:
        files[f"card-{project['slug']}.svg"] = render_card(project)
    return files


def write_assets(files: dict[str, str], assets_dir: Path = ASSETS_DIR) -> None:
    target_dir = Path(assets_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = target_dir / name
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)


def check_assets(files: dict[str, str], assets_dir: Path = ASSETS_DIR) -> list[str]:
    target_dir = Path(assets_dir)
    drifted: list[str] = []
    for name, expected in files.items():
        path = target_dir / name
        if not path.is_file():
            drifted.append(name)
            continue
        actual = path.read_text(encoding="utf-8")
        if actual != expected:
            drifted.append(name)
    return drifted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic SVG assets for the profile README."
    )
    parser.add_argument("--fetch", action="store_true", help="refresh data/profile.json from GitHub")
    parser.add_argument("--check", action="store_true", help="verify assets match the snapshot")
    args = parser.parse_args(argv)

    if args.fetch:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print(
                "error: --fetch requires a token in GITHUB_TOKEN or GH_TOKEN",
                file=sys.stderr,
            )
            return 2
        try:
            snapshot = fetch_snapshot(DEFAULT_LOGIN, token)
        except Exception as exc:
            print(f"error: fetch failed, snapshot left unchanged: {exc}", file=sys.stderr)
            return 1

        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(snapshot, sort_keys=True, indent=2) + "\n"
        with open(DATA_PATH, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(encoded)
        print(f"wrote {DATA_PATH.relative_to(ROOT)}")
    else:
        snapshot = load_snapshot()

    files = build_files(snapshot)

    if args.check:
        drifted = check_assets(files)
        if drifted:
            print("asset drift: " + ", ".join(drifted))
            return 1
        print(f"all {len(files)} assets match {DATA_PATH.relative_to(ROOT)}")
        return 0

    write_assets(files)
    for name in files:
        print(f"wrote {ASSETS_DIR.relative_to(ROOT) / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
