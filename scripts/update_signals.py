from base64 import b64encode
from datetime import date, datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from math import cos, pi, sin
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

OWNER = "Mrrobotcode"
ROOT = Path(__file__).resolve().parents[1]
WALLPAPER = ROOT / "assets" / "wallpaper"
COLORS = ("#22272f", "#54222c", "#8d2c3c", "#c43b50", "#f26677")


class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.counts = {}
        self.tip_id = None
        self.tip_parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            day = date.fromisoformat(attrs["data-date"])
            self.cells[attrs["id"]] = {
                "date": day.isoformat(),
                "level": max(0, min(4, int(attrs.get("data-level", 0)))),
            }
        if tag == "tool-tip":
            self.tip_id = attrs.get("for")
            self.tip_parts = []

    def handle_data(self, data):
        if self.tip_id:
            self.tip_parts.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tip_id:
            match = re.match(
                r"\s*(No|[\d,]+) contributions?\b", "".join(self.tip_parts)
            )
            if match:
                self.counts[self.tip_id] = (
                    0 if match[1] == "No" else int(match[1].replace(",", ""))
                )
            self.tip_id = None


def parse_calendar(markup):
    parser = CalendarParser()
    parser.feed(markup)
    if not parser.cells or any(key not in parser.counts for key in parser.cells):
        raise ValueError("The public contribution calendar is missing or incomplete.")
    return sorted(
        [{**cell, "count": parser.counts[key]} for key, cell in parser.cells.items()],
        key=lambda day: day["date"],
    )


def get(url, as_json=True):
    headers = {
        "User-Agent": "Mrrobotcode-profile-signals",
        "Accept-Language": "en-US",
    }
    address = urlsplit(url)
    token = os.environ.get("GH_TOKEN")
    if token and address.scheme == "https" and address.netloc == "api.github.com":
        headers["Authorization"] = "Bearer " + token
    request = Request(
        url,
        headers=headers,
    )
    with urlopen(request, timeout=30) as response:
        content = response.read().decode("utf-8")
    return json.loads(content) if as_json else content


def collect():
    user = get(f"https://api.github.com/users/{OWNER}")
    repos, page = [], 1
    while True:
        batch = get(
            f"https://api.github.com/users/{OWNER}/repos?per_page=100&page={page}"
        )
        if not isinstance(batch, list):
            raise ValueError("GitHub did not return a public repository list.")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    calendar = get(f"https://github.com/users/{OWNER}/contributions", as_json=False)
    return {
        "repos": len(repos),
        "stars": sum(repo["stargazers_count"] for repo in repos),
        "followers": user["followers"],
        "updated": datetime.now(timezone(timedelta(hours=-4))).date().isoformat(),
        "days": parse_calendar(calendar),
        "languages": collect_languages(repos),
    }


def collect_languages(repos):
    totals = {}
    for repo in repos:
        if repo.get("fork"):
            continue
        languages = get(
            f'https://api.github.com/repos/{OWNER}/{repo["name"]}/languages'
        )
        if not isinstance(languages, dict) or any(
            not isinstance(value, int) or value < 0 for value in languages.values()
        ):
            raise ValueError("GitHub returned incomplete language statistics.")
        for language, amount in languages.items():
            if amount:
                totals[language] = totals.get(language, 0) + amount
    return dict(sorted(totals.items(), key=lambda pair: (-pair[1], pair[0])))


def text(value, x, y, size=24, fill="#e9e7e1", **attrs):
    extra = " ".join(
        f'{k.replace("_", "-")}="{escape(str(v), quote=True)}"'
        for k, v in attrs.items()
    )
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{escape(str(value))}</text>'


def language_rows(data):
    amounts = sorted(
        data.get("languages", {}).items(), key=lambda pair: (-pair[1], pair[0])
    )
    total = sum(amount for _, amount in amounts)
    if not total:
        return []
    rows = amounts[:7]
    if len(amounts) > 7:
        rows.append(("Other", sum(amount for _, amount in amounts[7:])))
    return [(name, amount / total) for name, amount in rows]


def percentage(fraction):
    return "<0.1%" if 0 < fraction < 0.001 else f"{fraction * 100:.1f}%"


