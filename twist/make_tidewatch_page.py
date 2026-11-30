"""Make the self-contained TideWatch diagnostics page for one station.

Inlines Highcharts, the month data from build_month.py, and both logos, so the
file runs offline (an incognito window with no network). Suitable for hosting
on the VIMS site and embedding in an iframe; add ?datum=NAVD (or MLLW) and
?units=m (or ft) to the URL to set the default view, e.g.
    TideWatch_diagnostics_SWPT.html?datum=NAVD

Usage:
  python tools/diagnostics/make_tidewatch_page.py --station SWPT \
      --months /tmp/diag_tw/2026-10 [more month dirs ...] \
      --highcharts stormsense/data/jslib/highcharts.js \
      --tw-logo logo.png --vims-logo vims.png --out TideWatch_diagnostics_SWPT.html
"""
import argparse
import base64
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def data_uri(path):
    return "data:image/png;base64," + base64.b64encode(open(path, "rb").read()).decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--station", required=True)
    ap.add_argument("--months", nargs="+", required=True, help="month output dirs from build_month.py")
    ap.add_argument("--highcharts", required=True)
    ap.add_argument("--tw-logo", required=True)
    ap.add_argument("--vims-logo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--body-only", action="store_true", help="omit the doctype/html wrapper (for an Artifact)")
    ap.add_argument("--label", help="the id the page shows (a station's new id; default --station)")
    ap.add_argument("--variant", default="", help="'standin': the page grades the GitHub stand-in forecasts")
    a = ap.parse_args()

    months = {}
    for d in a.months:
        sf = os.path.join(d, "data", f"{a.station}.json")
        if not os.path.exists(sf):  # station not built that month
            continue
        idx = json.load(open(os.path.join(d, "data", "index.json")))
        st = json.load(open(sf))
        months[idx["month"]] = {"built_utc": idx["built_utc"], "station": st,
                                "coverage": (idx.get("coverage") or {}).get(a.station)}
    label = a.label or a.station
    data = json.dumps({"station": label, "months": months}, separators=(",", ":"))

    body = open(os.path.join(HERE, "tidewatch_page_body.html")).read()
    if a.variant == "standin":  # same page, grading the GitHub stand-in instead of web4's Tidewatch
        body = (body.replace('TW:{name:"TideWatch f36"', 'TW:{name:"TideWatch f36 (GitHub stand-in)"')
                    .replace("stale = Tidewatch published nothing new", "stale = no stand-in build in that 6-hour cycle")
                    .replace("Forecasts scored against the gauge's own observations.</p>",
                             "Forecasts scored against the gauge's own observations.<br>"
                             "* GitHub stand-in: this page grades the GitHub stand-in forecast built in "
                             "parallel with web4's Tidewatch, not web4's own forecast.</p>"))
    # Tidewatch TIDE (Derek + Dave, 2026-11-29; formerly TWiST); heading carries the station id,
    # a stand-in marked only by * after the id, explained in the page footer (Derek 2026-11-30)
    title = f"{label}{'*' if a.variant == 'standin' else ''} Tidewatch Interactive Diagnostics Explorer"
    body = (body.replace("<h1>Forecast Diagnostics</h1>", f"<h1>{title}</h1>")
                .replace("__TITLE__", title)
                .replace("__TW_LOGO__", data_uri(a.tw_logo))
                .replace("__VIMS_LOGO__", data_uri(a.vims_logo))
                .replace("__HIGHCHARTS__", open(a.highcharts).read())
                .replace("__DATA__", data))
    if not a.body_only:
        body = "<!doctype html>\n<html lang=\"en\">\n<head>" + body.replace(
            "<meta charset=\"utf-8\">", "<meta charset=\"utf-8\">", 1)
        # head/body split: everything up to </style> stays in head
        body = body.replace("</style>\n", "</style>\n</head>\n<body>\n", 1) + "\n</body>\n</html>\n"
    with open(a.out, "w") as f:
        f.write(body)
    print(a.out, f"{os.path.getsize(a.out)/1e6:.1f} MB", "months:", sorted(months))


if __name__ == "__main__":
    main()
