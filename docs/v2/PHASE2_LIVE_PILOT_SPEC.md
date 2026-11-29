> **SUPERSEDED (2026-11-29):** The owner now requires **all 24 pilots**, **four Reels/day**, and **automatic ongoing new-seed generation**. Follow [`PHASE2_FULL_TRIAL_AND_AUTOPRODUCTION.md`](PHASE2_FULL_TRIAL_AND_AUTOPRODUCTION.md) instead of the six-Reel/two-daily limits below. This historical document remains for audit only.

# BlinkPuzz Phase 2 — Controlled Instagram Pilot Integration

Status: implementation contract and first live experiment authorization from owner ("Also sollten wir diese jetzt einbauen um sie zu testen"). NOT evidence that posting or queue integration has happened yet.
Audience: @blinkpuzz only, using existing GitHub Pages + Buffer infrastructure.
Development branch: blinkpuzz-2-dev. Create reviewed integration commits and clear deployment gate before any main change.

## Decision and scope

The owner approves a limited real-world comparison to determine whether Phase 2 minigames are stronger than current V4. Do NOT activate the 24-film collection at once or replace ongoing automation. Stage six pilot formats initially:

- episode `01-laser` — beam tracing
- episode `02-maze` — passage finding
- episode `04-mismatch` — spot the changed control
- episode `05-fit` — mechanical matching
- episode `06-pipes` — connect a pipe
- episode `07-gears` — output rotation

Keep `03-search` and `08-shadow` out of the FIRST wave because fine distinguishing features need mobile comprehension testing. Reserve other episodes as alternates only after a measured review.

**No new daily slots:** Existing schedule stays 12:00 and 19:30 Europe/Berlin, maximum two @blinkpuzz posts/day. One experimental Reel and one legacy/control Reel per test day, alternated across the two clock times over six comparable days (3 experimental at noon / 3 at 19:30). Never override an existing live Buffer queue post or send more than one post per slot.

## Hard operational rules (must be tested)

1. Audit repository `src/publish.py`, `src/schedule.py`, `src/validate.py`, `src/batch.py`, `src/visual_v4_inventory.py`, `.github/workflows/blinkpuzz-daily.yml`, `.github/workflows/blinkpuzz-refill.yml`, and the actual Phase 2 artifact run 46184564042, artifact 15279074319. Code assumptions alone are insufficient.
2. Stage *only* six selected, already reviewed MP4s and their matching JPEG covers, not 24. Download the immutable verified `blinkpuzz-phase2-24-pilots` artifact; validate ZIP contents, SHA-256, film metadata and attribution before preparing media. Document the exact head SHA and selected media digests.
3. Preserve all existing 12:00 / 19:30 planned posts. Queue lookahead may already be full (Buffer Free maximum 10); **the pilot starts at the first viable unbooked schedule window**, not at a guessed calendar date or by displacing existing posts. Resolve actual free slots from live Buffer read-only queue on execution; fail closed if unavailable. If no slots are free, do not claim tests were scheduled.
4. Integration must be **opt-in and restricted**: exact Instagram channel match `@blinkpuzz`; preserve `AUTO_PUBLISH`, duplicate `Challenge ID: BPYYYYMMDD[slot]` safeguards, existing reserved timestamps, and global Buffer 10-slot cap. Stage all as dry-run before scheduling. Introduce `BLINKPUZZ_PHASE2_PILOT_ENABLED` default false plus an explicit six-item allowlist. No changes to unrelated accounts or workflows (particularly Dreamy Elsewhere and Vibsnaxx).
5. Existing `src/publish.py` ranks V4 before experiment/V3. On unoccupied slots only, use a rigorously tested pilot candidate priority; never automatically promote an entire creative version. Never overwrite or replace an already queued or sent legacy post. Use distinct version + experiment identifier in metadata, BUT retain correct base challenge ID for deduplication. No duplicate or unexpected time slots even after workflow retries/re-runs.
6. GitHub Pages serves media from `docs/` on main; dev-branch artifact URLs are **not directly playable by Buffer/Instagram**. Use an audited staging/deploy path for selected MP4/JPG that does not make preview ZIPs public inadvertently. Verify actual HTTPS video URL and MIME status 200/206 before scheduling. Settle media hosting and Pages deployment order explicitly (staging docs/ alone does not trigger main daily workflow because `docs/**` is ignored). A separate safe deployment step may be required.
7. For pilot posts, short, English captions with a single question and optional invitation to answer; no in-caption spoiler before reveal if already in-video; label test ID for attribution. Avoid misleading artificial engagement tactics.
8. Do not fetch, reveal or change credentials in untrusted contexts. Production-only workflow may access existing `BUFFER_API_KEY`; dev render/review workflow may not. Do not require manual key sharing or new paid services.
9. Keep production from generating/queueing a second post for a slot reserved for an experimental Reel. Both scheduled and unscheduled reservations should be handled deterministically and race-safely. Queue-writing jobs already use concurrency group `blinkpuzz-buffer-queue`; preserve it and verify dry-run against a complete mocked queue.
10. DO NOT merge a large development branch into main: it contains unrelated WIP and source artwork. Deliver a small, isolated, auditable integration PR/cherry-pick with CI and rollback instructions. Live deployment only once staging, checks, exact-account/channel verification and free-slot check pass.

