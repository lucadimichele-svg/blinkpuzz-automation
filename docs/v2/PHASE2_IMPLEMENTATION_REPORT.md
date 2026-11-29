# Phase 2 creative production report

## Verified release

The downloadable collection contains **24 finished reels**, three per family, with 24 covers, 48 decoded gameplay and reveal stills, four contact sheets, 24 public boards, 24 independent proofs, episode and collection QA, and the editor scorecard. The inner ZIP contains 227 entries. GitHub lists the artifact as available until 28 December 2026 at 20:16 UTC. [Download the Actions artifact](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46184564042/artifacts/15279074319)

Run **46184564042** built commit `dd38178be02102a53c18c08b3490c024b27e7fa4` on `blinkpuzz-2-dev`. The test, 24-film render, upload, download and post-download verification steps all succeeded. The final local run of the same full test suite passed **1,885 tests** in 122.88 seconds, including 821 Phase 2 tests. [Successful GitHub Actions run](https://github.com/lucadimichele-svg/blinkpuzz-automation/actions/runs/46184564042)

| Measured on the downloaded collection | Result |
| --- | --- |
| Encoded media | 24 H.264/yuv420p videos at 1080 × 1920 and 24 fps, each with original mono AAC at 24 kHz |
| Running time | 15–21 seconds per reel, including 11–17 seconds to solve and 4 seconds of demonstration. Total 391 seconds. |
| Frame verification | All 9,384 frames decoded, including 7,080 solve frames. Largest frame luminance error 0.436 on the 0–255 scale. Largest grid-aligned 40-pixel patch mean error 2. |
| Motion and audio | 25–48 distinct downsampled reveal poses per reel. Decoded signed 16-bit audio RMS ranged from 407.32 to 1,359.05. |
| Geometry and mobile type | 705 tagged entity positions checked. Smallest measured distinguishing feature 3.16 pixels at 360 pixels wide. Minimum measured text contrast 5.08 to one. |
| Reading load | Up to 11 explanatory words or 17 visible words including labels and branding. |
| Diversity | 24 unique pilot boards plus 104 additional validated experiences. Closest gameplay pair was mechanical-fit episodes 13 and 21 at 40 differing bits out of 576. |

The workflow downloaded its upload and compared every byte with its build output. A separate download through the GitHub connector also passed CRC, inventory and SHA-256 verification. The outer GitHub artifact is 68,876,756 bytes with SHA-256 `e456d41a10e8b5a74243424695f61eb8c60f6390bf5ac5f98021403da2d0977e`. The enclosed `pilots.zip` is 68,876,622 bytes with SHA-256 `bf6553a44985491826256be59fb3c54bb62dc9eb92687f4146ea44426ccfae05`. All 227 file contents matched the local build. ZIP member timestamps and external file attributes differed between environments.

Visual review covered the four delivered contact sheets and intermediate reveal frames across all eight families. It caught a cover title obscuring the reference moth. The release uses a single-line cover headline, keeps the reference visible inside the square crop, and includes a regression test for it. The development work and artifact workflow were confined to the development branch.

## What was built

A seed and an edition produce a public board and a versioned `ExperienceSpec`. An independent solver reads that board without the proposed answer. The accepted witness drives the replay, while a separate geometry check examines the positions, sizes and orientations submitted to Blender. The opening frame contains the objective, any instruction and all the gameplay evidence. Every solve pose must match the same protected image region pixel for pixel before encoding.

| Family | Physical set and player action | Checked outcome |
| --- | --- | --- |
| Optical ray | Trace an emitter across machined mirrors to one of three crystals | Finite ray propagation with at least two reflections |
| Maze | Choose the numbered water gate connected to the citadel flag | Reachability from the exit and the complete open path |
| Visual search, new | Match a specimen in a drawer to the moth in the loupe | Exactly one shared forewing contour and eyespot count |
| Spot the mismatch, new | Compare two synthesizers in the same orientation | Exactly one unequal control state |
| Mechanical fit, new | Mentally rotate an insert to fit the press die | Exactly one insert and one angular alignment |
| Pipe routing | Fit a spare spool in its shown orientation | Exactly one continuous inlet-to-outlet trace through the gap |
| Gear train | Predict the red output wheel's rotation | Signed rotation through all edge contacts from the driver |
| Shadow reasoning, new | Find the tower with the displayed front silhouette | Exactly one matching orthographic projection of the voxel columns |

The three editions vary their public boards. Examples include different maze passages and connected gates, different control types on the paired machines, and different numbers of angular slots in the press. The six secondary families remain in the original catalog. The editorial audit records the selection rationale, and `editorial_catalog.json` computes word and rule counts from the legacy engines. [Editorial audit](PHASE2_EDITORIAL.md)

## Checks and reproduction

Install Blender, FFmpeg, both DejaVu font packages, Python 3.12 and the Python dependencies from the workflow. From the repository root run the following commands. The Phase 2 build uses a separate output path.

```sh
BLINKPUZZ_FULL_RENDER=1 python -m pytest -q tests tests_v2
python -m blinkpuzz2.phase2.collection
python -m blinkpuzz2.phase2.collection --verify build/v2/phase2/pilots.zip
```

The full run exercises the previous 20-film benchmark. The new seed suite validates 100 seeds per family and checks each generated scene. Negative fixtures relocate walls, mirrors, wheels, pipes and voxels, corrupt a die or moth contour, alter a control or stage a clue. Of the 104 additional experiences, the first eight deliberately test a three-reflection path, a long maze path, a three-spot moth, a one-step control change, near-aligned teeth, a border gap, a deep gear train and a partly hidden rear tower. The reserve IDs are in `additional_specs.json`.

The layout gate allows one objective and at most one standing instruction, together limited to 15 words. Measured type must fit the 55–950 by 205–1530 safe rectangle on the 1080 × 1920 canvas. Title and fitting audits retain actual glyph widths, boxes and contrast. The minimum permitted text contrast is 4.5 to one. Mesh measurements require a representative distinguishing detail of at least 3 pixels at 360-pixel phone width. The occupancy metric is the bounding rectangle of semantic anchors divided by the safe rectangle. It does not estimate the percentage of pixels covered by the objects.

The video audit compares every decoded frame with the corresponding authored pose in luminance at 135 × 240. A frame must score below 3 mean absolute error, and every 40 × 40 native-pixel area must score below 30 mean error. SHA-256 covers each delivered file. The structural check compares board identities and per-family configurations. A separate 576-bit horizontal-gradient hash on a gameplay crop checks all 276 pairs. Two gameplay crops differing in four bits or fewer fail. Neither the geometry checks nor the hash can measure how similar two editions feel to viewers.

## Editorial limits and rights

These are fixed-camera miniature sets. Cycles runs on CPU at nine samples and 810 × 1440 for the 3D plates. Native 1080 × 1920 compositing supplies typography, traces, moving parts and the final framing. Proof tracks use 12 authored poses per second in the 24-fps stream. Rigid parts retain their baked light and shadow during motion. The local Blender build lacks the optional OpenImageDenoise device, and fine material grain is visible. Higher-sample plates and relit animated parts would address those specific limitations. No paid asset or synthesis service was used.

The geometry, material layouts and sound events are original procedural assets. Rasterized typography comes from the DejaVu fonts distributed by Debian under the Bitstream Vera/DejaVu license. The comparison page uses actual decoded video frames. Phone-scale inspection still leaves fine eyespots, thin gear teeth and the maze pennant worth checking with viewers. The downloadable CSV leaves two-second comprehension, perceived difficulty and reveal delight **UNRATED** for all 24. [Opening-frame comparison](PHASE2_BEFORE_AFTER.md)

## Changed files

| Location | Files and purpose |
| --- | --- |
| `blinkpuzz2/phase2/` | `__init__.py`, `experience.py`, `games.py` define the public experience, catalog selection, game generation and independent solvers. |
| `blinkpuzz2/phase2/` | `stage.py`, `sets.py`, `objects.py`, `geometry.py` define the meshes, eight layouts, projection and geometric audits. |
| `blinkpuzz2/phase2/` | `blender_render.py`, `bake.py` render and cache the Cycles plates, object atlases and camera receipts. |
| `blinkpuzz2/phase2/` | `film.py`, `sound.py`, `media.py`, `collection.py` compose, score, encode, verify and package the collection. |
| `tests_v2/` | `test_phase2.py` covers seed replay, displayed geometry, deliberate faults and collection contracts. |
| `.github/workflows/` | `blinkpuzz-phase2.yml` builds and uploads only on the development branch, downloads its own artifact and verifies the round trip. |
| `docs/v2/` | `PHASE2_EDITORIAL.md`, `PHASE2_BEFORE_AFTER.md`, `phase2-review/first-frames.jpg`, `PHASE2_IMPLEMENTATION_REPORT.md` document decisions, screenshots and results. |
