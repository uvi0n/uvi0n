"""Rebuild the public uvi0n profile. Run with Python 3.11+ from the repo root."""
import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

OWNER = "uvi0n"
BUILDS = (".exe", ".zip", ".msi", ".msix", ".dmg", ".pkg", ".appimage", ".apk", ".deb", ".rpm")
PALETTE = {"slot": "#b29afb", "hub": "#54dcc3", "one": "#7adfff"}
OTHER = "#8192b1"
TZ = timezone(timedelta(hours=3))


def get(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "uvi0n-profile"}
    if token := os.getenv("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request("https://api.github.com/" + path, headers=headers)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def pages(path):
    for page in range(1, 10001):
        data = get(f"{path}?per_page=100&page={page}")
        if not isinstance(data, list):
            raise ValueError("Incomplete response")
        yield from data
        if len(data) < 100:
            return
    raise ValueError("Pagination limit reached")


def classify(name):
    """Classify by artifact, not by who initiated the download."""
    name = name.lower()
    if not name.endswith(BUILDS) or re.search(r"(?:^|[._-])(?:src|source|symbols|debug)(?:[._-]|$)", name):
        return "other"
    if re.search(r"(?:^|[._-])(?:update|updater|autoupdate)(?:[._-]|$)", name):
        return "update"
    return "app"


def totals(releases):
    counts = Counter()
    files = Counter()
    seen = set()
    for release in releases:
        for a in release["assets"]:
            if a["state"] != "uploaded" or a["id"] in seen:
                continue
            seen.add(a["id"])
            name, n = a["name"], a["download_count"]
            counts[classify(name)] += n
            files[name] += n
    return dict(downloads=counts["app"], updates=counts["update"], other=counts["other"], files=files)


def projects():
    result = []
    for repo in pages(f"users/{OWNER}/repos"):
        name = repo["name"]
        if (repo["private"] or repo["fork"] or repo["archived"] or repo["disabled"]
                or name.lower() in (OWNER, ".github")
                or repo["owner"]["login"].lower() != OWNER):
            continue
        if not re.fullmatch(r"[a-zA-Z0-9._-]+", name):
            raise ValueError("Unexpected repository name")
        releases = {}
        for r in pages(f"repos/{OWNER}/{name}/releases"):
            if not r["draft"] and r["published_at"]:
                releases[r["id"]] = r
        result.append(dict(name=name, stars=repo["stargazers_count"], **totals(releases.values()),
                           dates=[r["published_at"] for r in releases.values()]))
    if not result:
        raise ValueError("No public projects found, retaining previous profile")
    return result


def ranked(items):
    return sorted(items, key=lambda p: (-p["downloads"], -p["stars"], p["name"].lower()))


def label(x, y, value, size, color="#f0f5ff", weight=600, align="start"):
    return (f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
            f'font-family="Arial, Helvetica, sans-serif" font-weight="{weight}" '
            f'fill="{color}">{html.escape(str(value))}</text>')


def short(name, limit):
    return name if len(name) <= limit else name[:limit-1] + "…"


def plural(n, forms):
    if 11 <= n % 100 <= 14:
        return forms[2]
    return forms[0] if n % 10 == 1 else forms[1] if n % 10 in (2, 3, 4) else forms[2]


def card(p):
    name = p["name"]
    # A new repository can enter the top three without a custom illustration.
    artwork = Path("art", name.lower() + ".svg")
    if artwork.is_file():
        base = artwork.read_text(encoding="utf-8").split("</svg>")[0]
    else:
        base = ('<svg xmlns="http://www.w3.org/2000/svg" width="334" height="267" viewBox="0 0 334 267">'
                '<rect x="1" y="1" width="332" height="265" rx="19" fill="#121923" stroke="#2a3545"/>'
                '<rect x="2" y="2" width="330" height="145" rx="18" fill="#193371"/>'
                '<path d="M143 50l-27 24 27 24m48-48l27 24-27 24M175 40l-16 67" stroke="#99e2ff" '
                'stroke-width="8" stroke-linecap="round" fill="none"/>'
                + label(21, 184, short(name, 19), 23) + label(21, 214, "Репозиторий на GitHub", 17, "#b1bfd2"))
    d = p["downloads"]
    star = p["stars"]
    detail = f"{d:,}".replace(",", " ") + " " + plural(d, ("скачивание", "скачивания", "скачиваний"))
    return (base + label(21, 246, detail, 17, PALETTE.get(name.lower(), "#9fd8ff"))
            + label(311, 246, f"★ {star}", 17, "#cad8ec", 600, "end") + "</svg>\n")


def grid(items):
    events = sorted((date, p["name"]) for p in items for date in p["dates"])
    count = len(events)
    total = sum(p["downloads"] for p in items)
    updates = sum(p["updates"] for p in items)
    recent = events[-93:]
    by_name = Counter(name for _, name in recent)
    colors = {p["name"]: PALETTE.get(p["name"].lower(), ["#83c8ff", "#ad98ff", "#6ae7c3"][i])
              for i, p in enumerate(items[:3])}
    used = set()
    for name in colors:
        if colors[name] in used:
            colors[name] = next(c for c in ("#7adfff", "#b29afb", "#54dcc3", "#f7b7dc") if c not in used)
        used.add(colors[name])
    g = ['<svg xmlns="http://www.w3.org/2000/svg" width="1032" height="160" viewBox="0 0 1032 160">',
         '<rect x="1" y="1" width="1030" height="158" rx="18" fill="#111822" stroke="#293548"/>',
         '<path d="M142 32V128M382 32V128" stroke="#2a3749"/>',
         label(25, 77, count, 40 if count < 10000 else 29),
         label(25, 110, plural(count, ("релиз", "релиза", "релизов")), 19, "#aabbd2", 400),
         label(171, 62, f"{total:,}".replace(",", " "), 40 if total < 1000000 else 31),
         label(171, 94, plural(total, ("скачивание", "скачивания", "скачиваний")) + " сборок", 18, "#aabbd2", 400),
         label(171, 126, f"Обновления · {updates}", 16, "#86d9f9", 500)]
    title = "Релизы по проектам" if count <= 93 else "Последние 93 релиза"
    g.append(label(420, 32, title, 17, "#dfebfe"))
    if recent:
        dates = [datetime.fromisoformat(d).astimezone(TZ).strftime("%d.%m.%y") for d, _ in recent]
        period = dates[0] if dates[0] == dates[-1] else f"{dates[0]} — {dates[-1]}"
        g.append(label(1006, 32, period, 16, "#9cb2ca", 400, "end"))
    for j in range(93):
        col, row = divmod(j, 3)
        x, y = 420 + 19 * col, 48 + 19 * row
        active = j < len(recent)
        color = colors.get(recent[j][1], OTHER) if active else "#202e40"
        rect = f'x="{x}" y="{y}" width="15" height="15" rx="3"'
        shade = (0.72, 0.88, 1, 0.8)[(j + col // 2) % 4] if active else 1
        g.append(f'<rect {rect} fill="{color}" opacity="{shade}"/>')
        if active:
            g.append(f'<rect {rect} fill="#eaffff" opacity="0"><animate attributeName="opacity" '
                     f'values="0;.88;0;0" keyTimes="0;.02;.085;1" begin="-{5-col*.116:.3f}s" '
                     'dur="5s" repeatCount="indefinite"/></rect>')
    legend = [(colors[k], short(k, 9), by_name[k]) for k in colors if by_name[k]]
    other = sum(n for k, n in by_name.items() if k not in colors)
    if other:
        legend.append((OTHER, "Ещё", other))
    for j, (color, name, n) in enumerate(legend):
        x = 420 + j * (588 // len(legend))
        g.append(f'<rect x="{x}" y="125" width="11" height="11" rx="2" fill="{color}"/>')
        g.append(label(x+19, 137, f"{name}  {n}", 16, "#c8d6ed"))
    return "\n".join(g) + "\n</svg>\n"


def breakdown(items):
    labels = {"app": "Сборка", "update": "Обновление", "other": "Прочее"}
    rows = ["<details>", "<summary>Скачивания по файлам</summary>", "",
            "Счётчики GitHub Releases по всем опубликованным версиям. Повторные и автоматические загрузки тоже учитываются.",
            "В рейтинг входят только сборки приложений. Файлы обновлений, подписи, исходники и видео показаны отдельно.",
            "", "| Проект | Файл | Тип | Скачивания |", "|:--|:--|:--|--:|"]
    for p in items:
        name = p["name"]
        url = f"https://github.com/{OWNER}/{name}/releases"
        for filename, n in sorted(p["files"].items(), key=lambda pair: (-pair[1], pair[0])):
            safe = re.sub(r"[^a-zA-Z0-9._+() -]", "_", filename)
            rows.append(f"| [{name}]({url}) | `{safe}` | {labels[classify(filename)]} | {n} |")
    for key, title in [("downloads", "Сборки"), ("updates", "Обновления"), ("other", "Прочее")]:
        rows.append(f"| **{title}** | | | **{sum(p[key] for p in items)}** |")
    rows.extend(["", "</details>"])
    return "\n".join(rows)


def guide(items):
    """Keep the project directory independent of the download ranking."""
    descriptions = {
        "One": "музыка, быстрые действия и виджеты в верхней части экрана Windows",
        "Slot": "часы, погода, заметки и музыкальные виджеты на рабочем столе",
        "Unmute": "полные версии песен в Яндекс Музыке и Spotify",
        "Hub": "поиск приложений, установка и откат версий в Windows",
    }
    public = {p["name"]: p for p in items}
    lines = []
    for name, description in descriptions.items():
        if name not in public:
            continue
        url = f"https://github.com/{OWNER}/{name}"
        line = f"- **[{name}]({url})** — {description}."
        if public[name]["dates"]:
            line += f" [Релизы {name}]({url}/releases)"
        lines.append(line)
    if not lines:
        return ""
    return "## Выбрать приложение\n\n" + "\n".join(lines) + "\n\n"


def render(data):
    items = ranked(data)
    assets = {}

    def image(name, svg, alt, width):
        ET.fromstring(svg)
        assets[name] = svg
        version = hashlib.sha256(svg.encode()).hexdigest()[:12]
        return f'<img src="assets/{name}.svg?v={version}" alt="{html.escape(alt)}" width="{width}">'

    links = []
    for i, p in enumerate(items[:3], 1):
        name = p["name"]
        alt = f'{name} · загрузки сборок — {p["downloads"]} · звёзды — {p["stars"]}'
        img = image(f"project-{i}", card(p), alt, "32%")
        links.append(f'<a href="https://github.com/{OWNER}/{name}">{img}</a>')
    releases = sum(len(p["dates"]) for p in items)
    builds = sum(p["downloads"] for p in items)
    caption = f"Опубликовано релизов — {releases}. Скачиваний сборок — {builds}. Один пиксель на каждый из последних 93 релизов."
    stats = image("releases", grid(items), caption, "100%")
    readme = f'''<a href="https://t.me/uvi0n"><img src="assets/night.svg" width="100%" alt="uvi0n — приложения для Windows и macOS · Telegram @uvi0n"></a>

<img src="assets/stack.svg" width="100%" alt="C#, .NET, WPF, Rust, Python, XAML, Git">

{guide(items)}## Популярные проекты

<p align="center">
{"&nbsp;".join(links)}
</p>

{stats}

{breakdown(items)}
'''
    return readme, assets


if __name__ == "__main__":
    data = projects()
    readme, assets = render(data)
    for p in ranked(data)[:3]:
        print(p["name"], p["downloads"], len(p["dates"]))
    for name, svg in assets.items():
        Path("assets", name + ".svg").write_text(svg, encoding="utf-8", newline="\n")
    for i in range(len(data)+1, 4):
        Path(f"assets/project-{i}.svg").unlink(missing_ok=True)
    Path("README.md").write_text(readme, encoding="utf-8", newline="\n")
