import copy
import csv
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bp2_booking import book, public_bytes
from bp2_plan import (
    align_before_first_booking,
    checked_allowlist,
    clock,
    export_report,
    initialize,
    instant,
    localday,
    repair,
    rolling_slots,
)
from bp2_production import fill, weighted_family
from bp2_queue_audit import queue_rows

NOW = datetime(2026, 11, 29, 8, tzinfo=timezone.utc)


def snapshot(posts=(), now=NOW):
    return {
        "account": "@blinkpuzz",
        "channel_id": "mock-blinkpuzz",
        "checked_at": now.isoformat(),
        "posts": list(posts),
    }


def post(i, due=None, marker=None, active=True):
    return {
        "id": str(i),
        "due": due or (NOW + timedelta(days=1, hours=i)).isoformat(),
        "marker": marker,
        "status": "scheduled" if active else "sent",
        "active": active,
    }


@pytest.fixture(scope="module")
def pilots():
    return checked_allowlist()


def experiment(pilots, snap=None):
    ledger = initialize(snap or snapshot(), NOW, pilots)
    for r in ledger["rows"].values():
        if r["series"] == "legacy-v4":
            ledger["stock"][r["marker"]] = {
                "series": "legacy-v4",
                "video": "phase2/stock/mock.mp4",
                "marker": r["marker"],
                "caption": "Control\nChallenge ID: " + r["marker"],
            }
    return ledger


def test_rotated_trial_after_last_booking(pilots):
    snap = snapshot([post(2, clock(date(2026, 12, 3), 19))])
    state = experiment(pilots, snap)
    assert state["start"] == "2026-12-04"
    rows = list(state["rows"].values())
    assert len(rows) == len({r["due"] for r in rows}) == 32
    counts = Counter(localday(r["due"]) for r in rows)
    assert set(counts.values()) == {4}
    for series, hits in (("legacy-v4", 2), ("phase2-pilot", 6)):
        assert set(
            Counter(instant(r["due"]).hour for r in rows if r["series"] == series).values()
        ) == {hits}
    for m in pilots[0:8]:
        family = [r for r in rows if r["marker"].endswith("-" + m["family"])]
        assert len({instant(r["due"]).hour for r in family}) == 3
    assert set(m["marker"] for m in pilots) == {
        r["marker"] for r in rows if r["series"] == "phase2-pilot"
    }


@pytest.mark.parametrize(
    "day,utc_hour",
    [
        (date(2027, 3, 27), 9),
        (date(2027, 3, 28), 8),
        (date(2027, 10, 30), 8),
        (date(2027, 10, 31), 9),
    ],
)
def test_dst(day, utc_hour):
    assert instant(clock(day, 10)).hour == utc_hour and localday(clock(day, 10)) == day


def test_roll_across_restart(pilots, tmp_path):
    from bp2_plan import read, save

    s = experiment(pilots)
    counter = 0

    def builder(ledger, due, *args):
        nonlocal counter
        counter += 1
        return {
            "marker": "new-" + str(counter),
            "series": "phase2-fresh",
            "sequence": counter,
            "family": weighted_family(ledger, (1,) * 8),
        }

    for _ in range(2):
        made = fill(s, NOW, tmp_path, tmp_path, True, limit=4, builder=builder)
        assert len(made) == 4
        save(tmp_path / "state.json", s)
        s = read(tmp_path / "state.json")
    assert len({s["stock"][k]["family"] for k in s["stock"] if k.startswith("new")}) == 8
    assert len(list(rolling_slots(s, NOW))) == 4
    assert fill(s, NOW, tmp_path, tmp_path, False, builder=builder) == []
    with pytest.raises(ValueError):
        weighted_family(s, (0,) * 8)


def test_full_queue_and_retries(pilots):
    s = experiment(pilots)
    posts = []
    check = lambda m, k: "https://test.invalid/media"

    def send(ch, text, url, due):
        assert ch == "mock-blinkpuzz"
        k = text.split("Challenge ID: ")[1]
        assert all(p["marker"] != k and p["due"] != due for p in posts)
        p = post(len(posts), due, k)
        posts.append(p)
        return {"id": p["id"], "status": p["status"], "dueAt": due}

    def run():
        return book(
            s, lambda: snapshot(posts), lambda state: None, send, True, 4, lambda: NOW, check
        )

    assert len(run()) == 10 and run() == []
    # A slot frees; the next dispatch can book only one new asset.
    posts[0].update(active=False, status="sent")
    assert len(run()) == 1 and run() == []
    assert len({p["marker"] for p in posts}) == 11


