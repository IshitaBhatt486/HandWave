"""Manually test every gesture with the webcam under three lighting conditions.

Usage (from the repository root, with HandWave's recognition switched off):

    .venv\\Scripts\\python.exe scripts\\gesture_field_test.py
    .venv\\Scripts\\python.exe scripts\\gesture_field_test.py --csv my_results.csv --timeout 8
    .venv\\Scripts\\python.exe scripts\\gesture_field_test.py --gestures "Finger Swipe Up" "Hand Swipe Up"

The run goes through the lighting conditions in order (normal, then low, then
good). For each condition it asks you to set the lighting up, then asks for
each gesture in turn. You press SPACE, perform the gesture, and the script
records whether the real recognition pipeline (same filter and swipe
recognizer as the app) saw it within the time limit.

Results are added to the CSV as the next column, ``test_n`` (test_1 on the
first run, test_2 on the next, and so on). Each row is one lighting/gesture
pair; a cell is ``PASS 0.84s``, ``FAIL (saw Pointing Up)``, ``FAIL (no hand)``
or ``SKIP``. Each condition also gets a ``_brightness`` row (mean frame
brightness, 0-255, so you can check "low" really was darker) and a ``_score``
row. Nothing is sent to the operating system: no media keys, no hotkeys.

Keys in the window:  SPACE start / continue   S skip   R retry   Q or Esc quit
(quitting saves the results recorded so far).
"""

from __future__ import annotations

import argparse
import sys
import textwrap
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2  # noqa: E402

from handwave.diagnostics.manual_test_log import record_test_column  # noqa: E402
from handwave.gestures.practice import PracticeStep, PracticeTracker, practice_steps  # noqa: E402
from handwave.vision.camera_manager import mirror  # noqa: E402
from handwave.vision.overlay_text import put_text  # noqa: E402

CONDITIONS = {
    "normal": "NORMAL lighting: your usual room light, nothing changed.",
    "low": "LOW lighting: dim the room, e.g. main lights off, lit mostly by the screen.",
    "good": "GOOD lighting: bright, even light in front of you (lamp or window facing you).",
}
WINDOW = "HandWave gesture test"
DEFAULT_CSV = ROOT / "manual-tests" / "gesture_tests.csv"


class Quit(Exception):
    """The tester pressed Q or Esc."""


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV, help=f"Results file (default: {DEFAULT_CSV})")
    parser.add_argument("--camera", type=int, default=0, help="Camera index (default 0)")
    parser.add_argument("--timeout", type=float, default=10.0, help="Seconds allowed per gesture (default 10)")
    parser.add_argument("--conditions", nargs="+", choices=tuple(CONDITIONS), default=list(CONDITIONS),
                        help="Lighting conditions to run, in order (default: normal low good)")
    parser.add_argument("--gestures", nargs="+", metavar="GESTURE",
                        help="Only these gestures (default: every default gesture)")
    parser.add_argument("--fast-model", action="store_true", help="Use the faster, less accurate hand model")
    return parser


def wrap(text: str, width: int = 62) -> list[str]:
    return textwrap.wrap(text, width) or [""]


