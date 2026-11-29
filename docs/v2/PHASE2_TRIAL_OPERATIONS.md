# BlinkPuzz live trial operations

## Schedule and consent

The initial allowlist pins all 24 reviewed pilot identities, episode seeds, video and cover hashes, original archive hash and artifact ID. The source is [Phase 2 run 46184564042](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46184564042). The eight-day trial has one current V4 control and three Phase 2 reels per day. Controls rotate through 10:00, 14:00, 18:00 and 21:00 Europe/Berlin. During the trial each clock receives six pilot assignments and two controls. A subsequent empty slot receives freshly generated stock. Four per day remains the ceiling.

The read-only audit checks the exact Instagram channel, all pages of Buffer posts and their stable markers and timestamps. Existing reservations take precedence. The trial starts on a whole Berlin day after the latest active booking. Original slot assignments and later collision repairs remain in the ledger. No post is edited or cancelled.

## Operating flags

The live controller reads `config/blinkpuzz-phase2/operation.json` on trusted main. The defaults in code are pilot selection off, generation off and two daily posts. Explicit GitHub repository variables override their corresponding file values, including an explicit false. `BLINKPUZZ_PHASE2_PILOT_ENABLED`, `BLINKPUZZ_PHASE2_AUTOGENERATE` and `BLINKPUZZ_DAILY_POST_COUNT` control these three settings. The existing repository variable `AUTO_PUBLISH` is required separately for every live writer. A reviewed configuration change can transfer ownership of free slots after readiness checks. Production-code and configuration pushes run staging only. The scheduled cycle or an explicit main-branch cycle performs booking.

The controller checks hourly at minute 37 UTC, subject to GitHub runner delays. Both Buffer write paths use the same concurrency group. Each trial booking requires verified public assets, a current queue read, an exact marker, a free due time, sufficient daily and queue capacity and a durable intent committed before submission. The receipt records the actual Buffer ID and due time. An ambiguous response leaves a reserved intent for subsequent readback. Turning trial selection off restores the legacy booking path with existing commitments protected.

## Inventory and serving

The 24 reviewed pairs are staged under `docs/media/phase2/pilots`. The generator targets three days of new inventory, with up to four renders per cycle. It derives seeds from the slot, generation version, previous accepted identity and retry number. It rotates eight weighted families and editions, rejects repeated identities and near-duplicate gameplay images, independently solves the public board, validates its displayed geometry and checks the audio and decoded video frames. New stock after the trial uses those seeds rather than replaying the pilots.

Fresh controls and generated media are stored as SHA-256-named GitHub Release objects. Pages deployment restores the required assets and verifies their digests. Both BlinkPuzz deployment jobs share a Pages lock. The booking gate downloads both complete public files, requires HTTPS and the correct image/video MIME, rejects redirects and checks the bytes again before creating the post. A bad asset is held while other verified stock remains eligible. Garbage collection protects unknown queue references and shared assets. A generated item can retire after its recorded completed Buffer submission is more than 45 days old. Its release object has another 14 days of grace after retirement from Pages. The reviewed pilot pairs are retained.

## Evidence and measures

On trusted main, `state/blinkpuzz-phase2/ledger.json` persists the slot plan, actual receipts, production failures and generated identities across runs. `state/blinkpuzz-phase2/tracking.csv` separates source, planned dates, public serving, Buffer state and Instagram receipt. Its 48- and 72-hour rows keep absent values empty.

`src/bp2_insights.py` imports owner-supplied Instagram Insights with a verified account, Instagram permalink, publication time and observation age. It rejects conflicting receipts and compares matching ages and Berlin clock slots, reporting by series, family and edition. Three pilot observations per family support descriptive review only. A Buffer scheduled or sent status is not an Instagram permalink or a measured outcome.

The offline rehearsal uses the same seed producer, Blender, FFmpeg, validation, storage identities and restartable ledger. It exercises two successive batches, plus the eight V4 controls. The queue tests include occupied slots, four-per-day and ten-in-queue caps, DST, stale snapshots, ambiguous and duplicate responses, corrupt hosted content and explicit kill switches. The rehearsal has no Buffer credential. [Development verification](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46212696816)
