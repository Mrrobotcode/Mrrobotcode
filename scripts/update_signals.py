from datetime import date, datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

OWNER = "Mrrobotcode"
ROOT = Path(__file__).resolve().parents[1]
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
    request = Request(
        url,
        headers={
            "User-Agent": "Mrrobotcode-profile-signals",
            "Accept-Language": "en-US",
        },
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
    }


def text(value, x, y, size=24, fill="#e9e7e1", **attrs):
    extra = " ".join(
        f'{k.replace("_", "-")}="{escape(str(v), quote=True)}"'
        for k, v in attrs.items()
    )
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{escape(str(value))}</text>'


def render(data, mobile=False):
    width, height = (600, 680) if mobile else (1200, 450)
    days = data["days"]
    total = sum(day["count"] for day in days)
    first = date.fromisoformat(days[0]["date"])
    last = date.fromisoformat(days[-1]["date"])
    start = first - timedelta(days=(first.weekday() + 1) % 7)
    body = text("GitHub / public signal", 30, 45, 27, "#ef4358")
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
  <rect width="{width}" height="{height}" fill="#090b0e"/>
  {body}
</svg>
"""


def update_alt(markdown, data, language):
    pattern = re.compile(
        r'(<img\b(?=[^>]*\bsrc="\./assets/signals\.svg")[^>]*\balt=")[^"]*(")',
        re.DOTALL,
    )
    if len(list(pattern.finditer(markdown))) != 1 or not data["days"]:
        raise ValueError("Expected one statistics image and a complete calendar.")
    total = sum(day["count"] for day in data["days"])
    first, last = data["days"][0]["date"], data["days"][-1]["date"]
    if language == "es":
        summary = (
            f'{data["repos"]} repositorios públicos, {data["stars"]} estrellas, '
            f'{data["followers"]} seguidores. {total} contribuciones entre {first} y {last}. '
            f'Actualizado {data["updated"]}, UTC-04.'
        )
    else:
        summary = (
            f'{data["repos"]} public repositories, {data["stars"]} stars, '
            f'{data["followers"]} followers. {total} contributions from {first} to {last}. '
            f'Updated {data["updated"]}, UTC-04.'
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
    }
    for filename, language in (("README.md", "es"), ("README.en.md", "en")):
        path = ROOT / filename
        output[path] = update_alt(path.read_text(encoding="utf-8"), data, language)
    for path, content in output.items():
        path.with_name(path.name + ".tmp").write_text(content, encoding="utf-8")
    for path in output:
        path.with_name(path.name + ".tmp").replace(path)
    print(f'Updated public signals for {OWNER}: {len(data["days"])} calendar days.')


if __name__ == "__main__":
    main()
