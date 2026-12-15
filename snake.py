"""Animated public contribution calendar for a GitHub profile, without JavaScript."""
from datetime import date
import json
import os
import subprocess
import urllib.request
from xml.etree import ElementTree as ET


def calendar(login):
    query = """query($login:String!) {
      user(login:$login) { contributionsCollection { contributionCalendar {
        weeks { contributionDays { date contributionCount weekday } }
      } } }
    }"""
    body = json.dumps({"query": query, "variables": {"login": login}}).encode()
    if token := os.getenv("GH_TOKEN"):
        req = urllib.request.Request("https://api.github.com/graphql", data=body, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json",
            "User-Agent": "profile-public-calendar"})
        with urllib.request.urlopen(req, timeout=25) as response:
            result = json.load(response)
    else:
        result = json.loads(subprocess.check_output(
            ["gh", "api", "graphql", "--input", "-"], input=body))
    if result.get("errors"):
        raise ValueError("Calendar unavailable")
    weeks = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    if len(weeks) < 52:
        raise ValueError("Incomplete calendar")
    return weeks[-53:]


def route(days, columns):
    # Move through each column once. Visit its lit cells without doubling back.
    trail = []
    row = 3
    for x in range(columns):
        targets = [y for y in range(7) if days.get((x, y), 0)]
        if targets:
            low, high = min(targets), max(targets)
            goal = high if row <= low else low if row >= high else high
            if low < row < high:
                # Collect the nearer extreme first when entering between targets.
                goal = high if row-low < high-row else low
                first = low if goal == high else high
                trail.extend((x, y) for y in range(row, first, 1 if first > row else -1))
                row = first
        else:
            goal = (3, 3, 2, 1, 1, 2, 3, 3, 4, 5, 5, 4)[x % 12]
            if x+1 < columns:
                ahead = [y for y in range(7) if days.get((x+1, y), 0)]
                if ahead:
                    goal = min(ahead, key=lambda y: abs(y-row))
        step = 1 if goal >= row else -1
        trail.extend((x, y) for y in range(row, goal+step, step))
        row = goal
    return trail


def render(weeks):
    days = {(x, d["weekday"]): int(d["contributionCount"])
            for x, w in enumerate(weeks) for d in w["contributionDays"]}
    steps = route(days, len(weeks))
    assert {p for p, n in days.items() if n} <= set(steps)
    total = sum(days.values())
    start = date.fromisoformat(weeks[0]["contributionDays"][0]["date"])
    finish = date.fromisoformat(weeks[-1]["contributionDays"][-1]["date"])
    ticks = len(steps) + 22
    duration = f"{ticks * .118:.3f}s"
    def xy(x, y):
        return 22 + x*19, 62 + y*19

    text = 'font-family="Arial, Helvetica, sans-serif"'
    s = ['<svg xmlns="http://www.w3.org/2000/svg" width="1032" height="216" viewBox="0 0 1032 216">',
         f'<title>Активность на GitHub · {total} за год</title>',
         '<rect x="1" y="1" width="1030" height="214" rx="18" fill="#101825" stroke="#293548"/>',
         f'<text x="22" y="37" fill="#eaf3ff" {text} font-size="21" font-weight="bold">Активность на GitHub</text>',
         f'<text x="265" y="37" fill="#85e7ff" {text} font-size="21" font-weight="bold">{total}</text>',
         f'<text x="1008" y="37" text-anchor="end" fill="#a5b8d5" {text} font-size="16">{start:%d.%m.%y} — {finish:%d.%m.%y}</text>']
    for pos, n in days.items():
        x, y = xy(*pos)
        color = "#1e2b40" if not n else "#3d79dc" if n < 2 else "#688eff" if n < 4 else "#ab97ff" if n < 8 else "#4cf0cc"
        s.append(f'<rect x="{x}" y="{y}" width="15" height="15" rx="3.5" fill="#1e2b40"/>')
        if n:
            hit = steps.index(pos) + 2
            t = ";".join(f"{i/ticks:.6f}" for i in [0, hit-0.8, hit, hit+1, ticks-6, ticks-2, ticks])
            s.append(f'<rect x="{x}" y="{y}" width="15" height="15" rx="3.5" fill="{color}">'
                     f'<animate attributeName="opacity" values="1;1;1;0;0;1;1" keyTimes="{t}" '
                     f'begin="-1.7s" dur="{duration}" repeatCount="indefinite"/></rect>')
    # Each link follows the same timed route one frame after the next.
    points = [(-2, steps[0][1]), (-1, steps[0][1])] + steps + [
        (len(weeks)+i, steps[-1][1]) for i in range(3)]
    s.append('<defs><clipPath id="board"><rect x="18" y="54" width="996" height="145"/></clipPath></defs>')
    s.append('<g clip-path="url(#board)">')
    colors = ["#efffff", "#89f8ff", "#5fe3ff", "#48cbff", "#43afff", "#4995fe", "#5779e9", "#5c64c6", "#514c9c"]
    for i in reversed(range(len(colors))):
        frames = [points[0]]*i + points
        frames += [points[-1]]*(ticks+1-len(frames))
        values = ";".join(f"{x} {y}" for x,y in (xy(*p) for p in frames))
        x0, y0 = xy(*steps[min(len(steps)-1, 8-i)])
        s.append(f'<g transform="translate({x0} {y0})"><animateTransform attributeName="transform" '
                 f'type="translate" values="{values}" begin="-1.7s" dur="{duration}" repeatCount="indefinite"/>')
        inset = max(0, i-4)*0.72
        s.append(f'<rect x="{inset}" y="{inset}" width="{15-2*inset}" height="{15-2*inset}" '
                 f'rx="4" fill="{colors[i]}"/>')
        if i == 0:
            s.append('<rect x="-2" y="-2" width="19" height="19" rx="6" fill="#e0ffff"/>'
                     '<path d="M9 2h3v4H9zM9 9h3v4H9z" fill="#0b1b38"/>')
        s.append('</g>')
    s.append('</g></svg>')
    svg = "\n".join(s) + "\n"
    ET.fromstring(svg)
    return svg
