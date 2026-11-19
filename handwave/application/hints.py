"""One plain sentence that says why a gesture did or did not do something."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from handwave.gestures.gesture_filter import GestureFilter

if TYPE_CHECKING:
    from handwave.actions.action_mapper import ActionOutcome
    from handwave.application.recognition_runtime import RecognitionDispatch
    from handwave.gestures.gesture_engine import GestureResult
    from handwave.gestures.hand_landmark_data import HandLandmarkData

BLOCKED = {
    "gesture disabled": "This gesture is turned off in Configure Gestures.",
    "no action bound": "No action is set for this gesture.",
    "gesture not re-armed": "Done. Change your hand before you do it again.",
    "hold duration not met": "Keep holding.",
    "cooldown active": "One moment, the last action just ran.",
}


def explain(result: "GestureResult", dispatch: "RecognitionDispatch", outcome: "ActionOutcome | None") -> str:
    """Say what happened in this frame, or what is missing."""
    if not result.hands_detected:
        return "Hold a hand up to the camera."
    if dispatch.executed and outcome is not None:
        return f"Did it: {outcome.action_description}."
    if dispatch.action != "Unknown" and outcome is not None:
        reason = outcome.blocked_reason or ""
        return BLOCKED.get(reason, "That action did not work. The log says why.")
    if dispatch.pinch.detected:
        return "Pinch: move your hand up or down for the volume."
    if dispatch.swipe.moving:
        return "Your hand is moving. Finish the swipe, or hold still."
    raw = result.name or "Unknown"
    if raw == "Unknown":
        return near_miss(result.landmarks)
    if raw != dispatch.filtered.stable_gesture:
        return "Hold it a little longer."
    return BLOCKED["gesture not re-armed"]  # the pose that is left over after a swipe


def near_miss(landmarks: "HandLandmarkData | None") -> str:
    """The hand is visible but is no known gesture: name the closest one that needs a small change."""
    other = "I see a hand, but not a gesture that I know."
    if landmarks is None:
        return other
    up = [finger for finger, state in landmarks.true_shape().get_finger_states().items() if state == "extended"]
    if up == ["thumb"]:
        return "Point your thumb straight up or straight down."
    if up == ["index", "middle"]:
        return "Spread the two fingers further apart."
    if up in (["index", "middle", "ring"], ["thumb", "index", "middle", "ring"], ["thumb", "index", "middle"]):
        return "Open the whole hand, or fold more fingers."
    return other


class SteadyHint:
    """Show a hint when it fills most of the last moments, as gestures are filtered, so it does not flicker."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._filter = GestureFilter(clock=clock)
        self._shown = ""

    def update(self, hint: str) -> str | None:
        """Return the hint to show now, or None when the text on screen stays."""
        steady = self._filter.update(hint).stable_gesture
        if hint.startswith("Did it"):  # lasts one frame, and matters most
            steady = hint
        if steady in ("Unknown", self._shown):
            return None
        self._shown = steady
        return steady
