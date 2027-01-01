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


def build_files(snapshot: dict) -> dict[str, str]:
    return {
        "hero.svg": render_hero(),
        "stats.svg": render_stats(snapshot),
    }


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
