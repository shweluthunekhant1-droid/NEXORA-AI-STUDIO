# NEXORA Video Quality and Release Acceptance

## Current verified boundary

The Kaggle notebook implements a resumable ten-clip Wan 2.2 TI2V-5B workflow at 512x288 and 24 FPS, targeting 121 frames per clip (about 5.04 seconds each). This is a generation experiment, not a persistent production worker. A Kaggle session reset can remove temporary models, clips, and continuation frames.

A technically valid MP4 is not necessarily a visually valid AI video. Container signatures, duration, and a successful FFmpeg decode do not detect temporal flicker, color corruption, subject drift, distorted anatomy, or broken scene continuity.

## New visual quality gate

Each clip now receives a five-frame contact sheet sampled across its duration. The operator must inspect the frames and type `APPROVE`. A clip without an approval marker:
- cannot be used as the next clip's continuation reference;
- blocks final assembly;
- remains available for inspection and possible retry while the Kaggle session files persist.

This is a human-in-the-loop gate. It does not automatically prove visual quality and it does not repair model artifacts. The operator must reject clips with neon color corruption, subject identity changes, severe flicker, or implausible motion.

## Required acceptance stages

1. **Source validation:** run notebook Section 0 and obtain `VALIDATION COMPLETE`. This CPU-only check does not replace CI jobs requiring PostgreSQL or Docker.
2. **Worker preflight:** verify the Kaggle GPU is available, ComfyUI starts, and all three model files appear in the live ComfyUI loader choices.
3. **Single-clip visual acceptance:** render one clip and inspect its five-frame contact sheet plus the full clip. Reject visible artifacts. Do not scale up to ten clips until the model output is acceptable.
4. **Multi-clip continuity:** approve every segment and inspect joins between segments. A final-frame continuation image alone does not guarantee semantic or temporal continuity.
5. **Final media verification:** verify MP4 container, H.264 stream, dimensions, frame rate, duration, complete FFmpeg decode, and audio-stream presence when audio is expected.
6. **Studio integration:** upload the final MP4 into the intended project and scene, reopen it from NEXORA, verify ownership/access controls, and run the Studio final-film readiness/finalize flow.
7. **Production worker acceptance:** configure a private, operator-controlled GPU endpoint, secure transport, authentication, job lifecycle monitoring, bounded retries, persistent object storage, cleanup, and operational monitoring. Kaggle is not a persistent worker.

## Product capabilities still requiring separate work or live validation

- A persistent GPU worker; Kaggle notebook sessions are temporary and user-operated.
- Real-time progress reporting from the worker to Studio, cancellation, timeout handling, and retry semantics under live load.
- Visual QA beyond manual contact-sheet review, including robust temporal flicker, color-shift, blur, and subject-consistency checks calibrated to avoid rejecting valid creative footage.
- Higher-resolution and longer-duration quality/performance testing.
- Verified voice and music generation, synchronization, and final audio mix. The current Kokoro language set does not establish Burmese voice support.
- End-to-end tests against a live GPU worker and persistent storage.
- A verified final film that is visually inspected; code presence and unit tests alone are insufficient.

## Resource and cost constraints

Do not claim that Wan 2.2 inference is available for free or continuously. The open model weights do not include hosted GPU compute. Render Free and an Android phone are not treated as Wan inference workers. Keep paid provider fallback disabled unless the owner explicitly changes the product's cost policy.

## Status vocabulary

- `source_validated`: CPU checks pass.
- `worker_preflight_passed`: required nodes/models are advertised and a GPU is visible; this still does not prove inference.
- `video_generation_verified`: a real generated clip was produced, decoded, visually accepted, and saved.
- `film_verified`: the assembled final MP4 passed technical checks, was visually inspected, and was reopened from the intended NEXORA project.
- `production_ready`: persistent worker, storage, security, monitoring, operational tests, and release checks all pass.

Never promote a lower status to a higher one based only on configuration or mocked tests.
