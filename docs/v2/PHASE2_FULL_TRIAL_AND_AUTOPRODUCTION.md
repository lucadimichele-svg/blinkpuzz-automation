# BlinkPuzz 2.0 — FULL 24-REEL LIVE TRIAL + CONTINUOUS AUTOPRODUCTION

**Priority:** This replaces the earlier six-Reel/two-post-per-day integration proposal `docs/v2/PHASE2_LIVE_PILOT_SPEC.md`. These updated owner preferences are explicit and supersede the six-Reel cap. Work only for `@blinkpuzz`; never modify any other account's publishing workflow or assets.

**Authoritative owner updates (Nov 29 2026):**
1. **Test ALL 24 completed Phase 2 episodes**, without omitting search/shadow or selecting only six. The owner understands this is exploratory: no need to filter all unfamiliar puzzle genres before testing.
2. **Increase daily frequency back to FOUR Instagram Reels** for faster early readout.
3. **Continuous automatic generation** is a core acceptance condition. The 24 current pre-rendered MP4s are the initial test inventory. The system MUST subsequently generate new seeds, validate, render, serve and schedule fresh playable Reels without any recurring manual Codex intervention or manual file refill.
4. Four per day is a test-phase setting, not proof of optimal long-term volume. After the experiment, review actual Instagram outcomes.

## Existing implementation, verified from code
- `blinkpuzz2/phase2/experience.py`: `make(family, seed, edition)` proposes new reproducible experiences for eight families, accepts arbitrary integer seeds, with `edition in 0..2`. `validate` recomputes an independent witness; `collection` currently generates a fixed set of 24 pilots + 104 additional unique specs for benchmarking.
- `blinkpuzz2/phase2/collection.py`: batch benchmark calls `collection()` with default seed and writes a collection archive. It is not a continuous daily planner, does not queue to Buffer and does not create new inventory forever.
- `blinkpuzz2/phase2/bake.py`, `blender_render.py`, `media.py`: real offline Blender-based production and video QA; existing procedural 3D grammar library is reusable. Blender rendering CPU cost and cache behavior must be benchmarked for sustained four/day production.
- `src/schedule.py` on `main` still defines 12:00/19:30 only; `src/publish.py` only ingests flat `docs/media/*.json` manifests from Pages, prioritizes V4; it does not recognize Phase 2 `ExperienceSpec` or nested archive folders. Existing queue refiller runs several times per day with Buffer's maximum ten queued posts. **Therefore do not claim auto-publishing is already integrated.**
- Existing live `main` is active for @blinkpuzz; auto-publishing enabled. Avoid duplicate/timing collisions with already scheduled posts. Media in GitHub Actions ZIP is NOT directly a publicly hosted Buffer video URL.
- Existing artifact: Phase 2 run 46184564042, artifact `blinkpuzz-phase2-24-pilots` id 15279074319. It contains twenty-four verified MP4s, covers, proof/spec/QA and contact sheets. Preserve exact checksums when importing.

## A. LIVE FIRST TRIAL: all 24, four daily

**Default experiment design (owner may revise):**
- **4 total Instagram Reels/day**, propose 10:00, 14:00, 18:00, 21:00 Europe/Berlin; exact first dates and slots must come from real read-only Buffer queue and existing commitments. Do not backfill old slots or cancel already queued posts. Do not claim a particular start day before inspecting queue.
- **3 Phase 2 + 1 current legacy V4 per day** over **8 test days** = 24 new + 8 old/control = 32 slots. Interleave old posts at different clock slots day-to-day rather than always putting control at the weakest time. Across 8 days, each clock slot receives exactly two legacy posts and six Phase 2 posts. Spread the eight families and three editions across different times of day; no consecutive same-family entries where avoidable.
- Allow imperfect existing queue to extend start/length without forcing retroactive edits; never exceed four posts/day or more than one post per slot. Existing two-slot cadence stays valid for booked posts; new 10:00/14:00/18:00/21:00 schedule applies only to future unbooked daily slots after a verified cutover point.
- All 24 unique episodes appear once. Keep an explicit allowlist mapping episode/puzzle_id SHA to planned slot and time; do not loop/repost within pilot.
- Buffer Free holds ten queued posts, not ten posts/day. Refill after a slot frees while respecting concurrency, 10 cap, existing posts and Pages readiness.
- Every Phase 2 caption includes an unambiguous `Challenge ID` with stable dedupe marker plus `BP2P-<episode>` experimental key; public caption remains short and engaging, English. Do not leak answer in caption before solve if already revealed in-video.
- Already-scheduled control posts can count toward comparison if exact time and format verified; don't displace them. If a day ends with fewer than four because queue or hosting failed, record it accurately; reschedule only into later free slots.

### Critical release safeguards

