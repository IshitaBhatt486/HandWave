"""Guided gesture practice: what each default gesture looks like, and whether
the recognizer saw it.

Shared by the onboarding tutorial and ``scripts/gesture_field_test.py`` so
both judge a gesture exactly the way the live pipeline does: static poses go
through the same ``GestureFilter`` (a pose counts once it is *stable*), and
swipes through the same ``SwipeRecognizer``. Nothing here dispatches actions.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from handwave.gestures.gesture_filter import GestureFilter
from handwave.gestures.swipe_recognizer import SwipeRecognizer

if TYPE_CHECKING:
    from handwave.gestures.gesture_engine import GestureResult

UNKNOWN = "Unknown"


@dataclass(frozen=True)
class PracticeStep:
    """One gesture to demonstrate. ``kind`` is ``"pose"`` (hold) or ``"swipe"``."""

    gesture: str
    kind: str
    how: str
    glyph: str = ""


# Directions are from the user's side. The camera preview is mirrored, so
# "your left" is also the left of the preview.
PRACTICE_STEPS: tuple[PracticeStep, ...] = (
    PracticeStep("Open Palm", "pose",
                 "Raise one hand with all five fingers spread and your palm facing the camera. Hold it still.", "✋"),
    PracticeStep("Thumbs Up", "pose",
                 "Make a fist with your thumb pointing straight up. Keep the other four fingers curled tight.", "👍"),
    PracticeStep("Thumbs Down", "pose",
                 "Make a fist with your thumb pointing straight down.", "👎"),
    PracticeStep("Peace Sign", "pose",
                 "Hold up your index and middle fingers in a clear V, with the other fingers folded.", "✌"),
    PracticeStep("Pointing Up", "pose",
                 "Point your index finger straight up. Fold the other fingers and tuck your thumb in.", "☝"),
    PracticeStep("Pointing Down", "pose",
                 "Point your index finger straight down.", "👇"),
    PracticeStep("Pointing Left", "pose",
                 "Point your index finger sideways, to your left.", "👈"),
    PracticeStep("Pointing Right", "pose",
                 "Point your index finger sideways, to your right.", "👉"),
    PracticeStep("Swipe Left", "swipe",
                 "Open your palm, then move your whole hand quickly across to your left.", "⇠"),
    PracticeStep("Swipe Right", "swipe",
                 "Open your palm, then move your whole hand quickly across to your right.", "⇢"),
    PracticeStep("Finger Swipe Up", "swipe",
                 "Point with only your index finger, then flick your hand upward in one quick, straight stroke.", "⇡"),
    PracticeStep("Hand Swipe Up", "swipe",
                 "Open your palm, then move your whole hand upward in one quick, straight stroke.", "⇡"),
    PracticeStep("Finger Swipe Down", "swipe",
                 "Point with only your index finger, then move your hand downward in one quick stroke.", "⇣"),
    PracticeStep("Hand Swipe Down", "swipe",
                 "Open your palm, then move your whole hand downward in one quick stroke.", "⇣"),
)


def practice_steps(gestures: Iterable[str] | None = None) -> list[PracticeStep]:
    """The practice steps for ``gestures`` (all defaults when ``None``), in teaching order."""
    if gestures is None:
        return list(PRACTICE_STEPS)
    wanted = set(gestures)
    return [step for step in PRACTICE_STEPS if step.gesture in wanted]


@dataclass(frozen=True)
class PracticeFrame:
    """What the recognizer made of one frame."""

    raw: str = UNKNOWN
    stable: str = UNKNOWN
    swipe: str = UNKNOWN
    hands: int = 0

    @property
    def seen(self) -> str:
        """The most meaningful name to show the user for this frame."""
        if self.swipe != UNKNOWN:
            return self.swipe
        if self.stable != UNKNOWN:
            return self.stable
        return self.raw

    def matches(self, step: PracticeStep) -> bool:
        if step.kind == "swipe":
            return self.swipe == step.gesture
        return self.stable == step.gesture


class PracticeTracker:
    """Run the live pipeline's filter and swipe recognizer, without actions."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self.reset()

    def reset(self) -> None:
        self._filter = GestureFilter(clock=self._clock)
        self._swipe = SwipeRecognizer(clock=self._clock)

    def update(self, result: "GestureResult") -> PracticeFrame:
        filtered = self._filter.update(result.name)
        swipe = self._swipe.update(result.landmarks)
        return PracticeFrame(
            raw=filtered.raw_gesture,
            stable=filtered.stable_gesture,
            swipe=swipe.name,
            hands=result.hands_detected,
        )