def render_wallpaper(panel, width, height, mobile):
    suffix = "-mobile" if mobile else ""
    path = WALLPAPER / f"{panel}{suffix}.webp"
    data = b64encode(path.read_bytes()).decode("ascii")
    background = f'<rect width="{width}" height="{height}" fill="#090b10"/>'
    shade = ".62" if panel == "signals" else ".54"
    if panel == "languages" and not mobile:
        image = (
            f'<image x="400" width="800" height="{height}" '
            f'href="data:image/webp;base64,{data}" preserveAspectRatio="xMidYMid slice"/>'
        )
        background += """
  <defs>
    <linearGradient id="portrait-shade">
      <stop offset="27%" stop-color="#090b10"/>
      <stop offset="68%" stop-color="#090b10" stop-opacity=".66"/>
      <stop offset="100%" stop-color="#090b10" stop-opacity=".20"/>
    </linearGradient>
  </defs>"""
        shade = ""
        fill = "url(#portrait-shade)"
    else:
        image = (
            f'<image width="{width}" height="{height}" '
            f'href="data:image/webp;base64,{data}" preserveAspectRatio="xMidYMid slice"/>'
        )
        fill = "#090b10"
    opacity = f' opacity="{shade}"' if shade else ""
    scrim = f'<rect width="{width}" height="{height}" fill="{fill}"{opacity}/>'
    return "\n  ".join((background, image, scrim))


def radar_plot(rows, width, mobile):
    cx, cy = (300, 310) if mobile else (600, 365)
    radius = 126 if mobile else 185
    angles = [2 * pi * index / len(rows) - pi / 2 for index in range(len(rows))]

    def point(angle, fraction):
        return cx + radius * fraction * cos(angle), cy + radius * fraction * sin(angle)

    def points(coordinates):
        return " ".join(f"{x:.2f},{y:.2f}" for x, y in coordinates)

    body = []
    for scale in (0.25, 0.5, 0.75, 1.0):
        ring = points(point(angle, scale) for angle in angles)
        if len(rows) >= 3:
            body.append(
                f'<polygon points="{ring}" fill="none" stroke="#6b607d" stroke-opacity=".74"/>'
            )
        else:
            body.append(
                f'<circle cx="{cx}" cy="{cy}" r="{radius * scale}" fill="none" stroke="#6b607d" stroke-opacity=".74"/>'
            )
    for angle in angles:
        x, y = point(angle, 1)
        body.append(
            f'<path d="M{cx} {cy}L{x:.2f} {y:.2f}" stroke="#6b607d" stroke-opacity=".74"/>'
        )

    samples = [point(angle, value) for angle, (_, value) in zip(angles, rows)]
    if len(samples) >= 3:
        body.append(
            f'<polygon points="{points(samples)}" fill="#9f77d8" fill-opacity=".26" '
            'stroke="#bf9aef" stroke-width="2.4" stroke-linejoin="round"/>'
        )
    for (x, y), (name, value) in zip(samples, rows):
        if len(samples) < 3:
            body.append(
                f'<path d="M{cx} {cy}L{x:.2f} {y:.2f}" stroke="#bf9aef" stroke-width="2"/>'
            )
        body.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4.5" fill="#d8b8fc">'
            f"<title>{escape(name)}: {escape(percentage(value))}</title></circle>"
        )
    for angle, (name, value) in zip(angles, rows):
        x, y = point(angle, 1.19)
        anchor = "middle"
        available = width - 64
        if cos(angle) > 0.25:
            anchor = "start"
            available = width - x - 18
        elif cos(angle) < -0.25:
            anchor = "end"
            available = x - 18
        name_size = min(24 if mobile else 25, int(available / max(1, len(name) * 0.61)))
        body.append(text(name, round(x), round(y - 3), name_size, text_anchor=anchor))
        body.append(
            text(
                percentage(value),
                round(x),
                round(y + 24),
                23,
                "#d8b8fc",
                text_anchor=anchor,
            )
        )
    return "\n  ".join(body)


def render_languages(data, mobile=False):
    rows = language_rows(data)
    width = 600 if mobile else 1200
    height = (530 if mobile else 650) if rows else 235
    body = text("Language mix", 30, 47, 27)
    body += text(
        "Public, non-fork repositories / code bytes",
        30,
        83,
        20 if mobile else 21,
        "#a5a6ae",
    )
    if rows:
        body += f'<path d="M30 104H{width - 30}" stroke="#34373e"/>'
        body += radar_plot(rows, width, mobile)
        body += text("Radius: 0–100%", 30, height - 24, 18, "#a5a6ae")
    else:
        body += text("No public language data yet.", 30, 148, 24, "#a5a6ae")
    if data.get("updated"):
        body += text(
            "Updated " + data["updated"],
            width - 30,
            height - 24,
            18,
            "#a5a6ae",
            text_anchor="end",
        )
    summary = (
        ", ".join(name + " " + percentage(value) for name, value in rows)
        or "No public language data yet."
    )
    body = body.replace("><", ">\n  <")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">Public code / language mix</title>
  <desc id="desc">Radar chart of code bytes reported by GitHub across public non-fork repositories: {escape(summary)}</desc>
  <style>text {{ font-family: ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, monospace; }}</style>
  {render_wallpaper("languages", width, height, mobile)}
  {body}