## Recommended orchestration

- Stage selected assets to an isolated pilot media namespace `docs/media/phase2/<digest>-<episode>.mp4` (or equivalent) accessible from GitHub Pages, with a durable JSON manifest mapping episode ID, proof digest, semantic content ID, source artifact and original file SHA.
- If the publisher expects flat `docs/media/*.json`, add a separate allowlisted manifest loader and candidate resolver instead of altering existing manifests. Explicitly ignore legacy manifests for the six reserved pilot slots.
- Create a dedicated pilot planner `src/phase2_pilot.py` operating in read-only/dry-run mode by default, which reads actual Buffer queue and chooses next free viable slots in pairs; alternates time-of-day. It must NOT reserve or schedule a date/time already occupied in Buffer or planned for another production candidate unless that candidate has not been queued and the pilot is explicitly authorized.
- If race-safe slot reservation cannot be proven from current scheduling behavior, do not auto-publish; output a staged, reviewable schedule and report the blocker.
- Only if verified, enable `BLINKPUZZ_PHASE2_PILOT_ENABLED=true` to queue strictly the six allowlisted candidates. This pilot toggle must be easy to disable without affecting existing production.
- Do not infer publication from Buffer status. Verify Instagram delivery separately (screenshots or connected Insights).

## Measurement & reporting

Create `docs/v2/PHASE2_LIVE_TEST_TRACKER.csv` with columns:
`experiment_id,puzzle_id,mechanic,video_sha256,variant,slot_local,buffer_post_id,buffer_status,instagram_post_url,instagram_confirmed_at,measurement_age_h,views,reach,avg_watch_seconds,reel_duration_seconds,likes,comments,shares,saves,follows,notes`.
Leave all unobserved metrics blank. Record 48h and 72h after each live publish, using equal post age (not only calendar-day aggregates). A control group of legacy reels is essential; randomize or at least alternate new/old clock slots to reduce time-of-day confounding. Compare per 100 views and retention fraction; acknowledge tiny sample and different formats.
- Primary diagnostic outcomes: watch fraction `avg_watch_seconds / reel_duration_seconds`, shares/100 views and follows/100 views.
- Secondary: comments/100, saves/100, reach and views.
- No fabricated Instagram analytics, Buffer scheduling != delivered, empty tracker != learning loop.
- No guaranteed timing of results.
- Clear final report: exact live booked status, dates, skipped occupied slots, errors, expected/actual destinations, and rollback status.

## Quality gates before live scheduling

- Selected original videos must pass existing Phase 2 proof/QA and actual media checks, including stable audio.
- On a 360px wide screenshot inspect key parts: mirror angles, gate/flag, mismatch control, fitting teeth, pipe gap, gear engagement. For questionable small features, choose a clearer alternate edition or reject that test format without forcing six.
- Check every reel can be understood from its first frame without a multi-page explanation; no memory workload.
- Run a mocked Buffer queue test including full queue, existing post on candidate slot, simultaneous jobs, malformed dueAt, duplicate markers, missing/unhosted media and switch disabled.
- Existing regular two-per-day schedule remains intact unless already-booked posts dictate delayed test start.
- Positive live posting requires explicit owner approval already granted for a controlled *test* only; never activate general V2/Phase2 publishing or more than six candidates without further owner approval.
- Immediately rollback pilot-only selector on unexpected duplicate, wrong channel, missing media, or failed queue verification; main legacy pipeline must continue.

## Codex required deliverables

1. Implementation on dev branch and a narrow integration PR / exact commits for later main review; no blind merge.
2. Verified test run with simulated Buffer queue scenarios.
3. Media staged on accessible hosting with exact checksums or honest blocker report.
4. Read-only schedule/queue audit against current real Buffer state (only in trusted environment), with actual start dates and 6 pairings.
5. Limited six-video rollout, only after technical gates and the enable switch, with logged Buffer IDs; do not claim actual Instagram uploads until verified.
6. Tracker template populated with IDs, slots and measurable outcomes once actually known.
7. Documentation of pilot-only kill switch and reversal. No changes to Vibsnaxx/Dreamy workflows or account configurations.

**Definition of done:** six exact Phase 2 episodes are safely scheduled into previously empty @blinkpuzz slots and can be verified in Buffer, their videos are publicly fetchable by Instagram, and the original automation continues unchanged. Otherwise describe which specific condition prevented live scheduling and what remains, rather than asserting success.
