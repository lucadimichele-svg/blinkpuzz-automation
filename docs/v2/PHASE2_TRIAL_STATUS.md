# BlinkPuzz trial release — 29 November 2026

At 2026-11-29 16:01 Europe/Berlin, the read-only Buffer audit confirmed all ten existing bookings for @blinkpuzz. The release cycle recorded zero new trial bookings. The next booking depends on a free Buffer place. Instagram deliveries and Insights for the experiment are still pending. Queue audit [46275991237](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46275991237).

## Existing Buffer commitments

| Berlin time | Challenge ID | Buffer post ID | Buffer status |
|---|---|---|---|
| 2026-11-29 19:30 | BP20261129 | 6b05ef24700a24460eb9c766 | scheduled |
| 2026-11-30 12:00 | BP20261130N1 | 6b073414c06d6883dad92810 | scheduled |
| 2026-11-30 19:30 | BP20261130 | 6b073414b1da0f86e4970e9f | scheduled |
| 2026-12-01 12:00 | BP20261201N1 | 6b08646e8f7637ef7dc6795f | scheduled |
| 2026-12-01 19:30 | BP20261201 | 6b0881c31fa40915828d3a1c | scheduled |
| 2026-12-02 12:00 | BP20261202N1 | 6b09b2ae015034238d41f5e7 | scheduled |
| 2026-12-02 19:30 | BP20261202 | 6b09d31bec27d4f87e4127a3 | scheduled |
| 2026-12-03 12:00 | BP20261203N1 | 6b0af3f9c2294c5dfcd7998c | scheduled |
| 2026-12-03 19:30 | BP20261203 | 6b0b7460c2c05b6cf4b4fe90 | scheduled |
| 2026-12-04 12:00 | BP20261204N1 | 6b0c39b87409e3e862849519 | scheduled |

## Planned trial slots

Each cell identifies the reel reserved in the planner. Time columns use Europe/Berlin. Pilot numbers correspond to the reviewed archive. The V4 control changes clock position each day.

| Date | 10:00 | 14:00 | 18:00 | 21:00 |
|---|---|---|---|---|
| 2026-12-05 | V4 control | BP2P-01-laser | BP2P-02-maze | BP2P-03-search |
| 2026-12-06 | BP2P-04-mismatch | V4 control | BP2P-05-fit | BP2P-06-pipes |
| 2026-12-07 | BP2P-07-gears | BP2P-08-shadow | V4 control | BP2P-09-laser |
| 2026-12-08 | BP2P-10-maze | BP2P-11-search | BP2P-12-mismatch | V4 control |
| 2026-12-09 | V4 control | BP2P-13-fit | BP2P-14-pipes | BP2P-15-gears |
| 2026-12-10 | BP2P-16-shadow | V4 control | BP2P-17-laser | BP2P-18-maze |
| 2026-12-11 | BP2P-19-search | BP2P-20-mismatch | V4 control | BP2P-21-fit |
| 2026-12-12 | BP2P-22-pipes | BP2P-23-gears | BP2P-24-shadow | V4 control |

## Production evidence

The integrated release rehearsal passed 866 tests and rendered eight fresh reels across two runs. The full development suite passed 1,913 tests with one skipped. [Release rehearsal](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46274968674) · [Development suite](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46274444671)

The final staging check verified the public MIME types and complete SHA-256 digests of 24 pilot and eight control video/cover pairs. All 64 files also passed a second download check. [Staging run](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46274912460)

Trusted main has generated and publicly verified 8 new seed-based reels from 8 families, in addition to the original 32. Frame QA decoded 3,120 frames. The rolling controller is enabled at four slots per Berlin day and scheduled hourly at minute 37 UTC. The durable stock target is three days. [Automatic activation run](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46275306247) · [Production and queue cycle](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46275596180)

The repository's live CSV records future Buffer receipts and leaves absent Instagram evidence empty. [Live tracking](https://github.com/lucadimichele-svg/blinkpuzz-automation/blob/main/state/blinkpuzz-phase2/tracking.csv) · [Full 24-pilot collection](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46184564042/artifacts/15279074319)
