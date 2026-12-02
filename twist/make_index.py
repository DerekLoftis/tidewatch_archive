"""Write the TIDE Pages site index from twist/stations_index.csv.

Stations are grouped by operator (NOAA, USGS, VDEM, StormSense, plus the
legacy aliased web4 feeds) in the VIMS website's order (Derek, 2026-12-02),
with a running number and a per-group number. A station the web4 Tidewatch
publishes links its web4-graded page in the Tidewatch column and its
"<ID> stand-in" page in the stand-in column; a station that exists only as
a GitHub stand-in sits in the stand-in column under its plain ID, leaving
the Tidewatch column blank until web4 adds it.

Usage: python twist/make_index.py --site <dir with tide_*.html> --out <file>
"""
import argparse
import csv
import html
import os

HERE = os.path.dirname(os.path.abspath(__file__))

GROUP_TITLES = {
    "NOAA": "NOAA Tide Gauges",
    "USGS": "USGS Tide Gauges",
    "VDEM": "VDEM Water Level Sensors",
    "StormSense": "StormSense Sensors (HRPDC, Newport News, Virginia Beach, VIMS, and Others)",
    "Legacy": "Legacy Web4 Feeds (Aliased Gauges)",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    rows = list(csv.DictReader(open(os.path.join(HERE, "stations_index.csv"))))
    out = []
    out.append('<!doctype html><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width, initial-scale=1">')
    out.append('<title>Tidewatch TIDE</title>')
    out.append('<style>table.idx{border-collapse:collapse}'
               'table.idx td,table.idx th{border:1px solid #e2e2e2;padding:3px 10px}'
               'table.idx td.g{border:none;padding-top:16px}</style>')
    out.append('<body style="font:16px/1.6 system-ui;max-width:860px;margin:2rem auto;padding:0 16px">')
    out.append('<h1>TIDE &mdash; Tidewatch Interactive Diagnostics Explorer</h1>')
    out.append('<p>One self-contained page per station, rebuilt after each monthly build. '
               '<a href="tide_all_stations.zip">Download all stations (zip)</a>.</p>')
    out.append('<p>Stations web4 publishes have a second page grading the GitHub stand-in '
               'forecast built in parallel with web4 since 29 Nov 2026 '
               '(<a href="tide_standin_all_stations.zip">zip</a>), so the two can be compared '
               'side by side. A station listed only in the stand-in column has no web4 '
               'Tidewatch forecast yet; its column fills in when web4 adds it.</p>')
    out.append('<table class="idx">')
    out.append('<tr><th style="text-align:right">#</th><th style="text-align:right">#</th>'
               '<th style="text-align:left">Station</th><th style="text-align:left">Name</th>'
               '<th style="text-align:left">Tidewatch (web4)</th>'
               '<th style="text-align:left">GitHub stand-in</th></tr>')

    total = 0
    group = None
    gnum = 0
    for r in rows:
        page = f"tide_{r['page']}.html"
        standin = f"tide_{r['page']}_standin.html"
        if not os.path.exists(os.path.join(a.site, page)):
            continue
        if r["group"] != group:
            group = r["group"]
            gnum = 0
            title = html.escape(GROUP_TITLES.get(group, group))
            out.append(f'<tr><td colspan="6" class="g"><strong>{title}</strong></td></tr>')
        total += 1
        gnum += 1
        sid = html.escape(r["id"])
        name = html.escape(r["name"])
        if r.get("owner"):
            name = f'({html.escape(r["owner"])}) {name}'
        if r["kind"] == "web4":
            tw = f'<a href="{page}">{sid}</a>'
            si = (f'<a href="{standin}">{sid} stand-in</a>'
                  if os.path.exists(os.path.join(a.site, standin)) else "")
        else:
            tw = ""
            si = f'<a href="{page}">{sid}</a>'
        out.append(f'<tr><td style="text-align:right;padding:0 8px">{total}</td>'
                   f'<td style="text-align:right;padding:0 8px">{gnum}</td>'
                   f'<td style="padding:0 8px">{sid}</td><td style="padding:0 8px">{name}</td>'
                   f'<td style="padding:0 8px">{tw}</td><td style="padding:0 8px">{si}</td></tr>')
    out.append('</table></body>')
    with open(a.out, "w") as f:
        f.write("\n".join(out) + "\n")
    print(a.out, total, "stations")


if __name__ == "__main__":
    main()