1. **Dev branch implementation only first.** Do not merge the full working development branch (contains unrelated workflows). Propose isolated cherry-pick or focused integration PR targeted at `main` only once test gates pass; scope to @blinkpuzz.
2. Read-only audit the actual Buffer queue for @blinkpuzz before making live writes. Only trusted `main` workflow may read `BUFFER_API_KEY`; never expose credential to dev fork/preview or logs. If read-only audit is blocked, report and stop.
3. Use current queue protections: exact Instagram channel match, `AUTO_PUBLISH`, no repeated Challenge ID, no scheduling into occupied dueAt, no more than ten queued posts, no extra posts beyond four/day, strict concurrency group for all Buffer writes, fail closed on ambiguous dueAt, timezone or channel.
4. Require dedicated flag `BLINKPUZZ_PHASE2_PILOT_ENABLED` (disabled by default in code, enabled only for the specific authorized experiment after readiness verification) and `BLINKPUZZ_DAILY_POST_COUNT=4` test cadence. Turning off Phase 2 must not disable legacy publishing.
5. Must integrate safely with existing legacy generation and publishing. Legacy `batch.py` and V4 inventory tools only generate prior slots and current publish logic picks them by filename rank. Do not accidentally generate the same extra legacy content for new pilot slots or change @dreamy_elsewhere scheduling.
6. Media delivery: stage only the 24 approved MP4/JPG in a dedicated Pages `docs/media/phase2/` namespace or another already proven accessible public media host. File digests and manifest source recorded. Pages deploy must run after assets stage, since `docs/**` commits on main are ignored by current daily production trigger. Verify HTTPS video MIME and actual byte serving before any Buffer scheduling.
7. No hidden Instagram posting without stage tests. Save public proof records, destination, dueAt and Buffer result. Buffer status is scheduling only; separate Instagram confirmation is required.
8. No third-party paid services, changed credentials, unrelated account access or mass-action experiments.

## B. CONTINUOUS AUTOPRODUCTION (do not skip)

**Goal:** After initial 24 samples are exhausted, the automation keeps running automatically with new instances of all eight Phase 2 families.

Create separate, seed-driven production workflow:
1. Detect next empty slots from schedule, actual Buffer queue and durable generated inventory. Target enough unqueued inventory for rolling **3–7 days** while respecting repository storage, total Action runtime and Pages/Buffer constraints.
2. Pick eight-family rotation with adjustable editorial weights; generate new `make(family, seed, edition)` spec, reject semantic duplicates and near-duplicate scenes, validate oracle and displayed geometry. No static 24-episode loop. A repeatable seed rule based on stable slot plus version + last used identity should avoid duplicates; persist a durable ledger across reruns and workflow restarts.
3. Auto-bake Blender procedural scene with cached reusable geometry (only if cache validity provable); render 1080x1920 H.264/AAC, original sound and covers, verify media and scene proof, time budget. If an engine cannot reliably render inside Actions limits, document and optimize/rebalance instead of silently publishing old V4.
4. Stage only validated MP4/JPG/JSON to accessible GitHub Pages; deploy and verify URLs before queueing. Separate render/deploy/publish stages. Do not commit gigantic unbounded raw archives to Git; prune safely only content no longer needed by queued Buffer posts or live URLs. Prefer artifact/branch/media storage strategy compatible with existing Pages system.
5. Refill Buffer from manifest once hosted, with existing queue concurrency and guardrails. If a video fails QA, retry generation with a new seed, use other verified stock or skip the slot; **never post broken puzzles**, never requeue duplicates, never reuse the 24 pilots as a permanent loop.
6. Unit and integration test at least two rolling production cycles with mocked Buffer, empty/full queues, timezone/DST, failed hosting, media checksum mismatch, duplicate response and workflow retry. Verify actual GitHub Actions production outputs after integration.
7. Provide a **kill switch** for auto-generation and pilot selection independently of regular legacy pipeline. Log 'generated', 'deployed', 'queued' and Instagram-confirmed statuses separately.

**Important distinction:** A working callable generator is not the same as an autonomous operating system. Code currently supports generating indefinitely many seed variants *within eight fixed families and three edition types*, not discovering fundamentally new game families or limitless new 3D worlds. If user later wants autonomous conceptual invention, that is a separate creative R&D capability and should not be misrepresented as existing.

## C. TRACKING & EVALUATION

Create durable CSV or Sheet report with:
- exact series (Phase 2 vs legacy V4), experiment_id, episode/seed/edition/family, source video digest, planned UTC/local slot, actual Buffer post ID/status, verified Instagram post URL/time, 48h/72h measurements, views, reach, average watch time, duration, likes, comments, shares, saves, new follows.
- equal post age and rotated clock-slot comparisons; calculate normalized engagement and watch fraction, while keeping missing values empty.
- Track outcomes by family, not solely all-new vs all-old, and by edition. Flag tiny per-family sample (three episodes) and do not claim statistical winner.
- Use only actual Instagram Insights; never infer delivery or engagement from Buffer queue status.
- After 24 first pilots, review whether four/day remains appropriate; any expansion beyond four requires additional approval.

## D. REQUIRED CODEX DELIVERY

1. Read this updated brief INSTEAD of obeying the old six-Reel/two-per-day limit. Audit actual latest `main` and dev branch, recognize unrelated live-account workflows and preserve them.
2. Implement all 24 live-pilot allowlist, new slot planner, optional four/day publishing schedule, durable identity/deduplication, Pages deployment strategy, QA/staging gates, and rolling seed-driven auto-production. Simulate all failure states and future rolling cycles.
3. A narrow, safety-reviewed integration change and actual read-only Buffer queue discovery. Never claim active/test posts without specific Buffer post IDs and confirmed URLs.
4. Once safe and authorized, activate solely the limited pilot of 24 reels at four/day on next available free slots; do not overwrite existing posts. Provide exact dates/times and counts, or an actionable reason why staging is blocked.
5. Provide an actual successful CI test run with test results, production artifacts/manifests, and precise user-facing status. Clearly separate initial static inventory from automated new puzzle generation.
6. Keep unrelated live workflows, Buffer channels and other brands untouched.

**Definition of done:** (a) all 24 reviewed pilots have been queued once, in appropriate future available slots at up to four/day, with transparent status; (b) validated seed-driven, automated Phase 2 generation is connected to rendering, hosting and publishing, with zero need for manual Codex top-ups; and (c) no unrelated publishing change. If any step is unproven, report the exact blocker and don't claim complete.
