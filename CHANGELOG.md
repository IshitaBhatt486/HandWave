# Changelog

HandWave follows [Semantic Versioning](https://semver.org/).

## Unreleased

### Added

- One line under the live gesture says why nothing happened, for example
  "Hold it a little longer" or "No action is set for this gesture".
- Gesture tutorial: step 3 of setup, a dashboard button and the tray menu.
  You perform each default gesture and HandWave confirms it live. Every step,
  and the whole tutorial, can be skipped.
- `scripts/gesture_field_test.py`: manual webcam test of every gesture under
  normal, low and good lighting. Each run is saved as a new `test_n` column in
  a CSV file.

- Diagnostics charts: recognition rate, latency, CPU and memory over the last
  minute, with a hover readout.
- **Configure Gestures** combines the gesture tutorial and the gesture
  bindings: practise all gestures, or **Try** one, right next to what it does.
  It replaces the separate Gesture Tutorial button and the Settings tab
  "Gestures & Actions".

### Changed

- New green look matching the icon: rounded raised cards with soft shadows,
  3D buttons that press in, Poppins for headings and numbers (bundled, SIL
  OFL), and one persistent header with the logo and page navigation.
- The camera image is mirrored, and left/right gestures (pointing and swipes)
  are named from your side. Previously they were reversed.
- The tray icon is the HandWave logo (with a green dot while recognising)
  instead of a plain ring. Source runs on Windows now show the HandWave icon
  in the taskbar instead of Python's.

### Fixed

- Fists are no longer read as thumbs up, and every gesture is recognised more
  often: accuracy 81.2% → 85.1%, false triggers 4.9% → 3.3%. Hands are now
  measured in their real shape instead of the squeezed shape of a wide camera
  image, and the thumb is judged by its gap to the folded fingers.
- A test left a microphone recovery timer running, which later opened a real
  audio stream that was never closed and crashed the test run. Tests can no
  longer open the real microphone, and a discarded clap detector now closes
  its stream first.
- Swipes, especially up: measured from the turning point, tolerant of
  one-frame pose misreads, accept a slight arc, and are no longer swallowed by
  the cooldown of the pose they started from. The starting pose (Pointing Up,
  Open Palm) no longer fires during or right after the swipe, and the return
  stroke no longer fires the opposite swipe.

## 1.1.0 - 2026-11-08

### Added

- First-run setup (gestures, camera, double-clap, auto-pause, theme). Rerun it from the tray menu.
- Auto-pause while another app uses the camera, during calls, or while chosen programs run.
- Gesture macros: sequences of keys, shortcuts, media/mouse actions, text and waits.
- The camera starts when HandWave opens (can be turned off), and a Reduce motion option.
- Experimental macOS support: native media keys, ⌘/⌥ shortcuts, Spaces and
  Mission Control, AVFoundation camera, start at login. Untested on real Macs;
  see [docs/macos.md](docs/macos.md).
- Optional faster hand model and camera debug overlay (Settings → Camera).
- Release builds on GitHub Actions when a version tag is pushed, with optional
  optional code signing through the SignPath Foundation.
- A PowerShell installer (`scripts/install.ps1`) that downloads a release,
  verifies its checksum and adds a Start Menu shortcut.
- Licence compliance for the builds: every build ships `LICENSE` and a generated
  `THIRD_PARTY_LICENSES.txt`, the installer shows the licence, and the Help
  dialog shows the GPL notice. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### Changed

- New minimal interface with warm-black and ivory themes and subtle animations.
- A held pose now fires in about 0.35 s instead of 1.1 s; two-hand tracking
  costs 23 ms per frame instead of 44 ms.
- Gesture rules tuned on HaGRID: accuracy 58.8% → 81.2%, false triggers 13.3% → 4.9%.
- The portable exe is 164 MB instead of 292 MB.
- Profiles, templates and custom gestures are stored with your settings in
  `%APPDATA%\HandWave\config` (or `~/Library/Application Support/HandWave` on
  macOS), also when running from source. Existing files are copied over once.
- Repository layout: helper scripts live in `scripts/`, build specs in
  `packaging/`, and dependencies in `requirements.txt` / `requirements-dev.txt`.

### Fixed

- Diagnostics showed 0 MB of memory on 64-bit Windows.
- A camera read glitch could stop recognition; it now retries and reopens the camera.
- The camera preview grew with every frame and pushed controls off screen.
- Fingertip indicators were offset when the preview was cropped.
- An intermittent native crash at startup, caused by the order in which Qt and OpenCV loaded.
- The Windows build no longer bundles the developer's local `settings.json`.
- Gesture history and action log rows disappeared after switching to the light theme.
- The per-gesture Cooldown box was too narrow and showed "fault" instead of "Default".

## 1.0.0-rc.1 - 2026-09-06

First release candidate.

- Dark and light dashboard with live confidence, gesture history and diagnostics.
- Rebindable gestures with per-gesture sensitivity and enable switches.
- Separate capture, recognition and action threads with a latest-frame buffer.
- Portable exe and per-user NSIS installer.

Known limitations: Windows only, binaries are not code-signed, and recognition
quality depends on lighting and camera placement.