def compose(frame, lines: list[str], banner: str | None = None, banner_color=(110, 169, 201)):
    """Return a 960-wide display frame with instructions over a dark band."""
    display = cv2.resize(frame, (960, int(frame.shape[0] * 960 / frame.shape[1])))
    height = display.shape[0]
    band_top = height - 34 * len(lines) - 26
    shade = display.copy()
    cv2.rectangle(shade, (0, band_top), (display.shape[1], height), (14, 14, 16), -1)
    display = cv2.addWeighted(shade, 0.72, display, 0.28, 0)
    for row, line in enumerate(lines):
        put_text(display, line, (24, band_top + 34 * (row + 1)), 0.75, 1)
    if banner:
        cv2.rectangle(display, (0, 0), (display.shape[1], 64), (14, 14, 16), -1)
        cv2.putText(display, banner, (24, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.1, banner_color, 2, cv2.LINE_AA)
    return display


class FieldTest:
    def __init__(self, args: argparse.Namespace) -> None:
        from handwave.gestures.gesture_engine import GestureEngine
        from handwave.vision.camera_manager import CameraWorker

        self.args = args
        self.capture = cv2.VideoCapture(args.camera, CameraWorker.capture_backend())
        if not self.capture.isOpened():
            raise SystemExit(
                f"Could not open camera {args.camera}. Switch off recognition in HandWave "
                "(or close it) and any other app using the camera, then try again."
            )
        self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.engine = GestureEngine(overlay_enabled=True, two_hand_probe=False,
                                    model_complexity=0 if args.fast_model else 1)
        self.tracker = PracticeTracker()
        self.brightness: list[float] = []

    def close(self) -> None:
        self.engine.close()
        self.capture.release()
        cv2.destroyAllWindows()

    def frame(self):
        ok, frame = self.capture.read()
        if not ok or frame is None:
            raise RuntimeError("The camera stopped returning frames.")
        frame = mirror(frame)  # same user-view orientation as the app
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        self.brightness.append(float(gray.mean()))
        annotated, result = self.engine.process(frame)
        return annotated, result

    @staticmethod
    def key() -> str:
        code = cv2.waitKey(1) & 0xFF
        if code in (ord("q"), ord("Q"), 27):
            raise Quit
        return {ord(" "): "space", ord("s"): "skip", ord("S"): "skip", ord("r"): "retry", ord("R"): "retry"}.get(code, "")

    def wait_for(self, lines: list[str], banner: str) -> str:
        """Show live video with instructions until SPACE or S."""
        while True:
            annotated, result = self.frame()
            self.tracker.update(result)
            cv2.imshow(WINDOW, compose(annotated, lines, banner))
            key = self.key()
            if key in ("space", "skip"):
                return key

    def attempt(self, step: PracticeStep) -> str:
        """Run one timed attempt; returns the CSV cell value."""
        self.tracker.reset()
        seen: Counter[str] = Counter()
        hand_frames = 0
        started = time.monotonic()
        while True:
            elapsed = time.monotonic() - started
            remaining = self.args.timeout - elapsed
            if remaining <= 0:
                if not hand_frames:
                    return "FAIL (no hand)"
                common = [name for name, _ in seen.most_common() if name != step.gesture]
                return f"FAIL (saw {common[0]})" if common else "FAIL (saw no gesture)"
            annotated, result = self.frame()
            observed = self.tracker.update(result)
            hand_frames += observed.hands > 0
            if observed.seen != "Unknown":
                seen[observed.seen] += 1
            if observed.matches(step):
                return f"PASS {elapsed:.2f}s"
            lines = [f"Do it now: {step.gesture}   ({remaining:4.1f}s left)", f"Seeing: {observed.seen}",
                     "S skip   R restart attempt   Q quit"]
            cv2.imshow(WINDOW, compose(annotated, lines, step.gesture))
            key = self.key()
            if key == "skip":
                return "SKIP"
            if key == "retry":
                return self.attempt(step)

    def show_result(self, step: PracticeStep, value: str) -> None:
        passed = value.startswith("PASS")
        color = (128, 222, 74) if passed else (90, 90, 230) if value.startswith("FAIL") else (160, 160, 160)
        until = time.monotonic() + 1.2
        while time.monotonic() < until:
            annotated, _ = self.frame()
            cv2.imshow(WINDOW, compose(annotated, [f"{step.gesture}: {value}"], value.split(" ")[0], color))
            self.key()

    def run_condition(self, condition: str, steps: list[PracticeStep], results: dict[tuple[str, str], str]) -> None:
        intro = [*wrap(CONDITIONS[condition]), "Press SPACE when the lighting is ready, S to skip this condition."]
        if self.wait_for(intro, f"Lighting: {condition.upper()}") == "skip":
            for step in steps:
                results[(condition, step.gesture)] = "SKIP"
            return
        self.brightness.clear()
        for number, step in enumerate(steps, start=1):
            lines = [f"{number}/{len(steps)}  {condition} lighting  ({'hold' if step.kind == 'pose' else 'movement'})",
                     *wrap(step.how), "SPACE to start the attempt, S to skip"]
            if self.wait_for(lines, step.gesture) == "skip":
                value = "SKIP"
            else:
                value = self.attempt(step)
            results[(condition, step.gesture)] = value
            print(f"  {condition:6s}  {step.gesture:18s}  {value}")
            self.show_result(step, value)
        passed = sum(results[(condition, step.gesture)].startswith("PASS") for step in steps)
        attempted = sum(not results[(condition, step.gesture)].startswith("SKIP") for step in steps)
        results[(condition, "_score")] = f"{passed}/{attempted}"
        if self.brightness:
            results[(condition, "_brightness")] = f"{sum(self.brightness) / len(self.brightness):.0f}"


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    steps = practice_steps(args.gestures)
    if args.gestures:
        unknown = sorted(set(args.gestures) - {step.gesture for step in steps})
        if unknown:
            print(f"Unknown gesture(s): {', '.join(unknown)}")
            print("Choose from: " + ", ".join(step.gesture for step in practice_steps()))
            return 2
    results: dict[tuple[str, str], str] = {("_run", "started"): datetime.now().strftime("%Y-%m-%d %H:%M")}
    print(f"Testing {len(steps)} gestures under: {', '.join(args.conditions)}. Starting the camera...")
    test = FieldTest(args)
    quit_early = False
    try:
        for condition in args.conditions:
            test.run_condition(condition, steps, results)
    except Quit:
        quit_early = True
        print("Stopped early; saving the results recorded so far.")
    finally:
        test.close()
    if quit_early:
        results[("_run", "note")] = "stopped early"
    if len(results) <= 2:
        print("No gesture results recorded; nothing written.")
        return 1
    column = record_test_column(args.csv, results)
    print(f"Saved as column {column} in {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