def test_timeout_after_acceptance_reconciles_without_repeat(pilots):
    s = experiment(pilots)
    posts = []
    saved = []

    def send(ch, text, url, due):
        posts.append(post(8, due, text.split("Challenge ID: ")[1]))
        raise TimeoutError

    with pytest.raises(TimeoutError):
        book(
            s,
            lambda: snapshot(posts),
            lambda state: saved.append(copy.deepcopy(state)),
            send,
            True,
            4,
            lambda: NOW,
            lambda m, k: "url",
        )
    state = saved[-1]
    k = posts[0]["marker"]
    assert state["rows"][k]["booking"] == "intent"
    posts.extend(post(i + 20) for i in range(9))
    assert (
        book(state, lambda: snapshot(posts), lambda s: None, pytest.fail, True, 4, lambda: NOW)
        == []
    )
    assert state["rows"][k]["buffer_id"] == "8"


def test_fail_closed_when_storage_host_or_readback_fails(pilots):
    def fail(*args):
        raise RuntimeError("fixture fault")

    for persist, check in [(fail, lambda m, k: "url"), (lambda s: None, fail)]:
        s = experiment(pilots)
        with pytest.raises(RuntimeError):
            book(s, lambda: snapshot(), persist, pytest.fail, True, 4, lambda: NOW, check)
    s = experiment(pilots)
    with pytest.raises(ValueError, match="readback"):
        book(
            s,
            lambda: snapshot(),
            lambda s: None,
            lambda c, t, u, d: {"id": "once", "status": "scheduled", "dueAt": d},
            True,
            4,
            lambda: NOW,
            lambda m, k: "url",
        )
    assert len([r for r in s["rows"].values() if r.get("buffer_id") == "once"]) == 1


def test_dedup_and_conflicts(pilots):
    s = experiment(pilots)
    target = next(iter(s["rows"].values()))
    snap = snapshot([post(1, target["due"], "external")])
    repair(s, snap, NOW)
    assert (
        target["due"] != target["original_due"]
        and len({r["due"] for r in s["rows"].values()}) == 32
    )
    snap = snapshot(
        [post(1, target["due"], target["marker"]), post(2, target["due"], target["marker"])]
    )
    with pytest.raises(ValueError, match="Duplicate Buffer"):
        book(s, lambda: snap, lambda s: None, pytest.fail, True, 4, lambda: NOW)


def test_switch_timezone_channel_and_unknown_schedule(pilots):
    s = experiment(pilots)
    assert book(s, pytest.fail, pytest.fail, pytest.fail, False, 4) == []
    with pytest.raises(ValueError):
        book(s, pytest.fail, pytest.fail, pytest.fail, True, 5)
    with pytest.raises(ValueError):
        initialize({**snapshot(), "account": "other"}, NOW, pilots)
    with pytest.raises(ValueError):
        initialize(snapshot(now=NOW - timedelta(hours=1)), NOW, pilots)
    with pytest.raises(ValueError):
        queue_rows([{"id": "q", "status": "scheduled", "dueAt": None}])
    with pytest.raises(ValueError):
        instant("2027-01-01T11:00")


