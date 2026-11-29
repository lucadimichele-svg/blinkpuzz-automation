"""Read only the verified @blinkpuzz queue on trusted main. Never export captions."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from publish import discover_blinkpuzz, gql


def instant(value):
    if not isinstance(value, str):
        raise ValueError("A scheduled time is missing")
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.utcoffset() is None:
        raise ValueError("Buffer returned a time without a timezone")
    return moment.astimezone(timezone.utc)


def queue_rows(posts):
    rows = []
    ids = set()
    for post in posts:
        post_id = post.get("id")
        if not post_id or post_id in ids:
            raise ValueError("Missing or duplicate Buffer post ID")
        ids.add(post_id)
        status = str(post.get("status") or "").lower()
        if status not in {
            "scheduled",
            "buffer",
            "pending",
            "sending",
            "sent",
            "error",
            "failed",
            "draft",
            "published",
        }:
            raise ValueError(f"Unrecognized queue status {status!r}")
        active = status not in {"sent", "error", "failed", "draft", "published"}
        due = post.get("dueAt")
        due = instant(due).isoformat() if due or active else None
        markers = [
            line.split(":", 1)[1].strip()
            for line in (post.get("text") or "").splitlines()
            if line.strip().startswith("Challenge ID:")
        ]
        if len(markers) > 1 or (markers and not markers[0]):
            raise ValueError("Ambiguous Challenge ID")
        rows.append(
            {
                "id": post_id,
                "status": status,
                "active": active,
                "due": due,
                "marker": markers[0] if markers else None,
            }
        )
    return rows


def audit(token):
    org, channel = discover_blinkpuzz(token)
    query = """query Posts($org: OrganizationId!, $channel: ChannelId!, $cursor: String) {
      posts(first: 100, after: $cursor, input: {
        organizationId: $org, filter: {channelIds: [$channel]}
      }) { edges { node { id text status dueAt } } pageInfo { hasNextPage endCursor } }
    }"""
    posts = []
    seen = set()
    cursor = None
    while True:
        data = gql(query, token, {"org": org, "channel": channel, "cursor": cursor})["posts"]
        posts.extend(edge["node"] for edge in data["edges"])
        if not data["pageInfo"]["hasNextPage"]:
            break
        cursor = data["pageInfo"]["endCursor"]
        if not cursor or cursor in seen:
            raise RuntimeError("Incomplete Buffer pagination")
        seen.add(cursor)
    return {
        "account": "@blinkpuzz",
        "channel_id": channel,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "posts": queue_rows(posts),
    }


if __name__ == "__main__":
    if os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise SystemExit("The Buffer queue audit runs on main only")
    result = audit(os.environ["BUFFER_API_KEY"])
    dest = Path("build/v2/buffer-audit.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(result, indent=2) + "\n")
    print("Verified @blinkpuzz. Active commitments:", sum(p["active"] for p in result["posts"]))
