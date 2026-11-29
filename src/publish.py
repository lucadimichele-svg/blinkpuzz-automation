#!/usr/bin/env python3
"""Schedule original BlinkPuzz Instagram Reels via Buffer.

Safety rules: never target an account other than @blinkpuzz, never publish until
AUTO_PUBLISH=true, and never publish a clip whose URL cannot be accessed.
Uses Buffer's public GraphQL API, and needs only BUFFER_API_KEY as a secret.
"""
import json
import os
from pathlib import Path
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import quote

import requests
from schedule import challenge_id, planned_at, slots_for

BUFFER_ENDPOINT = "https://api.buffer.com"
EXPECTED_HANDLE = "blinkpuzz"
TIMEZONE = ZoneInfo("Europe/Berlin")
MEDIA_URL = "https://lucadimichele-svg.github.io/blinkpuzz-automation/media"
MAX_FREE_QUEUED = 10  # Buffer Free: up to ten posts queued per channel.


def gql(query, token, variables=None):
    response = requests.post(
        BUFFER_ENDPOINT,
        json={"query": query, "variables": variables or {}},
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        timeout=35,
    )
    response.raise_for_status()
    body = response.json()
    if body.get("errors"):
        raise RuntimeError("Buffer query failed: " + json.dumps(body["errors"])[:600])
    return body["data"]


def discover_blinkpuzz(token):
    """Read all organizations; exact-match the Instagram handle and reject ambiguity."""
    data = gql("query { account { organizations { id name } } }", token)
    orgs = data["account"]["organizations"]
    matches = []
    query = """query Channels($org: OrganizationId!) {
      channels(input: {organizationId: $org}) {
        id name service isLocked isDisconnected isQueuePaused
      }
    }"""
    for org in orgs:
        channels = gql(query, token, {"org": org["id"]})["channels"]
        for channel in channels:
            if channel["name"].strip().lower().lstrip("@") == EXPECTED_HANDLE:
                if str(channel["service"]).lower() != "instagram":
                    raise RuntimeError("@blinkpuzz exists but is not an Instagram channel")
                matches.append((org["id"], channel))
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one Instagram channel @{EXPECTED_HANDLE}, got {len(matches)}"
        )
    org, channel = matches[0]
    if channel["isLocked"] or channel["isDisconnected"] or channel["isQueuePaused"]:
        raise RuntimeError("BlinkPuzz Buffer channel is locked, disconnected or paused")
    return org, channel["id"]


def list_posts(token, org, channel):
    query = """query Posts($org: OrganizationId!, $channel: ChannelId!, $cursor: String) {
      posts(first: 100, after: $cursor, input: {
        organizationId: $org, filter: {channelIds: [$channel]}
      }) {
        edges { node { id text status dueAt } }
        pageInfo { hasNextPage endCursor }
      }
    }"""
    posts, cursor = [], None
    for _ in range(10):
        data = gql(query, token, {"org": org, "channel": channel, "cursor": cursor})["posts"]
        posts += [edge["node"] for edge in data["edges"]]
        if not data["pageInfo"]["hasNextPage"]:
            return posts
        cursor = data["pageInfo"]["endCursor"]
        if not cursor:
            raise RuntimeError("Pagination failed: missing cursor")
    raise RuntimeError("More than 1000 channel posts; refusing to risk duplicate publication")


def media_ready(url):
    for i in range(12):
        try:
            resp = requests.get(url, stream=True, timeout=20, headers={"Range": "bytes=0-1023"})
            status = resp.status_code
            mime = resp.headers.get("Content-Type", "").lower()
            resp.close()
            if status in (200, 206) and ("video/" in mime or "octet-stream" in mime):
                return True
        except requests.RequestException:
            pass
        if i < 11:
            time.sleep(10)
    return False


def add_post(token, channel, caption, media, when):
    mutation = """mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess { post { id status dueAt } }
        ... on MutationError { message }
      }
    }"""
    data = gql(mutation, token, {"input": {
        "channelId": channel,
        "text": caption,
        "schedulingType": "automatic",
        "mode": "customScheduled",
        "dueAt": when,
        "metadata": {"instagram": {"type": "reel", "shouldShareToFeed": True}},
        "assets": [{"video": {"url": media, "metadata": {"thumbnailOffset": 2000}}}],
    }})["createPost"]
    if not data.get("post"):
        raise RuntimeError("Buffer refused scheduling: " + str(data.get("message", data)))
    return data["post"]


