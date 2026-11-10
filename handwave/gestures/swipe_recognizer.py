"""Classify deliberate finger and open-hand directional swipes."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from handwave.gestures.hand_landmark_data import HandLandmarkData

_OPPOSITE = {"Left": "Right", "Right": "Left", "Up": "Down", "Down": "Up"}


@dataclass(frozen=True)
class SwipeResult:
    """A motion classification with its physical source, not just a name.

    A ``finger`` swipe is the index-fingertip trajectory while index is the
    only extended finger. A ``hand`` swipe is the centroid trajectory while
    all five fingers are extended. These definitions are intentionally part of
    the result so diagnostics and arbitration do not infer meaning from a
    display name.

    ``moving`` is true while the tracked point is travelling fast enough to be
    the start of a swipe. Arbitration uses it to hold back static poses (the
    pointing or open-palm pose a swipe starts from) while the hand is moving.
    """

    name: str = "Unknown"
    velocity: float = 0.0
    source: str = "none"
    axis: str = "none"
    moving: bool = False

    @property
    def diagnostic(self) -> str:
        return {
            "finger": "Finger: index-tip trajectory, pointing pose",
            "hand": "Hand: centroid trajectory, open-palm pose",
            "none": "None",
        }[self.source]


class SwipeRecognizer:
    """Recognize directional motion with pose-qualified finger/hand sources.

    Robustness notes (these are what made upward swipes unreliable before):

    * A swipe is measured from the *turning point* of the trajectory, not from
      the oldest sample. People usually dip the hand slightly before flicking
      it up; measuring from the oldest sample cancelled that swipe out.
    * One or two frames with a misread pose (motion blur makes a raised finger
      look bent) or a missing hand no longer throw the trajectory away. The
      trajectory is kept for ``pose_grace`` seconds.
    * Vertical swipes accept a little more sideways drift, because raising or
      lowering the forearm pivots at the elbow and draws an arc, and need a
      little less travel, because the top of the camera frame is close.
    * The return stroke after a swipe (lowering the hand after a swipe up) is
      ignored for ``reverse_cooldown`` seconds instead of firing the opposite
      swipe.
    """

    def __init__(
        self,
        min_displacement: float = 0.12,
        min_velocity: float = 0.4,
        min_duration: float = 0.08,
        max_duration: float = 0.9,
        direction_ratio: float = 0.65,
        cooldown: float = 0.35,
        clock: Callable[[], float] = time.monotonic,
        *,
        min_vertical_displacement: float = 0.10,
        horizontal_axis_ratio: float = 2.0,
        vertical_axis_ratio: float = 1.5,
        pose_grace: float = 0.2,
        reverse_cooldown: float = 0.7,
        motion_speed: float = 0.35,
        motion_window: float = 0.15,
    ) -> None:
        self.min_displacement = min_displacement
        self.min_vertical_displacement = min_vertical_displacement
        self.min_velocity = min_velocity
        self.min_duration = min_duration
        self.max_duration = max_duration
        self.direction_ratio = direction_ratio
        self.cooldown = cooldown
        self.horizontal_axis_ratio = horizontal_axis_ratio
        self.vertical_axis_ratio = vertical_axis_ratio
        self.pose_grace = pose_grace
        self.reverse_cooldown = reverse_cooldown
        self.motion_speed = motion_speed
        self.motion_window = motion_window
        self._clock = clock
        self._history: deque[tuple[float, float, float]] = deque(maxlen=45)
        self._last_swipe_time = float("-inf")
        self._last_direction: str | None = None
        self._source = "none"

    def update(self, landmarks: HandLandmarkData | None) -> SwipeResult:
        now = self._clock()
        source, point = self._motion_point(landmarks)
        if point is None or (self._source != "none" and source != self._source):
            # A dropped frame or a briefly misread pose: keep the trajectory
            # for a moment instead of losing a swipe that is under way.
            if self._history and now - self._history[-1][0] <= self.pose_grace:
                return SwipeResult(source=self._source, moving=self._is_moving(now))
            self.reset()
            if point is None:
                return SwipeResult()
        if source != self._source:
            self._history.clear()
            self._source = source
        x, y = point
        self._history.append((now, x, y))
        while self._history and now - self._history[0][0] > self.max_duration:
            self._history.popleft()
        moving = self._is_moving(now)
        if len(self._history) < 3 or now - self._last_swipe_time < self.cooldown:
            return SwipeResult(source=source, moving=moving)

        candidate = self._best_candidate(now)
        if candidate is None:
            return SwipeResult(source=source, axis=self._axis_hint(), moving=moving)
        axis, direction, velocity = candidate
        if (
            self._last_direction is not None
            and direction == _OPPOSITE[self._last_direction]
            and now - self._last_swipe_time < self.reverse_cooldown
        ):
            return SwipeResult(source=source, axis=axis, moving=moving)

        prefix = "Finger Swipe" if source == "finger" else "Hand Swipe"
        name = f"{prefix} {direction}" if axis == "vertical" else f"Swipe {direction}"
        self._last_swipe_time = now
        self._last_direction = direction
        self._history.clear()
        return SwipeResult(name=name, velocity=velocity, source=source, axis=axis, moving=moving)

    @staticmethod
    def _motion_point(landmarks: HandLandmarkData | None) -> tuple[str, tuple[float, float] | None]:
        if landmarks is None:
            return "none", None
        states = landmarks.get_finger_states()
        if states["index"] == "extended" and all(states[finger] == "folded" for finger in ("middle", "ring", "pinky")):
            tip = landmarks.get_landmarks()[8]
            return "finger", (tip.x, tip.y)
        if all(states[finger] == "extended" for finger in ("index", "middle", "ring", "pinky")):
            return "hand", landmarks.get_centroid()
        return "none", None

    def _best_candidate(self, now: float) -> tuple[str, str, float] | None:
        """Return ``(axis, direction, velocity)`` of the strongest valid swipe.

        For each of the four directions the swipe starts at the trajectory's
        most extreme point *against* that direction (the lowest point for a
        swipe up), so a wind-up in the opposite direction does not cancel it.
        """
        points = list(self._history)
        _, x, y = points[-1]
        best: tuple[float, tuple[str, str, float]] | None = None
        for axis, coordinate in (("horizontal", 1), ("vertical", 2)):
            minimum = self.min_displacement if axis == "horizontal" else self.min_vertical_displacement
            ratio = self.horizontal_axis_ratio if axis == "horizontal" else self.vertical_axis_ratio
            for sign in (1, -1):
                start_index = 0
                for index, sample in enumerate(points):
                    if sign * sample[coordinate] <= sign * points[start_index][coordinate]:
                        start_index = index
                segment = points[start_index:]
                if len(segment) < 3:
                    continue
                start_time, start_x, start_y = segment[0]
                duration = now - start_time
                if duration < self.min_duration:
                    continue
                along, across = (x - start_x, y - start_y) if axis == "horizontal" else (y - start_y, x - start_x)
                if along * sign <= 0 or abs(along) < minimum or abs(along) < ratio * abs(across):
                    continue
                velocity = abs(along) / duration
                if velocity < self.min_velocity or not self._is_consistent(segment, coordinate, sign):
                    continue
                strength = abs(along) / minimum
                if best is None or strength > best[0]:
                    best = (strength, (axis, self._direction(axis, along), velocity))
        return None if best is None else best[1]

    def _axis_hint(self) -> str:
        """Dominant axis of the whole window, for diagnostics only."""
        _, start_x, start_y = self._history[0]
        _, x, y = self._history[-1]
        dx, dy = x - start_x, y - start_y
        if abs(dx) >= self.horizontal_axis_ratio * abs(dy):
            return "horizontal"
        if abs(dy) >= self.vertical_axis_ratio * abs(dx):
            return "vertical"
        return "diagonal"

    def _is_consistent(self, segment: list[tuple[float, float, float]], coordinate: int, direction: int) -> bool:
        deltas = [
            second[coordinate] - first[coordinate]
            for first, second in zip(segment, segment[1:])
            if abs(second[coordinate] - first[coordinate]) >= 0.005
        ]
        return bool(deltas) and sum(delta * direction > 0 for delta in deltas) / len(deltas) >= self.direction_ratio

    def _is_moving(self, now: float) -> bool:
        """True while the tracked point moves faster than ``motion_speed``."""
        if len(self._history) < 2:
            return False
        newest = self._history[-1]
        oldest = next((sample for sample in self._history if newest[0] - sample[0] <= self.motion_window), newest)
        elapsed = newest[0] - oldest[0]
        if elapsed <= 0:
            return False
        distance = ((newest[1] - oldest[1]) ** 2 + (newest[2] - oldest[2]) ** 2) ** 0.5
        return distance / elapsed >= self.motion_speed

    @staticmethod
    def _direction(axis: str, displacement: float) -> str:
        if axis == "horizontal":
            return "Right" if displacement > 0 else "Left"
        return "Down" if displacement > 0 else "Up"

    def reset(self) -> None:
        self._history.clear()
        self._source = "none"
