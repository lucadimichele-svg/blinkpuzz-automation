"""Replace only unsent scheduled @blinkpuzz Reels with verified Phase 2 pilots.

Requires the existing exact-account Buffer secret, an audited main branch, and
an explicit one-shot flag. Does not delete posts or alter other channels.
"""
import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from bp2_booking import public_bytes
from bp2_flags import operation
from bp2_live import commit
from bp2_plan import STATE, TZ, clock, read, require
from bp2_queue_audit import instant, queue_rows
from publish import discover_blinkpuzz, gql

OLD = re.compile(r"BP20[0-9]{6}(?:N1)?")
MIN_NOTICE = timedelta(minutes=55)
HOURS = (10, 14, 18, 21)
DETAILS = """channelId channelService allowedActions schedulingType shareMode
metadata { __typename ... on InstagramPostMetadata { type shouldShareToFeed } }
assets { source mimeType }"""
EDIT = """mutation UpdateScheduled($input: EditPostInput!) {
 editPost(input:$input) {
  ... on PostActionSuccess {
   post { id text dueAt status channelId assets { source mimeType } }
  }
  ... on MutationError { message }
 }
}"""


def snapshot(token):
    org, channel = discover_blinkpuzz(token)
    query = """query Posts($org:OrganizationId!,$channel:ChannelId!,$cursor:String) {
      posts(first:100,after:$cursor,input:{organizationId:$org,filter:{channelIds:[$channel]}}) {
        edges { node { id text status dueAt EXTRA } }
        pageInfo { hasNextPage endCursor }
      }
    }""".replace("EXTRA", DETAILS)
    posts, cursor, seen = [], None, set()
    for _ in range(20):
        data = gql(query, token, {"org": org, "channel": channel, "cursor": cursor})["posts"]
        posts.extend(edge["node"] for edge in data["edges"])
        if not data["pageInfo"]["hasNextPage"]:
            break
        cursor = data["pageInfo"]["endCursor"]
        require(cursor and cursor not in seen, "Incomplete Buffer pagination")
        seen.add(cursor)
    else:
        raise RuntimeError("Too many Buffer pages to verify safely")
    entries = queue_rows(posts)
    for entry, raw in zip(entries, posts, strict=True):
        require(raw["channelId"] == channel and str(raw["channelService"]).lower() == "instagram",
                "Unexpected account in Buffer results")
        for key in ("allowedActions", "schedulingType", "shareMode", "metadata", "assets"):
            entry[key] = raw[key]
    return {"account": "@blinkpuzz", "channel_id": channel,
            "checked_at": datetime.now(timezone.utc).isoformat(), "posts": entries}


def eligible(p, now):
    return (
        p["status"] == "scheduled" and p["active"] and
        bool(OLD.fullmatch(p["marker"] or "")) and
        instant(p["due"]) > now + MIN_NOTICE and
        "updatePost" in p["allowedActions"] and
        str(p["schedulingType"]).lower() == "automatic" and
        str(p["shareMode"]).lower() in ("customscheduled", "addtoqueue") and
        isinstance(p["metadata"], dict) and
        p["metadata"].get("__typename") == "InstagramPostMetadata" and
        str(p["metadata"].get("type")).lower() == "reel" and
        len(p["assets"]) == 1 and
        p["assets"][0].get("mimeType") == "video/mp4"
    )


def caption(meta):
    return meta["objective"] + "\n\nWatch the reveal.\n\nChallenge ID: " + meta["marker"]


def pending(ledger):
    return sorted(
        ((marker, row) for marker, row in ledger["rows"].items()
         if row["series"] == "phase2-pilot" and row["booking"] == "unbooked"),
        key=lambda item: item[1]["due"],
    )


def reconcile(ledger, snap):
    by_id = {p["id"]: p for p in snap["posts"]}
    changed = False
    for marker, row in ledger["rows"].items():
        if row["booking"] != "intent" or not row.get("replacement_buffer_id"):
            continue
        post = by_id.get(row["replacement_buffer_id"])
        require(post and post["marker"] == marker,
                "Unconfirmed previous edit; refuse blind replay")
        require(instant(post["due"]) == instant(row["due"]),
                "Post schedule changed unexpectedly")
        row.update(booking="received", buffer_id=post["id"],
                   buffer_due=post["due"], buffer_status=post["status"])
        changed = True
    if changed:
        commit(ledger)