def test_public_bytes_verify_mime_redirect_and_digest(pilots):
    from bp2_plan import MEDIA

    m = pilots[0]

    class Response:
        status_code = 200
        headers = {"Content-Type": "video/mp4"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def iter_content(self, n):
            yield (MEDIA / m["video"]).read_bytes()

    def request(url, **kwargs):
        assert (
            url.startswith("https://lucadimichele-svg.github.io/blinkpuzz-automation/media/")
            and kwargs["allow_redirects"] is False
        )
        return Response()

    assert public_bytes(m, "video", request).endswith(".mp4")
    with pytest.raises(ValueError):
        public_bytes({**m, "video_sha256": "0" * 64}, "video", request)
    Response.headers = {"Content-Type": "text/html"}
    with pytest.raises(ValueError):
        public_bytes(m, "video", request)
    Response.status_code = 302
    with pytest.raises(ValueError):
        public_bytes(m, "video", request)


def test_only_record_actual_insights_and_equal_ages(pilots, tmp_path):
    s = experiment(pilots)
    out = tmp_path / "report.csv"
    export_report(s, out)
    rows = list(csv.DictReader(out.open()))
    assert len(rows) == 64 and {r["age_hours"] for r in rows} == {"48", "72"}
    assert all(
        not r["instagram_url"] and not r["views"] and not r["engagement_per_reach"] for r in rows
    )


def test_all_pilots_eventually_book_once(pilots):
    ledger = experiment(pilots)
    posts = []
    audit_clock = [NOW]

    def fetch():
        return snapshot(posts, now=audit_clock[0])

    def send(ch, text, url, due):
        k = text.split("Challenge ID: ")[1]
        p = post(len(posts) + 1, due, k)
        posts.append(p)
        return {"id": p["id"], "status": p["status"], "dueAt": due}

    for day in range(11):
        audit_clock[0] = NOW + timedelta(days=day)
        for p in posts:
            if instant(p["due"]) < audit_clock[0]:
                p.update(active=False, status="sent")
        book(
            ledger,
            fetch,
            lambda l: None,
            send,
            True,
            4,
            lambda: audit_clock[0],
            lambda m, k: "fixture",
        )
        assert sum(p["active"] for p in posts) <= 10
    assert len(posts) == len({p["marker"] for p in posts}) == 32
    assert sum(p["marker"].startswith("BP2P-") for p in posts) == 24
    assert max(Counter(localday(p["due"]) for p in posts).values()) == 4


def test_insights_rejects_wrong_age_and_normalizes_observed_values(pilots, tmp_path):
    from io import StringIO

    from bp2_insights import compare, ingest

    s = experiment(pilots)
    k = pilots[0]["marker"]
    s["rows"][k]["buffer_id"] = "fixture"
    columns = "marker,account,source,instagram_url,instagram_time,measured_at,age_hours,views,reach,likes,comments,shares,saves,average_watch_seconds"
    values = f"{k},@blinkpuzz,Instagram Insights,https://www.instagram.com/reel/fixture/,2026-12-01T10:00Z,2026-12-03T10:00Z,48,20,10,1,0,1,0,5"
    with pytest.raises(ValueError):
        ingest(s, StringIO(columns + "\n" + values.replace("03T10", "04T10")))
    ingest(s, StringIO(columns + "\n" + values))
    report = tmp_path / "tracking.csv"
    export_report(s, report)
    out = StringIO()
    with report.open() as f:
        compare(f, out)
    rows = list(csv.DictReader(StringIO(out.getvalue())))
    assert {r["breakdown"] for r in rows} == {"series", "family", "edition"}
    assert all(r["mean_engagement_per_reach"] == "0.2" and r["measured_n"] == "1" for r in rows)


def test_duplicate_response_is_not_recorded_as_a_booking(pilots):
    state = experiment(pilots)
    existing = post(31)
    with pytest.raises(ValueError, match="Duplicate Buffer receipt"):
        book(
            state,
            lambda: snapshot([existing]),
            lambda s: None,
            lambda ch, txt, url, due: {"id": existing["id"], "status": "scheduled", "dueAt": due},
            True,
            4,
            lambda: NOW,
            lambda m, k: "url",
        )
    assert all(not r.get("buffer_id") for r in state["rows"].values())


def test_queue_change_during_host_check_aborts_before_send(pilots):
    state = experiment(pilots)
    posts = []

    def host(m, k):
        if k == "cover":
            posts.append(post(42))
        return "url"

    assert (
        book(
            state, lambda: snapshot(posts), lambda s: None, pytest.fail, True, 4, lambda: NOW, host
        )
        == []
    )


def test_geometry_equivalence_ignores_incidental_variety():
    from bp2_plan import semantic_id

    a = {"wheels": [[1, 2], [3, 4]], "drive": [1, 2], "output": [3, 4]}
    assert semantic_id("gears", a) == semantic_id("gears", {**a, "wheels": a["wheels"][::-1]})
    assert semantic_id("search", {"specimens": [[1, 2, 0, 0, 0]]}) == semantic_id(
        "search", {"specimens": [[1, 2, 3, 4, 5]]}
    )
    assert semantic_id("fit", {"socket": [1, 0, 0], "parts": [[1, 0, 0]]}) == semantic_id(
        "fit", {"socket": [0, 1, 0], "parts": [[0, 0, 1]]}
    )


def test_rejected_stock_is_skipped_and_next_cycle_advances(pilots, tmp_path):
    state = experiment(pilots)

    def fail(*args):
        raise ValueError("rejected geometry")

    assert fill(state, NOW, tmp_path, tmp_path, True, limit=1, builder=fail) == []
    due = next(iter(state["render_failures"]))

    def succeed(ledger, slot, *args):
        assert slot == due and ledger["render_failures"][slot]["batches"] == 1
        return {"marker": "fresh", "series": "phase2-fresh"}

    assert fill(state, NOW, tmp_path, tmp_path, True, limit=1, builder=succeed) == ["fresh"]
    assert due not in state["render_failures"]


def test_host_corruption_quarantines_only_that_item(pilots):
    state = experiment(pilots)
    posts = []
    broken = next(iter(state["rows"]))

    def check(m, k):
        if m["marker"] == broken:
            raise ValueError("Corrupt public media")
        return "verified"

    def send(ch, txt, url, due):
        k = txt.split("Challenge ID: ")[1]
        p = post(len(posts), due, k)
        posts.append(p)
        return {"id": p["id"], "status": "scheduled", "dueAt": due}

    assert (
        len(book(state, lambda: snapshot(posts), lambda s: None, send, True, 4, lambda: NOW, check))
        == 10
    )
    assert state["rows"][broken]["booking"] == "unbooked" and state["rows"][broken]["hosting_error"]


def test_retention_holds_unidentified_commitments(pilots):
    from bp2_production import retire

    state = experiment(pilots)
    k = next(iter(state["rows"]))
    due = (NOW - timedelta(days=50)).isoformat()
    state["rows"][k].update(buffer_id="old", due=due, booking="received")
    old = {"id": "old", "marker": k, "due": due, "status": "sent", "active": False}
    retire(state, snapshot([old, post(2)]), NOW)
    assert "retired_at" not in state["stock"][k]
    retire(state, snapshot([old]), NOW)
    assert "retired_at" in state["stock"][k]


def test_reviewed_operating_flags_respect_explicit_kill_switches(tmp_path):
    import json
    from bp2_flags import operation

    config = tmp_path / "operation.json"
    assert operation({}, config) == {"pilot": "false", "generate": "false", "daily": "2"}
    config.write_text(json.dumps({"BLINKPUZZ_PHASE2_PILOT_ENABLED": True,
        "BLINKPUZZ_PHASE2_AUTOGENERATE": True, "BLINKPUZZ_DAILY_POST_COUNT": 4}))
    assert operation({}, config)["pilot"] == "true"
    assert operation({"BLINKPUZZ_PHASE2_PILOT_ENABLED": "false"}, config)["pilot"] == "false"
    assert operation({"BLINKPUZZ_PHASE2_AUTOGENERATE": "false"}, config)["generate"] == "false"
    with pytest.raises(ValueError):
        operation({"BLINKPUZZ_DAILY_POST_COUNT":"2"}, config)
    with pytest.raises(ValueError):
        operation({"BLINKPUZZ_PHASE2_PILOT_ENABLED":"unexpected"}, config)

def test_legacy_refill_during_staging_moves_complete_unbooked_trial(pilots):
    state = experiment(pilots, snapshot([post(1, clock(date(2026, 12, 3), 19))]))
    state["trial_media_verified_at"] = NOW.isoformat()
    next_day = post(2, clock(date(2026, 12, 4), 12), "BP20261204N1")
    snap = snapshot([next_day])
    updated = align_before_first_booking(state, snap, NOW)
    assert updated["start"] == "2026-12-05"
    assert "trial_media_verified_at" not in updated
    assert len(updated["stock"]) == 24 and len(updated["rows"]) == 32
    assert set(Counter(localday(r["due"]) for r in updated["rows"].values()).values()) == {4}
    assert next_day == snap["posts"][0]
    assert align_before_first_booking(updated, snap, NOW) is updated


@pytest.mark.parametrize("evidence", ["intent", "received", "buffer", "fresh", "wrong-channel"])
def test_cutover_preserves_existing_identities(pilots, evidence):
    state = experiment(pilots)
    row = next(iter(state["rows"].values()))
    snap = snapshot([post(1, clock(date(2026, 12, 4), 12), "external")])
    if evidence == "buffer":
        snap["posts"].append(post(2, row["due"], row["marker"]))
    elif evidence == "fresh":
        state["rows"]["fresh"] = {"booking": "unbooked", "series": "phase2-fresh"}
    elif evidence == "wrong-channel":
        snap["channel_id"] = "different"
        with pytest.raises(ValueError, match="Channel identity changed"):
            align_before_first_booking(state, snap, NOW)
        return
    else:
        row["booking"] = evidence
    assert align_before_first_booking(state, snap, NOW) is state
