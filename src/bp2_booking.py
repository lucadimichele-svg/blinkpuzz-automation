"""Append confirmed receipts under a shared Buffer writer lock. No edit/delete API."""

import hashlib
import re
from datetime import datetime, timedelta, timezone

import requests

from bp2_plan import (
    BASE_URL,
    availability,
    localday,
    require,
    snapshot_guard,
    sync_receipts,
)
from bp2_queue_audit import instant


def public_bytes(meta, key, request=requests.get):
    path = meta[key]
    ext = "mp4" if key == "video" else "jpg"
    require(
        re.fullmatch(r"phase2/(pilots/[0-9]{2}-[a-z]+|stock/[a-f0-9]{64})\." + ext, path),
        "Unexpected Pages asset",
    )
    url = BASE_URL + path
    with request(url, stream=True, allow_redirects=False, timeout=(8, 35)) as response:
        mime = response.headers.get("Content-Type", "").split(";")[0].lower()
        require(
            response.status_code == 200
            and mime == ("video/mp4" if key == "video" else "image/jpeg"),
            "Hosted bytes or MIME unavailable",
        )
        checksum = hashlib.sha256()
        size = 0
        for part in response.iter_content(256 * 1024):
            size += len(part)
            require(size <= 40 * 1024 * 1024, "Unexpected asset size")
            checksum.update(part)
        require(
            size > 10000 and checksum.hexdigest() == meta[key + "_sha256"],
            "Public media checksum mismatch",
        )
    return url


def caption(m):
    if m["series"] == "legacy-v4":
        return m["caption"]
    return m["objective"] + "\n\nWatch the reveal.\n\nChallenge ID: " + m["marker"]


def book(
    ledger,
    fetch,
    persist,
    send,
    enabled,
    count,
    now_fn=lambda: datetime.now(timezone.utc),
    check=public_bytes,
):
    if not enabled:
        return []
    require(str(count) == "4", "Four-slot trial cadence is required")
    booked = []
    while len(booked) < 10:
        now = now_fn()
        snap = fetch()
        snapshot_guard(snap, now)
        sync_receipts(ledger, snap)
        persist(ledger)
        active = sum(p["active"] for p in snap["posts"])
        # An uncertain submission consumes room until a server receipt reconciles it.
        observed = {p["id"] for p in snap["posts"]}
        unseen = sum(
            r["booking"] == "intent"
            or (
                r["booking"] == "received"
                and r.get("buffer_id") not in observed
                and instant(r["due"]) > now
            )
            for r in ledger["rows"].values()
        )
        if active + unseen >= 10:
            return booked
        times, days = availability(snap, ledger)
        options = sorted(ledger["rows"].values(), key=lambda r: r["due"])
        candidate = None
        for r in options:
            due = instant(r["due"])
            if (
                r["booking"] != "unbooked"
                or r.get("hosting_error")
                or r["marker"] not in ledger["stock"]
            ):
                continue
            if (
                now + timedelta(minutes=7) < due <= now + timedelta(days=9)
                and due not in times
                and days[localday(r["due"])] < 4
            ):
                candidate = r
                break
        if not candidate:
            return booked
        r = candidate
        m = ledger["stock"][r["marker"]]
        try:
            url = check(m, "video")
            check(m, "cover")
        except (ValueError, requests.RequestException) as exc:
            r["hosting_error"] = type(exc).__name__
            persist(ledger)
            continue
        latest = fetch()
        snapshot_guard(latest, now_fn())
        require(latest["channel_id"] == snap["channel_id"], "Verified channel changed")
        if latest["posts"] != snap["posts"] or instant(r["due"]) <= now_fn() + timedelta(minutes=7):
            return booked
        text = caption(m)
        require(text.splitlines().count("Challenge ID: " + r["marker"]) == 1, "Unstable marker")
        r.update(booking="intent", intent_at=now.isoformat(), deployed_at=now.isoformat())
        persist(ledger)  # Must succeed durably before the first network mutation.
        result = send(snap["channel_id"], text, url, r["due"])
        require(
            result.get("id")
            and str(result.get("status", "")).lower()
            in {"scheduled", "buffer", "pending", "sending"}
            and instant(result.get("dueAt")) == instant(r["due"]),
            "Ambiguous createPost receipt",
        )
        require(
            result["id"] not in observed
            and not any(x.get("buffer_id") == result["id"] for x in options),
            "Duplicate Buffer receipt",
        )
        r.update(
            booking="received",
            buffer_id=result["id"],
            buffer_status=result["status"],
            buffer_due=result["dueAt"],
        )
        persist(ledger)
        booked.append(result["id"])
        # Demand read-after-write before another submission, even after a successful response.
        verified = fetch()
        snapshot_guard(verified, now_fn())
        require(
            sync_receipts(ledger, verified).get(r["marker"]) == result["id"],
            "Buffer booking awaits readback",
        )
    return booked
