"""No-network regression checks for the one-shot immediate cutover."""
import copy
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bp2_immediate import eligible, pending, replan, caption, MIN_NOTICE
from bp2_plan import instant, TZ


def post(marker="BP20261130N1", due="2026-11-30T11:00:00+00:00",
         status="scheduled", channel="6af0f5c862b70b94b0c57733"):
    return {
        "id": "test-existing-id", "marker": marker, "due": due,
        "status": status, "active": status == "scheduled",
        "channelId": channel, "allowedActions": ["updatePost"],
        "schedulingType": "automatic", "shareMode": "customScheduled",
        "metadata": {"__typename": "InstagramPostMetadata",
                     "type": "reel", "shouldShareToFeed": True},
        "assets": [{"mimeType": "video/mp4", "source": "https://example.com/old.mp4"}],
    }


class ImmediateCutoverSafety(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 29, 20, 0, tzinfo=timezone.utc)

    def test_strictly_old_scheduled_reel_only(self):
        self.assertTrue(eligible(post(), self.now))
        for change in (
            {"marker": "BP2P-01-laser"},
            {"status": "sent", "active": False},
            {"status": "sending", "active": True},
            {"due": "2026-11-29T20:30:00+00:00"},
            {"allowedActions": []},
            {"schedulingType": "notification"},
            {"metadata": {"__typename": "InstagramPostMetadata", "type": "story"}},
            {"assets": [{"mimeType": "image/jpeg"}]},
            {"shareMode": "shareNow"},
        ):
            candidate = {**post(), **change}
            self.assertFalse(eligible(candidate, self.now), change)

    def test_pilot_caption_has_exactly_one_durable_identifier(self):
        c = caption({"objective": "Which crystal catches the beam?",
                     "marker": "BP2P-01-laser"})
        self.assertEqual(c.count("Challenge ID:"), 1)
        self.assertIn("BP2P-01-laser", c)

    def test_replan_preserves_booked_posts_and_four_per_day(self):
        snap = {
            "posts": [post(), {**post(marker="BP20261130", due="2026-11-30T18:30:00+00:00"),
                               "id": "old-2"}],
        }
        ledger = {"rows": {}, "stock": {}}
        for i in range(24):
            k = f"BP2P-{i + 1:02}-laser"
            ledger["rows"][k] = {
                "marker": k, "series": "phase2-pilot", "booking": "unbooked",
                "due": f"2026-12-{5 + i // 4:02}T13:00:00+00:00",
                "original_due": f"2026-12-{5 + i // 4:02}T13:00:00+00:00",
            }
            ledger["stock"][k] = {"series": "phase2-pilot"}
        booked = "BP2P-01-laser"
        ledger["rows"][booked].update(
            booking="received", due="2026-11-30T11:00:00+00:00",
            buffer_id="test-existing-id", buffer_due="2026-11-30T11:00:00+00:00",
        )
        for i in range(8):
            k = f"BP202612{i + 5:02}"
            ledger["rows"][k] = {
                "marker": k, "series": "legacy-v4", "booking": "unbooked",
                "due": f"2026-12-{5 + i:02}T09:00:00+00:00",
            }
            ledger["stock"][k] = {"series": "legacy-v4"}
        for i in range(8):
            k = f"BP2G-test-{i}"
            ledger["rows"][k] = {
                "marker": k, "series": "phase2-fresh", "booking": "unbooked",
                "due": "2026-12-15T13:00:00+00:00",
            }
            ledger["stock"][k] = {"series": "phase2-fresh"}
        replan(ledger, snap, self.now)
        self.assertEqual(len(ledger["rows"]), 32)
        self.assertEqual(ledger["rows"][booked]["due"], "2026-11-30T11:00:00+00:00")
        self.assertFalse(any(x["series"] == "legacy-v4" for x in ledger["rows"].values()))
        dates, used = {}, set()
        for row in ledger["rows"].values():
            due = instant(row["due"])
            self.assertNotIn(due, used)
            used.add(due)
            day = due.astimezone(TZ).date()
            dates[day] = dates.get(day, 0) + 1
        self.assertTrue(all(v <= 4 for v in dates.values()))
        self.assertEqual(len(pending(ledger)), 23)
        old = copy.deepcopy(ledger)
        replan(ledger, snap, self.now)
        self.assertEqual(old, ledger, "A second run must not shift scheduled slots")


if __name__ == "__main__":
    unittest.main()
