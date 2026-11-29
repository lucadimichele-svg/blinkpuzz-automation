"""Build fresh, verified stock and persist immutable media outside Git history."""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from datetime import timedelta
from pathlib import Path
from time import monotonic

from PIL import Image

from blinkpuzz2.phase2.collection import episode, fingerprint, source_hash
from blinkpuzz2.phase2.experience import make, validate
from bp2_plan import (
    FAMILIES,
    MEDIA,
    localday,
    read,
    require,
    rolling_slots,
    row,
    semantic_id,
    sha,
)
from visual_v4 import make_reel

RELEASE = "blinkpuzz-phase2-stock-v1"


def weighted_family(ledger, weights):
    require(
        len(weights) == 8 and all(type(w) is int and 1 <= w <= 10 for w in weights),
        "Invalid eight family weights",
    )
    counts = {f: 0 for f in FAMILIES}
    prior = [m for m in ledger["stock"].values() if m["series"] == "phase2-fresh"]
    for m in prior:
        counts[m["family"]] += 1
    last = max(prior, key=lambda m: m["sequence"])["family"] if prior else None
    return min(
        (f for f in FAMILIES if f != last),
        key=lambda f: ((counts[f] + 1) / weights[FAMILIES.index(f)], FAMILIES.index(f)),
    )


def staged_files(meta, video, cover, target):
    target.mkdir(parents=True, exist_ok=True)
    for key, file, suffix in [("video", video, ".mp4"), ("cover", cover, ".jpg")]:
        checksum = sha(file)
        name = checksum + suffix
        dest = target / name
        if dest.exists():
            require(sha(dest) == checksum, "Staging digest collision")
        else:
            shutil.copyfile(file, dest)
        meta[key] = "phase2/stock/" + name
        meta[key + "_sha256"] = checksum
    return meta


def generate(ledger, due, cache, target, weights, renderer=episode):
    fresh = [m for m in ledger["stock"].values() if m["series"] == "phase2-fresh"]
    last = max(fresh, key=lambda m: m["sequence"])["puzzle_id"] if fresh else "reviewed-24"
    sequence = len(fresh)
    family = weighted_family(ledger, weights)
    ed = sum(m["family"] == family for m in fresh) % 3
    used = {m.get("puzzle_id") for m in ledger["stock"].values()}
    semantics = {m["semantic_id"] for m in ledger["stock"].values() if "semantic_id" in m}
    prints = [int(m["fingerprint"], 16) for m in ledger["stock"].values() if "fingerprint" in m]
    errors = []
    first_attempt = 5 * ledger.get("render_failures", {}).get(due, {}).get("batches", 0)
    started = monotonic()
    for attempt in range(first_attempt, first_attempt + 5):
        seed = int.from_bytes(
            hashlib.sha256(f"bp2-production-v1/{due}/{last}/{attempt}".encode()).digest()[:8], "big"
        )
        try:
            s = validate(make(family, seed, ed))
            if s.puzzle_id in used or semantic_id(family, s.board) in semantics:
                continue
            folder = renderer(s, cache, source_hash())
            q = read(folder / "qa.json")
            fp = fingerprint(folder / "gameplay.jpg")
            require(
                q["decoded_frames"] == (s.solve_seconds + s.reveal_seconds) * 24,
                "Incomplete media QA",
            )
            require(
                all((fp ^ other).bit_count() > 4 for other in prints), "Near-duplicate gameplay"
            )
        except (ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            errors.append(type(exc).__name__)
            continue
        k = "BP2G-" + s.puzzle_id
        meta = {
            "marker": k,
            "series": "phase2-fresh",
            "sequence": sequence,
            "seed": seed,
            "edition": ed,
            "family": family,
            "puzzle_id": s.puzzle_id,
            "semantic_id": semantic_id(family, s.board),
            "objective": s.objective,
            "fingerprint": format(fp, "0144x"),
            "duration": s.solve_seconds + s.reveal_seconds,
            "proof": s.proof,
            "board": s.board,
            "render_validation_seconds": round(monotonic() - started, 2),
            "experience_version": s.version,
            "qa": {
                "decoded_frames": q["decoded_frames"],
                "phone_feature_px": q["geometry"]["feature_at_360px"],
            },
        }
        return staged_files(meta, folder / "reel.mp4", folder / "cover.jpg", target)
    raise RuntimeError(f"No verified {family} stock for {due} after five proposals: {errors}")


def control(entry, target):
    day = str(localday(entry["original_due"]))
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        original = MEDIA / (day + "-V4.json")
        if original.exists():
            meta = read(original)
            src = MEDIA
        else:
            meta = make_reel(day, folder)
            src = folder
        require(
            meta["creative_version"] == "v4"
            and meta["date"] == day
            and meta["slot"] == "base"
            and meta["caption"].splitlines().count("Challenge ID: " + entry["marker"]) == 1,
            "Invalid control source",
        )
        video = src / meta["video"]
        cover = src / meta["poster"]
        streams = json.loads(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", video]
            )
        )["streams"]
        require(len(streams) == 2, "Control must have video and audio")
        v, a = streams
        require(
            (v["codec_name"], v["width"], v["height"], v["avg_frame_rate"], a["codec_name"])
            == ("h264", 1080, 1920, "24/1", "aac")
            and v["pix_fmt"] in ("yuv420p", "yuvj420p")
            and abs(float(v["duration"]) - 8) < 0.06,
            "Invalid legacy control media",
        )
        with Image.open(cover) as poster:
            require(
                poster.format == "JPEG" and poster.size == (1080, 1920), "Invalid control cover"
            )
            poster.verify()
        return staged_files(
            {
                "marker": entry["marker"],
                "series": "legacy-v4",
                "family": meta["type"],
                "objective": meta["title"],
                "caption": meta["caption"],
                "duration": meta["duration_seconds"],
            },
            video,
            cover,
            target,
        )


