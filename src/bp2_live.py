"""Trusted-main entry points. Render, storage, Pages deployment and booking are separate jobs."""

import argparse
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from bp2_plan import (
    STATE,
    align_before_first_booking,
    checked_allowlist,
    export_report,
    initialize,
    read,
    repair,
    require,
    save,
    snapshot_guard,
    sync_receipts,
)

BUILD = Path("build/v2/trial")
REPORT = STATE.with_name("tracking.csv")


def switch(name):
    return os.getenv(name, "").lower() == "true"


def commit(ledger):
    save(STATE, ledger)
    export_report(ledger, REPORT)
    subprocess.run(["git", "add", "--", str(STATE), str(REPORT)], check=True)
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode
    if diff == 0:
        return
    require(diff == 1, "Unable to read ledger diff")
    subprocess.run(
        ["git", "fetch", "origin", "refs/heads/main:refs/remotes/origin/main"], check=True
    )
    stale = subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "origin/main", "--", str(STATE), str(REPORT)]
    ).returncode
    require(stale == 0, "Newer durable state exists. Restart from the current main checkout")
    subprocess.run(
        ["git", "commit", "-m", "chore: record BlinkPuzz trial inventory and receipts"], check=True
    )
    # Reconcile concurrent status/media commits; conflicts abort before sending a new post.
    subprocess.run(["git", "rebase", "origin/main"], check=True)
    subprocess.run(["git", "push", "origin", "HEAD:refs/heads/main"], check=True)


def production():
    from bp2_production import collect_retired, fill, retire, store_objects

    snap = read(BUILD / "buffer-audit.json")
    now = datetime.now(timezone.utc)
    snapshot_guard(snap, now)
    if STATE.exists():
        ledger = align_before_first_booking(read(STATE), snap, now)
    else:
        ledger = initialize(snap, now, checked_allowlist())
    sync_receipts(ledger, snap)
    repair(ledger, snap, now)
    target = BUILD / "new-objects"
    made = fill(
        ledger,
        now,
        target,
        BUILD / "cycles",
        switch("BLINKPUZZ_PHASE2_AUTOGENERATE"),
        weights=read("config/blinkpuzz-phase2/weights.json"),
    )
    store_objects(target)
    retire(ledger, snap, now)
    commit(ledger)
    collect_retired(ledger, snap, now)
    pending = any(
        (m.get("retired_at") and not m.get("retirement_deployed"))
        or (not m.get("retired_at") and not ledger["rows"][k].get("deployed_at"))
        for k, m in ledger["stock"].items()
    )
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            print("deploy=" + str(pending).lower(), file=output)
    print(
        json.dumps(
            {
                "generated": made,
                "start": ledger["start"],
                "planned": len(ledger["rows"]),
                "stock": len(ledger["stock"]),
            }
        )
    )


def public_verify():
    from requests import RequestException

    from bp2_booking import public_bytes

    ledger = read(STATE)
    for k, m in ledger["stock"].items():
        r = ledger["rows"][k]
        if m.get("retired_at"):
            m.setdefault("retirement_deployed", datetime.now(timezone.utc).isoformat())
            continue
        if r.get("deployed_at") and not r.get("hosting_error"):
            continue
        try:
            public_bytes(m, "video")
            public_bytes(m, "cover")
        except (ValueError, RequestException) as exc:
            r["hosting_error"] = type(exc).__name__
            continue
        r.pop("hosting_error", None)
        r["deployed_at"] = datetime.now(timezone.utc).isoformat()
    trial = [r for r in ledger["rows"].values() if r["series"] in ("phase2-pilot", "legacy-v4")]
    all_staged = len(trial) == 32 and all(
        r.get("deployed_at") and not r.get("hosting_error") for r in trial
    )
    if all_staged:
        ledger.setdefault("trial_media_verified_at", datetime.now(timezone.utc).isoformat())
    commit(ledger)
    require(
        ledger.get("trial_media_verified_at"),
        "Initial 24 pilot pairs and eight controls must pass public hosting checks",
    )
    print(
        "Initial stage verified.",
        sum(bool(r.get("hosting_error")) for r in ledger["rows"].values()),
        "hosting issues currently held.",
    )


def publish():
    from bp2_booking import book
    from bp2_flags import operation
    from bp2_queue_audit import audit
    from publish import add_post

    require(
        switch("AUTO_PUBLISH") and operation()["pilot"] == "true",
        "Live experiment disabled",
    )
    token = os.environ["BUFFER_API_KEY"]
    fetch = lambda: audit(token)
    ledger = read(STATE)
    require(
        ledger.get("trial_media_verified_at"),
        "Complete initial public media verification before booking",
    )
    snap = fetch()
    snapshot_guard(snap, datetime.now(timezone.utc))
    sync_receipts(ledger, snap)
    repair(ledger, snap, datetime.now(timezone.utc))
    commit(ledger)
    def submit(channel, text, url, due):
        flags = operation()
        require(switch("AUTO_PUBLISH") and flags["pilot"] == "true" and flags["daily"] == "4", "Live trial switched off")
        return add_post(token, channel, text, url, due)

    ids = book(
        ledger,
        fetch,
        commit,
        submit,
        True,
        operation()["daily"],
    )
    print(json.dumps({"account": "@blinkpuzz", "buffer_receipts_this_run": ids}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["produce", "hydrate", "verify", "publish"])
    args = p.parse_args()
    require(os.getenv("GITHUB_REF") == "refs/heads/main", "Trusted main only")
    if args.action == "produce":
        production()
    elif args.action == "hydrate":
        if STATE.exists():
            from bp2_production import hydrate

            hydrate(read(STATE), Path("docs/media/phase2/stock"))
    elif args.action == "verify":
        public_verify()
    else:
        publish()


if __name__ == "__main__":
    main()
