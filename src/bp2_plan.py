"""Durable four-slot Berlin experiment and rolling production plan."""

import csv
import hashlib
import json
import os
from collections import Counter
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from bp2_queue_audit import instant

TZ = ZoneInfo("Europe/Berlin")
CLOCKS = (10, 14, 18, 21)
SERIES = "BP2-24-2026"
STATE = Path("state/blinkpuzz-phase2/ledger.json")
ALLOW = Path("config/blinkpuzz-phase2/pilots.json")
MEDIA = Path("docs/media")
BASE_URL = "https://lucadimichele-svg.github.io/blinkpuzz-automation/media/"
FAMILIES = ("laser", "maze", "search", "mismatch", "fit", "pipes", "gears", "shadow")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text())


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def semantic_id(family, board):
    """Normalize incidental pose, declaration order and free rotations before deduplication."""
    b = dict(board)
    if family == "laser":
        b["mirrors"] = sorted(b["mirrors"])
    elif family == "maze":
        b["passages"] = sorted(sorted(pair) for pair in b["passages"])
    elif family == "gears":
        b["wheels"] = sorted(b["wheels"])
    elif family == "search":
        b["specimens"] = [item[:2] for item in b["specimens"]]
    elif family == "fit":

        def canonical_ring(r):
            return min(r[i:] + r[:i] for i in range(len(r)))

        b["socket"] = canonical_ring(b["socket"])
        b["parts"] = [canonical_ring(part) for part in b["parts"]]
    elif family == "shadow":
        b["towers"] = [[max(column) for column in zip(*tower)] for tower in b["towers"]]
    data = json.dumps([family, b], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def checked_allowlist():
    require(
        sha(ALLOW) == "b681a9b4fcaf13e146b88a4211839a0f7934fed2f0b023f995dbc0035edfc254",
        "Reviewed release allowlist changed",
    )
    items = read(ALLOW)["pilots"]
    require(
        len(items) == 24 and len({r["puzzle_id"] for r in items}) == 24, "Incomplete pilot release"
    )
    for i, m in enumerate(items):
        f = FAMILIES[i % 8]
        name = f"{i + 1:02}-{f}"
        require(
            (m["family"], m["edition"], m["marker"]) == (f, i // 8, "BP2P-" + name),
            "Pilot identity mismatch",
        )
        for key, ext in [("video", "mp4"), ("cover", "jpg")]:
            require(
                m[key] == f"phase2/pilots/{name}.{ext}"
                and sha(MEDIA / m[key]) == m[key + "_sha256"],
                "Approved bytes differ",
            )
    return items


def clock(day, hour):
    return datetime.combine(day, time(hour), tzinfo=TZ).astimezone(timezone.utc).isoformat()


def localday(due):
    return instant(due).astimezone(TZ).date()


def snapshot_guard(snapshot, now):
    require(snapshot["account"] == "@blinkpuzz" and snapshot["channel_id"], "Wrong channel")
    age = (now - instant(snapshot["checked_at"])).total_seconds()
    require(-60 <= age <= 900, "Stale read-only queue")


def row(marker, series, due):
    return {
        "marker": marker,
        "series": series,
        "original_due": due,
        "due": due,
        "booking": "unbooked",
    }


def initialize(snapshot, now, pilots):
    snapshot_guard(snapshot, now)
    last = max(
        [now.astimezone(TZ).date()] + [localday(p["due"]) for p in snapshot["posts"] if p["active"]]
    )
    start = last + timedelta(days=1)
    ledger = {
        "version": 1,
        "experiment": SERIES,
        "start": str(start),
        "channel_id": snapshot["channel_id"],
        "rows": {},
        "stock": {},
    }
    it = iter(pilots)
    for day_no in range(8):
        day = start + timedelta(days=day_no)
        for j, h in enumerate(CLOCKS):
            due = clock(day, h)
            if j == day_no % 4:
                marker = "BP" + day.strftime("%Y%m%d")
                entry = row(marker, "legacy-v4", due)
            else:
                m = next(it)
                marker = m["marker"]
                entry = row(marker, m["series"], due)
                ledger["stock"][marker] = m
            ledger["rows"][marker] = entry
    return ledger


def align_before_first_booking(ledger, snap, now):
    """Move an untouched trial behind commitments added during media staging."""
    snapshot_guard(snap, now)
    require(ledger["channel_id"] == snap["channel_id"], "Channel identity changed")
    rows = ledger["rows"]
    if any(r["booking"] != "unbooked" or r["series"] == "phase2-fresh" for r in rows.values()):
        return ledger
    for p in snap["posts"]:
        r = rows.get(p["marker"])
        if not r:
            continue
        same_due = p["due"] and instant(p["due"]) == instant(r["due"])
        if r["series"] == "phase2-pilot" or not p["active"] or same_due:
            # Reconcile any possible trial receipt in place before considering a move.
            return ledger
    if not any(p["active"] and str(localday(p["due"])) >= ledger["start"] for p in snap["posts"]):
        return ledger
    # Rebuild from the immutable reviewed files. Public verification applies to the new inventory.
    return initialize(snap, now, checked_allowlist())


def sync_receipts(ledger, snap):
    require(ledger["channel_id"] == snap["channel_id"], "Channel identity changed")
    known = {}
    for p in snap["posts"]:
        k = p["marker"]
        if k not in ledger["rows"]:
            continue
        require(k not in known, "Duplicate Buffer Challenge ID")
        r = ledger["rows"][k]
        require(
            p["due"] and instant(p["due"]) == instant(r["due"]),
            f"Challenge ID already used at another time: {k}",
        )
        require(
            not r.get("buffer_id") or r["buffer_id"] == p["id"], "Buffer receipt identity changed"
        )
        require(p["status"] != "draft", "Marker belongs to an existing draft")
        r.update(
            booking="received", buffer_id=p["id"], buffer_status=p["status"], buffer_due=p["due"]
        )
        known[k] = p["id"]
    return known


def availability(snap, ledger):
    times = set()
    days = Counter()
    markers = set()
    for p in snap["posts"]:
        if p["marker"]:
            markers.add(p["marker"])
        if p["due"] and (p["active"] or p["status"] in ("sent", "published")):
            t = instant(p["due"])
            times.add(t)
            days[t.astimezone(TZ).date()] += 1
    for r in ledger["rows"].values():
        if r["booking"] != "unbooked" and r["marker"] not in markers:
            t = instant(r["due"])
            times.add(t)
            days[t.astimezone(TZ).date()] += 1
    return times, days


def repair(ledger, snap, now):
    """Only move local, never submitted reservations. Preserve the originally assigned clock."""
    times, days = availability(snap, ledger)
    rows = sorted(ledger["rows"].values(), key=lambda r: r["due"])
    moved = []
    for r in rows:
        if r["booking"] != "unbooked":
            continue
        t = instant(r["due"])
        day = localday(r["due"])
        if t <= now + timedelta(minutes=7) or t in times or days[day] >= 4:
            moved.append(r)
            continue
        times.add(t)
        days[day] += 1
    for r in moved:
        first = max(now.astimezone(TZ).date(), localday(r["due"]))
        hour = instant(r["original_due"]).astimezone(TZ).hour
        for offset in range(370):
            day = first + timedelta(days=offset)
            v = clock(day, hour)
            t = instant(v)
            if t > now + timedelta(minutes=7) and t not in times and days[day] < 4:
                r["due"] = v
                days[day] += 1
                times.add(t)
                break
        else:
            raise ValueError("No safe later trial slot")


def rolling_slots(ledger, now, days=3):
    require(3 <= days <= 7, "Stock must span three to seven days")
    trial_end = max(
        localday(r["due"]) for r in ledger["rows"].values() if r["series"] != "phase2-fresh"
    )
    first = max(trial_end + timedelta(days=1), now.astimezone(TZ).date())
    reserved = {instant(r["due"]) for r in ledger["rows"].values()}
    for i in range(days):
        for h in CLOCKS:
            due = clock(first + timedelta(days=i), h)
            t = instant(due)
            if t not in reserved and t > now + timedelta(minutes=7):
                yield due


def export_report(ledger, path):
    fields = "experiment_id,series,marker,episode,puzzle_id,seed,edition,family,video_sha256,source_url,original_utc,planned_utc,planned_berlin,generated,deployed_at,buffer_post_id,buffer_status,buffer_due,instagram_url,instagram_time,age_hours,views,reach,average_watch_seconds,duration,likes,comments,shares,saves,new_follows,engagement_per_reach,watch_fraction".split(
        ","
    )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as out:
        writer = csv.DictWriter(out, fields)
        writer.writeheader()
        for r in sorted(ledger["rows"].values(), key=lambda r: r["due"]):
            m = ledger["stock"].get(r["marker"], {})
            for age in (48, 72):
                insight = r.get("insights", {}).get(str(age), {})
                data = {
                    k: m.get(k)
                    for k in (
                        "episode",
                        "puzzle_id",
                        "seed",
                        "edition",
                        "family",
                        "video_sha256",
                        "duration",
                    )
                }
                data.update(
                    experiment_id=SERIES,
                    series=r["series"],
                    marker=r["marker"],
                    original_utc=r["original_due"],
                    planned_utc=r["due"],
                    planned_berlin=instant(r["due"]).astimezone(TZ).isoformat(),
                    generated=bool(m),
                    deployed_at=r.get("deployed_at"),
                    buffer_post_id=r.get("buffer_id"),
                    buffer_status=r.get("buffer_status"),
                    buffer_due=r.get("buffer_due"),
                    age_hours=age,
                    source_url=BASE_URL + m["video"] if m else None,
                    instagram_url=r.get("instagram_url"),
                    instagram_time=r.get("instagram_time"),
                )
                data.update(insight)
                if insight.get("reach") and all(
                    k in insight for k in ("likes", "comments", "shares", "saves")
                ):
                    data["engagement_per_reach"] = (
                        sum(insight[k] for k in ("likes", "comments", "shares", "saves"))
                        / insight["reach"]
                    )
                if m.get("duration") and "average_watch_seconds" in insight:
                    data["watch_fraction"] = insight["average_watch_seconds"] / m["duration"]
                writer.writerow(data)