</svg>
"""


def render(data, mobile=False):
    width, height = (600, 680) if mobile else (1200, 450)
    days = data["days"]
    total = sum(day["count"] for day in days)
    first = date.fromisoformat(days[0]["date"])
    last = date.fromisoformat(days[-1]["date"])
    start = first - timedelta(days=(first.weekday() + 1) % 7)
    body = text("GitHub / public signal", 30, 45, 25, "#ef4358")
    metrics = [
        ("Public repos", data["repos"]),
        ("Stars", data["stars"]),
        ("Followers", data["followers"]),
    ]
    for i, (caption, value) in enumerate(metrics):
        x = 30 + i * (191 if mobile else 395)
        body += text(value, x, 117, 52)
        body += text(caption, x, 153, 23 if mobile else 22, "#a5a6ae")
    body += text(
        f"{total} contributions / profile calendar", 30, 206, 22 if mobile else 23
    )
    for day in days:
        offset = (date.fromisoformat(day["date"]) - start).days
        week, weekday = divmod(offset, 7)
        if mobile:
            block, column = divmod(week, 27)
            x, y, size = 31 + column * 20, 243 + block * 187 + weekday * 20, 15
        else:
            x, y, size = 37 + week * 21, 237 + weekday * 21, 16
        tip = f'{day["date"]}: {day["count"]} contributions'
        body += f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="2" fill="{COLORS[day["level"]]}"><title>{escape(tip)}</title></rect>'
    if mobile:
        body += text(first.isoformat(), 30, 405, 19, "#a5a6ae")
        body += text(last.isoformat(), 570, 591, 19, "#a5a6ae", text_anchor="end")
        body += text("Source: GitHub public profile + REST API", 30, 631, 19, "#a5a6ae")
        body += text("Updated " + data["updated"] + " / UTC−04", 30, 661, 19, "#a5a6ae")
    else:
        body += text(first.isoformat(), 30, 414, 19, "#a5a6ae")
        body += text(
            "GitHub public profile + REST API / " + data["updated"],
            1170,
            414,
            19,
            "#a5a6ae",
            text_anchor="end",
        )
    body = body.replace("><", ">\n  <")
    description = f'{data["repos"]} public repositories, {data["stars"]} stars, {data["followers"]} followers. {total} contributions shown on the public profile from {first} to {last}. Updated {data["updated"]}, UTC-04. Counts are GitHub data, not proficiency ratings.'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">Mrrobotcode / GitHub signal</title>
  <desc id="desc">{escape(description)}</desc>
  <style>
    text {{ font-family: ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, monospace; }}
    @media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
  </style>
  {render_wallpaper("signals", width, height, mobile)}
  {body}
</svg>
"""


def update_alt(markdown, data):
    pattern = re.compile(
        r'(<img\b(?=[^>]*\bsrc="\./assets/signals\.svg")[^>]*\balt=")[^"]*(")',
        re.DOTALL,
    )
    if len(list(pattern.finditer(markdown))) != 1 or not data["days"]:
        raise ValueError("Expected one statistics image and a complete calendar.")
    total = sum(day["count"] for day in data["days"])
    first, last = data["days"][0]["date"], data["days"][-1]["date"]
    summary = (
        f'{data["repos"]} public repositories, {data["stars"]} stars, '
        f'{data["followers"]} followers. {total} contributions from {first} to {last}. '
        f'Updated {data["updated"]}, UTC-04.'
    )
    return pattern.sub(
        lambda match: match[1] + escape(summary, quote=True) + match[2], markdown
    )


def update_language_alt(markdown, data):
    pattern = re.compile(
        r'(<img\b(?=[^>]*\bsrc="\./assets/languages\.svg")[^>]*\balt=")[^"]*(")',
        re.DOTALL,
    )
    if len(list(pattern.finditer(markdown))) != 1:
        raise ValueError("Expected one language distribution image.")
    shares = ", ".join(
        name + " " + percentage(value) for name, value in language_rows(data)
    )
    summary = (
        "Public non-fork code by GitHub-reported bytes: " + shares
        if shares
        else "No public language data yet."
    )
    return pattern.sub(
        lambda match: match[1] + escape(summary, quote=True) + match[2], markdown
    )


def main():
    data = collect()
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    output = {
        assets / "signals.svg": render(data),
        assets / "signals-mobile.svg": render(data, mobile=True),
        assets / "signals.json": json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        assets / "languages.svg": render_languages(data),
        assets / "languages-mobile.svg": render_languages(data, mobile=True),
    }
    readme = ROOT / "README.md"
    output[readme] = update_language_alt(
        update_alt(readme.read_text(encoding="utf-8"), data), data
    )
    for path, content in output.items():
        path.with_name(path.name + ".tmp").write_text(content, encoding="utf-8")
    for path in output:
        path.with_name(path.name + ".tmp").replace(path)
    print(f'Updated public signals for {OWNER}: {len(data["days"])} calendar days.')


if __name__ == "__main__":
    main()