def fill(ledger, now, target, cache, enabled, limit=4, days=3, weights=(1,) * 8, builder=generate):
    for k, r in ledger["rows"].items():
        if r["series"] == "legacy-v4" and k not in ledger["stock"]:
            try:
                ledger["stock"][k] = control(r, target)
            except (ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
                r["generation_error"] = type(exc).__name__
                continue
            r.pop("generation_error", None)
    made = []
    if enabled:
        for due in list(rolling_slots(ledger, now, days))[:limit]:
            failures = ledger.setdefault("render_failures", {})
            try:
                m = builder(ledger, due, cache, target, weights)
            except (ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
                failures[due] = {
                    "batches": failures.get(due, {}).get("batches", 0) + 1,
                    "error": type(exc).__name__,
                }
                continue
            failures.pop(due, None)
            k = m["marker"]
            require(k not in ledger["rows"], "Duplicate generated identity")
            ledger["rows"][k] = row(k, m["series"], due)
            ledger["stock"][k] = m
            made.append(k)
    return made


def gh(*args, capture=False):
    return subprocess.run(
        ["gh", *args], check=True, text=True, stdout=subprocess.PIPE if capture else None
    ).stdout


def asset_name(meta, key):
    name = Path(meta[key]).name
    require(
        name == meta[key + "_sha256"] + (".mp4" if key == "video" else ".jpg")
        and re.fullmatch(r"[0-9a-f]{64}\.(mp4|jpg)", name),
        "Invalid stock object name",
    )
    return name


def release_assets():
    # Errors other than absence must never cause a replacement or overwrite.
    result = gh(
        "api",
        "--paginate",
        "repos/{owner}/{repo}/releases?per_page=100",
        "--jq",
        '.[]|select(.tag_name=="' + RELEASE + '")|.id',
        capture=True,
    ).strip()
    if not result:
        return None
    rows = gh(
        "api",
        "--paginate",
        f"repos/{{owner}}/{{repo}}/releases/{int(result)}/assets?per_page=100",
        "--jq",
        '.[]|[.name,(.digest // "")]|@tsv',
        capture=True,
    )
    return dict(line.split("\t", 1) for line in rows.splitlines())


def store_objects(target):
    files = sorted(target.glob("*"))
    if not files:
        return
    assets = release_assets()
    if assets is None:
        gh(
            "release",
            "create",
            RELEASE,
            "--target",
            "main",
            "--title",
            "BlinkPuzz rolling media objects",
            "--notes",
            "Content-addressed media for the BlinkPuzz Pages renderer.",
            "--latest=false",
        )
        assets = {}
    missing = []
    for file in files:
        expected = file.stem
        require(sha(file) == expected, "Staged stock checksum mismatch")
        if file.name in assets:
            require(assets[file.name] == "sha256:" + expected, "Existing release object differs")
        else:
            missing.append(str(file))
    if missing:
        gh("release", "upload", RELEASE, *missing)
    uploaded = release_assets()
    for file in files:
        require(uploaded.get(file.name) == "sha256:" + file.stem, "Upload receipt mismatch")


def hydrate(ledger, dest):
    dest.mkdir(parents=True, exist_ok=True)
    assets = [
        m
        for m in ledger["stock"].values()
        if m["series"] != "phase2-pilot" and not m.get("retired_at")
    ]
    needed = {asset_name(m, k): m[k + "_sha256"] for m in assets for k in ("video", "cover")}
    missing = [n for n in needed if not (dest / n).is_file()]
    for i in range(0, len(missing), 80):
        patterns = [arg for n in missing[i : i + 80] for arg in ("--pattern", n)]
        gh("release", "download", RELEASE, "--dir", str(dest), *patterns)
    for n, checksum in needed.items():
        require(sha(dest / n) == checksum, "Downloaded stock digest mismatch")


def retire(ledger, snap, now):
    # Keep ambiguous receipts, any currently queued match and all approved pilots.
    byid = {p["id"]: p for p in snap["posts"]}
    active_markers = {p["marker"] for p in snap["posts"] if p["active"]}
    if active_markers - ledger["rows"].keys():
        return
    for k, r in ledger["rows"].items():
        m = ledger["stock"].get(k, {})
        if m.get("series") not in ("legacy-v4", "phase2-fresh") or k in active_markers:
            continue
        p = byid.get(r.get("buffer_id"), {})
        if (
            p.get("status") in ("sent", "published")
            and p.get("due")
            and localday(p["due"]) < (now - timedelta(days=45)).date()
        ):
            m.setdefault("retired_at", now.isoformat())


def collect_retired(ledger, snap, now):
    # Only garbage-collect objects already retired from Pages for a further 14 days.
    from bp2_queue_audit import instant

    if any(p["active"] and p["marker"] not in ledger["rows"] for p in snap["posts"]):
        return
    keep = set()
    eligible = set()
    for m in ledger["stock"].values():
        if m["series"] == "phase2-pilot":
            continue
        old = m.get("retirement_deployed")
        names = {asset_name(m, k) for k in ("cover", "video")}
        if old and now - instant(old) > timedelta(days=14):
            eligible.update(names)
        else:
            keep.update(names)
    eligible -= keep
    if eligible:
        assets = release_assets() or {}
        for name in sorted(eligible & assets.keys()):
            require(
                assets[name] == "sha256:" + Path(name).stem, "Refusing to prune unexpected object"
            )
            gh("release", "delete-asset", RELEASE, name, "--yes")
