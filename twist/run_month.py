"""Run the monthly TIDE build (Tidewatch Interactive Diagnostics Explorer,
formerly TWiST) inside the tidewatch_archive repo.

Downloads the month's archived captures from this repo's own releases
(archive-YYYY-MM and project-runs-YYYY-MM run tarballs, plus the first days
of the next month for the 30-day observation capture and late-month NWPS
issuances), extracts the Tidewatch f36 CSVs, 30-day observation CSVs and
NWPS stageflow files, builds the month's data with build_month.py, pulls
every previously built month from release twist-data, and writes one
self-contained tide_<station>.html per station holding all months (the
month dropdown opens on the newest), plus a zip and this month's
twist_data_<month>.tar.gz for release twist-data (the data tarball and
release names keep the old twist prefix so seeds and past months line up).

Observations: the gauge records from the StormSense observation archive
(obs_*.tar.xz on DerekLoftis/StormSense-archive) when GH_TOKEN can read that
repo, with Tidewatch 30-day CSVs filling anything earlier or missing;
otherwise Tidewatch's own 30-day records alone (aliased gauges then score
against Tidewatch's republished feed, not an independent record).

--variant standin builds the second TIDE: the same pages for the stations web4 publishes, grading
the GitHub stand-in forecasts (standin_<cycle>.tar.gz on site-YYYY-MM, built in parallel with web4 by
DerekLoftis/tidewatch_forecastmodel since 2026-11-29) instead of web4's. Its files carry "_standin":
tide_<st>_standin.html, tide_standin_all_stations.zip, twist_data_standin_YYYY-MM.tar.gz.

Usage (in GitHub Actions; needs gh and GH_TOKEN):
  python twist/run_month.py [--month YYYY-MM] [--work /tmp/twist] [--out out] [--variant standin]
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = "DerekLoftis/tidewatch_archive"
SS_REPO = "DerekLoftis/StormSense-archive"
CYC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2,4}Z$")


def sh(*cmd, ok=False):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode and not ok:
        sys.exit(f"command failed: {' '.join(cmd)}\n{r.stderr[-2000:]}")
    return r


def assets(repo, tag):
    r = sh("gh", "api", f"repos/{repo}/releases/tags/{tag}",
           "--jq", ".assets[] | [.id, .name] | @tsv", ok=True)
    if r.returncode:
        return []
    return [line.split("\t") for line in r.stdout.splitlines() if "\t" in line]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default="")
    ap.add_argument("--work", default="/tmp/twist")
    ap.add_argument("--out", default="out")
    ap.add_argument("--variant", default="", choices=["", "standin"])
    a = ap.parse_args()
    sb = a.variant == "standin"
    prefix = "standin" if sb else "site"  # archived builds graded as "Tidewatch" for site stations
    tag_data = "twist_data_standin_" if sb else "twist_data_"
    now = datetime.now(timezone.utc)
    month = a.month or (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    y, m = map(int, month.split("-"))
    nxt = f"{y + (m == 12)}-{m % 12 + 1:02d}"
    W = os.path.abspath(a.work)
    out = os.path.abspath(a.out)
    for d in ("tars", "x", "obs"):
        os.makedirs(os.path.join(W, d), exist_ok=True)
    os.makedirs(out, exist_ok=True)

    # ---- download this month's run tarballs (+ first 3 days of the next month)
    want, asset_lines = [], []
    for tag in (f"archive-{month}", f"project-runs-{month}"):
        for aid, name in assets(REPO, tag):
            asset_lines.append(f"{tag} {name}")
            if name.startswith("run_") or name.startswith("backfill_"):
                want.append((tag, aid, name))
    for aid, name in assets(REPO, f"archive-{nxt}"):
        asset_lines.append(f"archive-{nxt} {name}")
        if re.match(rf"run_{nxt}-0[123]T", name):
            want.append((f"archive-{nxt}", aid, name))
    open(os.path.join(W, "assets.txt"), "w").write(
        "\n".join(line for line in asset_lines
                  if re.search(r"(run_|backfill_)", line)) + "\n")
    print(len(want), "tarballs to fetch")
    for tag, aid, name in want:
        tar = os.path.join(W, "tars", name)
        if not os.path.exists(tar):
            with open(tar, "wb") as f:
                subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                                f"/repos/{REPO}/releases/assets/{aid}"], stdout=f, check=True)
        d = os.path.join(W, "x", name.replace(".tar.gz", "").replace(".tar.xz", ""))
        os.makedirs(d, exist_ok=True)
        flags = "-xJf" if name.endswith(".xz") else "-xzf"
        subprocess.run(["tar", flags, tar, "-C", d, "--wildcards",
                        "*_2018_f36_MLLW.csv", "--wildcards", "*_2018_30d_MLLW.csv",
                        "--wildcards", "*_stageflow.json.gz"],
                       capture_output=True)
        os.remove(tar)

    # flat tarballs (project captures): give their files a cycle directory
    for d in glob.glob(os.path.join(W, "x", "run_*")):
        loose = [p for p in glob.glob(os.path.join(d, "*_2018_f36_MLLW.csv"))]
        if loose:
            cyc = os.path.basename(d)[4:].replace("_project", "")
            cd = os.path.join(d, "cyc", cyc)
            os.makedirs(cd, exist_ok=True)
            for p in loose:
                os.rename(p, os.path.join(cd, os.path.basename(p)))

    # ---- archived site builds (stand-in stations' forecasts + 3-day obs)
    os.makedirs(os.path.join(W, "site"), exist_ok=True)
    for tag_month in (month, nxt):
        for aid, name in assets(REPO, f"site-{tag_month}"):
            m2 = re.match(prefix + r"_(.+)\.tar\.gz$", name)
            if not m2:
                continue
            if tag_month == nxt and not re.match(rf"{nxt}-0[123]T", m2.group(1)):
                continue
            tar = os.path.join(W, "tars", name)
            with open(tar, "wb") as f:
                subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                                f"/repos/{REPO}/releases/assets/{aid}"], stdout=f, check=True)
            subprocess.run(["tar", "-xzf", tar, "-C", os.path.join(W, "site"), "--wildcards",
                            "*_2018_f36_MLLW.csv", "--wildcards", "*_2018_3d_MLLW.csv"],
                           capture_output=True)
            os.remove(tar)
    if sb:  # stand-in forecasts reconstructed for the cycles before they were archived live
        # (tidewatch_forecastmodel tools/backfill_standins.py); a live archive of a cycle wins
        for tar in sorted(glob.glob(os.path.join(HERE, "data_seed", "standin_backfill_*.tar.xz"))):
            subprocess.run(["tar", "-xJf", tar, "-C", os.path.join(W, "site"), "--skip-old-files"], check=True)
    site_dirs = sorted(glob.glob(os.path.join(W, "site", "*")))
    print(len(site_dirs), "site capture dirs")

    # ---- observations: StormSense archive when reachable
    obs_dirs = []
    for tag_month in (month, nxt):
        got = assets(SS_REPO, f"obs-{tag_month}")
        for aid, name in got:
            if not name.startswith("obs_"):
                continue
            if tag_month == nxt and not re.match(rf"obs_{nxt}-0[123]\b", name):
                continue
            tar = os.path.join(W, "tars", name)
            with open(tar, "wb") as f:
                subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                                f"/repos/{SS_REPO}/releases/assets/{aid}"], stdout=f, check=True)
            subprocess.run(["tar", "-xJf", tar, "-C", os.path.join(W, "obs")], capture_output=True)
            os.remove(tar)
    if glob.glob(os.path.join(W, "obs", "**", "6min", "*.csv"), recursive=True):
        obs_dirs = [os.path.join(W, "obs")]
        print("observations: StormSense archive + Tidewatch 30d fallback")
    else:
        print("observations: Tidewatch 30d records only (no StormSense access)")

    # ---- previously built months, so pages accumulate: committed seeds win
    # over release twist-data for the months they carry - they are curated
    # builds a workflow run cannot reproduce (Sept 2026 needs the offline IEM
    # HML conversion; Oct 2026 used the StormSense gauge observations).
    # Delete a month's seed to let the release's tarball take over again.
    diag = os.path.join(W, "diag")
    os.makedirs(diag, exist_ok=True)
    seeded = set()
    for tar in sorted(glob.glob(os.path.join(HERE, "data_seed", tag_data + "*.tar.gz"))):
        mm = re.match(tag_data + r"(\d{4}-\d{2})\.tar\.gz$", os.path.basename(tar))
        if mm and mm.group(1) != month:
            subprocess.run(["tar", "-xzf", tar, "-C", diag], check=True)
            seeded.add(mm.group(1))
    for aid, name in assets(REPO, "twist-data"):
        mm = re.match(tag_data + r"(\d{4}-\d{2})\.tar\.gz$", name)
        if not mm or mm.group(1) == month or mm.group(1) in seeded:
            continue
        tar = os.path.join(W, "tars", name)
        with open(tar, "wb") as f:
            subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                            f"/repos/{REPO}/releases/assets/{aid}"], stdout=f, check=True)
        subprocess.run(["tar", "-xzf", tar, "-C", diag], check=True)
        os.remove(tar)

    # 30d directories: every extracted dir that holds 30d CSVs
    tw30 = sorted({os.path.dirname(p) for p in glob.glob(
        os.path.join(W, "x", "**", "*_2018_30d_MLLW.csv"), recursive=True)})
    print(len(tw30), "30-day capture dirs")

    meta = json.load(open(os.path.join(HERE, "stations_meta.json")))
    if sb:
        # the stations web4 publishes (graded from web4 in the first TIDE), now graded from the
        # GitHub stand-ins; GS01/GS02 have no stand-in (GreenStream needs a key)
        meta = {st: dict(m, site=True) for st, m in meta.items() if not m.get("site") and st not in ("GS01", "GS02")}
        mp = os.path.join(W, "meta_standin.json")
        json.dump(meta, open(mp, "w"))
    else:
        mp = os.path.join(HERE, "stations_meta.json")
    stations = ",".join(sorted(meta))
    repo_root = os.path.dirname(HERE)
    cmd = [sys.executable, os.path.join(HERE, "build_month.py"), "--month", month,
           "--stations", stations, "--tw", os.path.join(W, "x"),
           "--tw-index", os.path.join(repo_root, "data", "index", "tidewatch_f36"),
           "--nwps", os.path.join(W, "x"),
           "--nwps-index", os.path.join(repo_root, "data", "index", "nwps"),
           "--obs", obs_dirs[0] if obs_dirs else os.path.join(W, "none"),
           "--tw30", *tw30,
           "--site", *site_dirs, "--site-prefix", prefix,
           "--levels", os.path.join(HERE, "levels.json"),
           "--meta", mp,
           "--assets", os.path.join(W, "assets.txt"),
           "--models", "TW,NWS", "--out", os.path.join(diag, month)]
    subprocess.run(cmd, check=True, cwd=HERE)

    # the month's built data, published to release twist-data for later months
    subprocess.run(["tar", "-czf", os.path.join(out, f"{tag_data}{month}.tar.gz"),
                    "-C", diag, month], check=True)

    month_dirs = sorted(d for d in glob.glob(os.path.join(diag, "*"))
                        if os.path.exists(os.path.join(d, "data", "index.json")))
    print("months on the pages:", [os.path.basename(d) for d in month_dirs])
    # new station ids (Derek, 2026-11-29): a renamed station's page also under its new id, showing it
    renames = json.load(open(os.path.join(HERE, "id_renames.json")))["renames"]
    for st in sorted(meta):
        for label in [st] + ([renames[st]] if st in renames else []):
            page = os.path.join(out, f"tide_{label.lower().replace('-', '_')}{'_standin' if sb else ''}.html")
            subprocess.run([sys.executable, os.path.join(HERE, "make_tidewatch_page.py"),
                            "--station", st, "--label", label, "--months", *month_dirs,
                            "--highcharts", os.path.join(HERE, "highcharts.js"),
                            "--tw-logo", os.path.join(HERE, "branding", "tidewatch_logo.png"),
                            "--vims-logo", os.path.join(HERE, "branding", "vims_logo.png"),
                            "--variant", a.variant, "--out", page], check=True)
    z = os.path.join(out, "tide_standin_all_stations.zip" if sb else "tide_all_stations.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in sorted(glob.glob(os.path.join(out, "tide_*_standin.html" if sb else "tide_*.html"))):
            if not sb and p.endswith("_standin.html"):
                continue
            zf.write(p, os.path.basename(p))
    print("built", month, "->", out)


if __name__ == "__main__":
    main()