def replan(ledger, snap, now):
    """Reuse old slots when already booked; fill remaining days to max four Reels."""
    if ledger.get("immediate_replanned_at"):
        return
    for marker, row in list(ledger["rows"].items()):
        if row["series"] == "legacy-v4":
            require(row["booking"] == "unbooked", "Cannot remove confirmed control post")
            ledger["rows"].pop(marker)
            ledger["stock"].pop(marker, None)
    taken, day_load = set(), Counter()
    for p in snap["posts"]:
        if p["active"] and p["due"]:
            moment = instant(p["due"])
            taken.add(moment)
            day_load[moment.astimezone(TZ).date()] += 1
    present = {p["id"] for p in snap["posts"]}
    for row in ledger["rows"].values():
        if row["booking"] in ("received", "intent") and row.get("buffer_id") not in present:
            moment = instant(row["due"])
            if moment not in taken:
                taken.add(moment)
                day_load[moment.astimezone(TZ).date()] += 1
    remaining = sorted(
        ((marker, row) for marker, row in ledger["rows"].items()
         if row["booking"] == "unbooked"),
        key=lambda item: (item[1]["series"] == "phase2-fresh", item[1]["due"]),
    )
    for marker, row in remaining:
        chosen = None
        for offset in range(60):
            day = now.astimezone(TZ).date() + timedelta(days=offset)
            if day_load[day] >= 4:
                continue
            for hour in HOURS:
                candidate = instant(clock(day, hour))
                if candidate > now + MIN_NOTICE and candidate not in taken:
                    chosen = candidate
                    break
            if chosen:
                break
        require(chosen is not None, "No available safe trial slot")
        row["original_due"] = row["due"] = chosen.isoformat()
        taken.add(chosen)
        day_load[chosen.astimezone(TZ).date()] += 1
    ledger["immediate_replanned_at"] = now.isoformat()
    ledger["start"] = str(min(instant(row["due"]).astimezone(TZ).date()
                              for row in ledger["rows"].values()))


def migrate(token, now_fn=lambda: datetime.now(timezone.utc)):
    require(os.getenv("GITHUB_REF") == "refs/heads/main", "Trusted main only")
    flags = operation()
    require(flags == {"pilot": "true", "generate": "true", "daily": "4"},
            "Phase 2 must be fully enabled")
    require(os.getenv("AUTO_PUBLISH", "").lower() == "true", "Publishing disabled")
    require(os.getenv("BP2_IMMEDIATE_AUTHORIZED") == "true", "Explicit cutover flag absent")
    ledger = read(STATE)
    require(ledger.get("trial_media_verified_at"), "Pilot media not publicly verified")
    snap = snapshot(token)
    require(snap["channel_id"] == ledger["channel_id"], "Wrong Instagram channel")
    reconcile(ledger, snap)
    if ledger.get("immediate_replanned_at"):
        print(json.dumps({"result": "already-complete", "account": "@blinkpuzz"}))
        return
    replaced = []
    for old in sorted(snap["posts"], key=lambda p: p["due"] or ""):
        now = now_fn()
        if not eligible(old, now):
            continue
        choices = pending(ledger)
        if not choices:
            break
        marker, row = choices[0]
        meta = ledger["stock"][marker]
        url = public_bytes(meta, "video")
        public_bytes(meta, "cover")
        fresh = snapshot(token)
        current = next((p for p in fresh["posts"] if p["id"] == old["id"]), None)
        require(current and eligible(current, now_fn()) and
                current["due"] == old["due"] and current["marker"] == old["marker"] and
                fresh["channel_id"] == ledger["channel_id"],
                "Target Buffer post changed before edit")
        # Save an intent BEFORE any network mutation, to prevent duplicate editing
        # on interrupted runs. Only original public media URL is retained.
        row.update(booking="intent", due=old["due"], original_due=old["due"],
                   replacement_buffer_id=old["id"],
                   replaced_legacy_marker=old["marker"],
                   old_video_source=old["assets"][0].get("source"))
        commit(ledger)
        result = gql(EDIT, token, {"input": {
            "id": old["id"], "text": caption(meta),
            "assets": [{"video": {"url": url, "metadata": {"thumbnailOffset": 2000}}}],
        }})["editPost"]
        require(result.get("post"), "Buffer rejected edit: " + str(result.get("message", "unknown")))
        receipt = result["post"]
        require(receipt["id"] == old["id"] and receipt["channelId"] == ledger["channel_id"] and
                instant(receipt["dueAt"]) == instant(old["due"]) and
                receipt["text"] == caption(meta) and
                receipt["status"] in ("scheduled", "buffer", "pending") and
                len(receipt["assets"]) == 1 and
                receipt["assets"][0].get("mimeType") == "video/mp4",
                "Buffer edit receipt was inconsistent")
        after = snapshot(token)
        observed = next((p for p in after["posts"] if p["id"] == old["id"]), None)
        require(observed and observed["marker"] == marker and
                instant(observed["due"]) == instant(old["due"]),
                "Independent post-edit readback failed")
        row.update(booking="received", buffer_id=old["id"], buffer_due=old["due"],
                   buffer_status=observed["status"], verified_at=now_fn().isoformat())
        commit(ledger)
        replaced.append({"marker": marker, "buffer_post_id": old["id"], "due_utc": old["due"]})
    snap = snapshot(token)
    reconcile(ledger, snap)
    replan(ledger, snap, now_fn())
    commit(ledger)
    print(json.dumps({"account": "@blinkpuzz", "replaced": replaced,
                      "remaining_pilots": len(pending(ledger)),
                      "planned": len(ledger["rows"])}))


if __name__ == "__main__":
    migrate(os.environ["BUFFER_API_KEY"])