def main():
    from bp2_flags import operation
    if operation()["pilot"] == "true":
        print("The four-slot BlinkPuzz workflow owns new bookings during this trial.")
        return 0
    token = os.getenv("BUFFER_API_KEY", "")
    if not token:
        print("BUFFER_API_KEY secret not set", file=sys.stderr)
        return 1
    org, channel = discover_blinkpuzz(token)
    print(f"Verified Buffer account @{EXPECTED_HANDLE}; no other channels will be used.")
    if os.getenv("AUTO_PUBLISH", "").lower() != "true":
        print("CHECK ONLY: Auto-publishing disabled. No new posts created.")
        return 0

    posts = list_posts(token, org, channel)
    markers = set()
    for post in posts:
        for line in (post["text"] or "").splitlines():
            if line.startswith("Challenge ID: "):
                markers.add(line.split(": ", 1)[1].strip())
    failed = [post for post in posts if str(post["status"]).lower() in ("error", "failed")
              and "Challenge ID: BP" in (post["text"] or "")]
    if failed:
        # A past failure must not block all future uploads.
        print(f"WARNING: {len(failed)} failed BlinkPuzz posts need investigation.", file=sys.stderr)

    # Buffer Free allows ten currently scheduled posts per Instagram channel.
    # Include all non-final due posts to avoid overflow if an unknown status
    # is reported by a newer Buffer API version.
    now = datetime.now(TIMEZONE)
    ended = {"sent", "error", "failed", "draft"}
    active = 0
    scheduled_times = set()
    for post in posts:
        status = str(post.get("status", "")).lower()
        due = post.get("dueAt")
        if status in ended or not due:
            continue
        try:
            dt = datetime.fromisoformat(due.replace("Z", "+00:00")).astimezone(TIMEZONE)
        except ValueError:
            # Err on the safe side when a new API format is unknown.
            active += 1
            continue
        if dt >= now:
            active += 1
            scheduled_times.add(dt.isoformat())

    # Switching back to legacy must still respect commitments made during the trial.
    day_load = {}
    if Path("state/blinkpuzz-phase2/ledger.json").exists():
        from bp2_plan import availability, read, STATE
        from bp2_queue_audit import queue_rows
        strict_posts = queue_rows(posts)
        ledger = read(STATE)
        if ledger["channel_id"] != channel:
            raise RuntimeError("Trial ledger belongs to another channel")
        held, day_load = availability({"posts": strict_posts}, ledger)
        active = sum(p["active"] for p in strict_posts)
        observed = {p["id"] for p in strict_posts}
        for record in ledger["rows"].values():
            if record["booking"] == "intent" or (record["booking"] == "received" and record.get("buffer_id") not in observed and datetime.fromisoformat(record["due"]) > now):
                active += 1
                markers.add(record["marker"])
        scheduled_times.update(t.astimezone(TIMEZONE).isoformat() for t in held)
    room = max(0, MAX_FREE_QUEUED - active)
    if room == 0:
        print(f"BlinkPuzz queue full: {active}/{MAX_FREE_QUEUED}. No posts added.")
        return 0

    # Old and upgraded manifests may coexist safely. Select only one item
    # per challenge ID: experiment > v3 > old; never modify queued posts.
    # Previously queued Buffer posts are left intact (marker/time checks above).
    preferred = {}
    for manifest in sorted(Path("docs/media").glob("*.json")):
        meta = json.loads(manifest.read_text(encoding="utf-8"))
        day = datetime.fromisoformat(meta["date"]).date()
        slot = meta.get("slot", "base")
        spec = dict(slots_for(day))
        if slot not in spec:
            continue
        local = planned_at(day, spec[slot])
        if not now + timedelta(minutes=5) < local <= now + timedelta(days=9):
            continue
        marker = challenge_id(day, slot)
        if marker in markers or local.isoformat() in scheduled_times:
            continue
        # Preserve every already-queued post. For genuinely free slots,
        # the new fully distinct V4 layouts take precedence.
        rank = (3 if meta.get("creative_version") == "v4"
                else 2 if meta.get("experiment_id") == "BP-2026-11-ABCD"
                else 1 if meta.get("creative_version") == "v3" else 0)
        old = preferred.get(marker)
        if old is None or rank > old[0]:
            preferred[marker] = (rank, local, marker, meta)
    candidates = [(local, marker, meta)
                  for rank, local, marker, meta in preferred.values()]
    candidates.sort(key=lambda x: (x[0], x[1]))

    added = 0
    for local, marker, meta in candidates:
        if added >= room:
            break
        if day_load.get(local.date(), 0) >= 4:
            continue
        url = MEDIA_URL + "/" + quote(meta["video"])
        if not media_ready(url):
            raise RuntimeError("Hosted video not publicly accessible: " + url)
        scheduled = add_post(
            token, channel, meta["caption"], url,
            local.astimezone(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z")
        )
        print(f"Scheduled {marker} for {local.isoformat()}: Buffer post {scheduled['id']}")
        scheduled_times.add(local.isoformat())
        day_load[local.date()] = day_load.get(local.date(), 0) + 1
        added += 1
    print(f"Scheduled {added} new posts; {active + added}/{MAX_FREE_QUEUED} queue slots occupied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
