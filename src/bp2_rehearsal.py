"""Two offline inventory cycles with real seed proposals, Blender, FFmpeg, QA and restart."""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bp2_plan import (
    checked_allowlist,
    export_report,
    initialize,
    read,
    require,
    save,
    sha,
)
from bp2_production import fill


def run(out, per_cycle=4):
    now = datetime(2026, 11, 29, 8, tzinfo=timezone.utc)
    snap = {
        "account": "@blinkpuzz",
        "channel_id": "offline-fixture",
        "checked_at": now.isoformat(),
        "posts": [],
    }
    ledger = initialize(snap, now, checked_allowlist())
    # Generate all eight actual V4 controls through the same production entry point.
    state = out / "ledger.json"
    records = []
    for cycle in range(2):
        if cycle:
            ledger = read(state)
        ids = fill(
            ledger,
            now + timedelta(hours=cycle),
            out / "stock",
            out / "cache",
            True,
            limit=per_cycle,
        )
        require(len(ids) == per_cycle, "Rolling cycle did not replenish")
        records.append(ids)
        save(state, ledger)
    fresh = [m for m in ledger["stock"].values() if m["series"] == "phase2-fresh"]
    require(len({m["puzzle_id"] for m in fresh}) == 2 * per_cycle, "Reused seed identity")
    for m in fresh:
        for k in ["video", "cover"]:
            require(
                sha(out / "stock" / Path(m[k]).name) == m[k + "_sha256"],
                "Rehearsal digest mismatch",
            )
    export_report(ledger, out / "tracking.csv")
    save(
        out / "rehearsal.json",
        {
            "type": "offline rehearsal",
            "cycles": records,
            "unique_fresh": len(fresh),
            "decoded_fresh_frames": sum(m["qa"]["decoded_frames"] for m in fresh),
            "live_buffer_bookings": 0,
        },
    )
    print((out / "rehearsal.json").read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-cycle", type=int, default=4)
    args = parser.parse_args()
    run(args.out, args.per_cycle)
