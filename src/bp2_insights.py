"""Import owner-supplied Instagram Insights and compare like ages and Berlin clock slots."""

import argparse
import csv
import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

from bp2_plan import TZ, export_report, instant, read, require, save

METRICS = (
    "views",
    "reach",
    "average_watch_seconds",
    "likes",
    "comments",
    "shares",
    "saves",
    "new_follows",
)


def ingest(ledger, source):
    for item in csv.DictReader(source):
        r = ledger["rows"][item["marker"]]
        require(
            r.get("buffer_id")
            and item["account"] == "@blinkpuzz"
            and item["source"] == "Instagram Insights",
            "Unverified Insights source",
        )
        url = item["instagram_url"]
        require(
            re.fullmatch(r"https://www\.instagram\.com/(?:reel|p)/[A-Za-z0-9_-]+/?", url),
            "Invalid Instagram permalink",
        )
        published = instant(item["instagram_time"])
        measured = instant(item["measured_at"])
        age = int(item["age_hours"])
        require(
            age in (48, 72) and abs((measured - published).total_seconds() / 3600 - age) <= 1,
            "Unequal measurement age",
        )
        require(
            not r.get("instagram_url") or r["instagram_url"] == url, "Instagram receipt conflict"
        )
        require(
            not any(x.get("instagram_url") == url for x in ledger["rows"].values() if x is not r),
            "Repeated Instagram permalink",
        )
        data = {}
        for k in METRICS:
            if item.get(k, "").strip():
                val = float(item[k]) if k == "average_watch_seconds" else int(item[k])
                require(math.isfinite(val) and val >= 0, "Invalid metric")
                data[k] = val
        require(bool(data), "Empty Insights record")
        old = r.setdefault("insights", {}).get(str(age))
        require(old is None or old == data, "Conflicting Insights at the same age")
        r.update(instagram_url=url, instagram_time=published.isoformat())
        r["insights"][str(age)] = data


def compare(report, out):
    groups = defaultdict(list)
    for r in csv.DictReader(report):
        if not r["instagram_url"] or not any(r[k] for k in METRICS):
            continue
        key = (r["series"], r["age_hours"], instant(r["planned_utc"]).astimezone(TZ).hour)
        for facet, category in (
            ("series", "all"),
            ("family", r["family"]),
            ("edition", r["edition"]),
        ):
            groups[(*key, facet, category)].append(r)
    writer = csv.writer(out)
    writer.writerow(
        [
            "series",
            "age_hours",
            "berlin_hour",
            "breakdown",
            "category",
            "measured_n",
            "mean_views",
            "mean_engagement_per_reach",
            "mean_watch_fraction",
            "interpretation",
        ]
    )
    for key, rows in sorted(groups.items()):
        means = []
        for k in ("views", "engagement_per_reach", "watch_fraction"):
            vals = [float(r[k]) for r in rows if r[k] != ""]
            means.append(round(mean(vals), 4) if vals else "")
        writer.writerow([*key, len(rows), *means, "descriptive only; three pilots per family"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("insights", type=Path)
    args = parser.parse_args()
    ledger = read(args.ledger)
    with args.insights.open() as f:
        ingest(ledger, f)
    save(args.ledger, ledger)
    report = args.ledger.with_name("tracking.csv")
    export_report(ledger, report)
    with (
        report.open() as src,
        args.ledger.with_name("comparisons.csv").open("w", newline="") as out,
    ):
        compare(src, out)
