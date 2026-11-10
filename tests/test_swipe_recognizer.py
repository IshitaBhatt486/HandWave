from types import SimpleNamespace
from unittest.mock import MagicMock

from handwave.actions.action_mapper import ActionMapper
from handwave.gestures.swipe_recognizer import SwipeRecognizer


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class MotionHand:
    """Deterministic landmark protocol fixture with a selected motion source."""

    def __init__(self, x, y, source):
        self.x, self.y, self.source = x, y, source

    def get_finger_states(self):
        if self.source == "finger":
            return {"thumb": "folded", "index": "extended", "middle": "folded", "ring": "folded", "pinky": "folded"}
        if self.source == "hand":
            return {finger: "extended" for finger in ("thumb", "index", "middle", "ring", "pinky")}
        return {finger: "folded" for finger in ("thumb", "index", "middle", "ring", "pinky")}

    def get_landmarks(self):
        points = [SimpleNamespace(x=self.x, y=self.y, z=0.0) for _ in range(21)]
        points[8] = SimpleNamespace(x=self.x, y=self.y, z=0.0)
        return points

    def get_centroid(self):
        return self.x, self.y


def _recognize(source, positions, clock=None):
    clock = clock or Clock()
    recognizer = SwipeRecognizer(clock=clock)
    results = []
    for index, (x, y) in enumerate(positions):
        clock.now = index * 0.1
        results.append(recognizer.update(MotionHand(x, y, source)))
    return results, recognizer, clock


def _detected(results):
    return next(result for result in results if result.name != "Unknown")


def test_upward_finger_swipe_tracks_index_tip_and_is_explicitly_classified():
    results, _, _ = _recognize("finger", [(0.5, 0.78), (0.5, 0.62), (0.5, 0.45), (0.5, 0.28)])
    detected = _detected(results)
    assert (detected.name, detected.source, detected.axis) == ("Finger Swipe Up", "finger", "vertical")
    assert "index-tip" in detected.diagnostic


def test_upward_hand_swipe_tracks_open_palm_centroid():
    results, _, _ = _recognize("hand", [(0.5, 0.78), (0.5, 0.62), (0.5, 0.45), (0.5, 0.28)])
    detected = _detected(results)
    assert (detected.name, detected.source, detected.axis) == ("Hand Swipe Up", "hand", "vertical")
    assert "centroid" in detected.diagnostic


def test_downward_finger_and_hand_swipes_are_distinct():
    positions = [(0.5, 0.20), (0.5, 0.36), (0.5, 0.54), (0.5, 0.72)]
    finger, _, _ = _recognize("finger", positions)
    hand, _, _ = _recognize("hand", positions)
    assert _detected(finger).name == "Finger Swipe Down"
    assert _detected(hand).name == "Hand Swipe Down"


def test_open_hand_horizontal_swipes_recognize_virtual_desktop_directions():
    left, _, _ = _recognize("hand", [(0.80, 0.5), (0.65, 0.5), (0.47, 0.5), (0.28, 0.5)])
    right, _, _ = _recognize("hand", [(0.20, 0.5), (0.36, 0.5), (0.55, 0.5), (0.74, 0.5)])
    assert _detected(left).name == "Swipe Left"
    assert _detected(right).name == "Swipe Right"
    assert _detected(left).source == _detected(right).source == "hand"


def test_horizontal_pointing_swipes_work_and_diagonal_motion_is_rejected():
    finger_horizontal, _, _ = _recognize("finger", [(0.2, 0.5), (0.36, 0.5), (0.55, 0.5), (0.74, 0.5)])
    diagonal, _, _ = _recognize("hand", [(0.2, 0.2), (0.36, 0.36), (0.55, 0.55), (0.74, 0.74)])
    closed_hand, _, _ = _recognize("other", [(0.5, 0.8), (0.5, 0.6), (0.5, 0.4), (0.5, 0.2)])
    assert _detected(finger_horizontal).name == "Swipe Right"
    assert all(result.name == "Unknown" for result in diagonal + closed_hand)


def test_slow_motion_is_rejected():
    clock = Clock()
    recognizer = SwipeRecognizer(clock=clock)
    results = []
    for index, y in enumerate((0.80, 0.74, 0.68, 0.62, 0.56)):
        clock.now = index * 0.2
        results.append(recognizer.update(MotionHand(0.5, y, "hand")).name)
    assert set(results) == {"Unknown"}


def test_recognizer_cooldown_and_action_mapper_rearm_are_enforced():
    clock = Clock()
    recognizer = SwipeRecognizer(clock=clock)
    first = []
    for index, y in enumerate((0.80, 0.62, 0.44, 0.26)):
        clock.now = index * 0.1
        first.append(recognizer.update(MotionHand(0.5, y, "hand")).name)
    assert "Hand Swipe Up" in first

    # A second swipe that completes inside the 0.35 s cooldown is ignored.
    for index, y in enumerate((0.80, 0.62, 0.44, 0.26)):
        clock.now = 0.25 + index * 0.05
        assert recognizer.update(MotionHand(0.5, y, "hand")).name == "Unknown"

    gui = MagicMock()
    mapper = ActionMapper(clock=clock, pyautogui_module=gui)
    clock.now = 2.0
    assert mapper.execute("Hand Swipe Up") is True
    assert mapper.execute("Hand Swipe Up") is False
    assert mapper.last_outcome.blocked_reason == "gesture not re-armed"
    mapper.execute(None)
    clock.now = 3.1
    assert mapper.execute("Hand Swipe Up") is True
    assert gui.hotkey.call_count == 2


def test_default_navigation_bindings_and_existing_media_gesture_use_action_abstraction():
    clock = Clock()
    gui = MagicMock()
    mapper = ActionMapper(clock=clock, pyautogui_module=gui)
    clock.now = 2.0
    assert mapper.execute("Swipe Left") is True
    gui.hotkey.assert_called_once_with("win", "ctrl", "left")

    mapper.execute(None)  # re-arm before using another configured gesture.
    clock.now = 3.1
    assert mapper.execute("Open Palm") is True
    gui.press.assert_called_once_with("playpause")


def test_swipe_up_after_a_small_downward_wind_up_is_recognized():
    # People dip the hand before flicking it up; the swipe is measured from
    # the lowest point, so the dip no longer cancels it out.
    positions = [(0.5, 0.55), (0.5, 0.60), (0.5, 0.64), (0.5, 0.52), (0.5, 0.40), (0.5, 0.30)]
    results, _, _ = _recognize("finger", positions)
    assert _detected(results).name == "Finger Swipe Up"


def test_swipe_up_survives_a_misread_pose_frame():
    clock = Clock()
    recognizer = SwipeRecognizer(clock=clock)
    frames = [(0.78, "finger"), (0.66, "finger"), (0.58, "other"), (0.46, "finger"), (0.34, "finger")]
    names = []
    for index, (y, source) in enumerate(frames):
        clock.now = index * 0.05
        names.append(recognizer.update(MotionHand(0.5, y, source)).name)
    assert "Finger Swipe Up" in names


def test_lost_hand_for_longer_than_the_grace_period_resets_the_swipe():
    clock = Clock()
    recognizer = SwipeRecognizer(clock=clock)
    clock.now = 0.0
    recognizer.update(MotionHand(0.5, 0.8, "hand"))
    clock.now = 0.05
    recognizer.update(MotionHand(0.5, 0.7, "hand"))
    clock.now = 0.5
    assert recognizer.update(None).name == "Unknown"
    clock.now = 0.55
    assert recognizer.update(MotionHand(0.5, 0.3, "hand")).name == "Unknown"


def test_slightly_arced_upward_swipe_is_accepted_but_horizontal_stays_strict():
    up, _, _ = _recognize("hand", [(0.40, 0.80), (0.46, 0.64), (0.52, 0.48), (0.58, 0.32)])
    assert _detected(up).name == "Hand Swipe Up"
    sideways, _, _ = _recognize("hand", [(0.20, 0.40), (0.36, 0.50), (0.52, 0.60), (0.68, 0.70)])
    assert all(result.name == "Unknown" for result in sideways)


def test_return_stroke_after_a_swipe_does_not_fire_the_opposite_swipe():
    clock = Clock()
    recognizer = SwipeRecognizer(clock=clock)
    names = []
    for index, y in enumerate((0.80, 0.62, 0.44, 0.26, 0.26, 0.40, 0.58, 0.76)):
        clock.now = index * 0.08
        names.append(recognizer.update(MotionHand(0.5, y, "hand")).name)
    assert names.count("Hand Swipe Up") == 1
    assert "Hand Swipe Down" not in names


def test_moving_flag_marks_fast_motion_only():
    clock = Clock()
    recognizer = SwipeRecognizer(clock=clock)
    still = []
    for index in range(6):
        clock.now = index * 0.03
        still.append(recognizer.update(MotionHand(0.5, 0.5 + (index % 2) * 0.002, "finger")).moving)
    assert not any(still)
    clock.now = 0.21
    assert recognizer.update(MotionHand(0.5, 0.42, "finger")).moving


def test_swipe_fires_even_right_after_its_starting_pose_fired():
    # Pointing Up (volume up) fires, then the finger swipes up 0.3 s later:
    # the swipe must not be swallowed by the pose's 1 s cooldown.
    clock = Clock()
    gui = MagicMock()
    mapper = ActionMapper(clock=clock, pyautogui_module=gui)
    clock.now = 2.0
    assert mapper.execute("Pointing Up") is True
    clock.now = 2.3
    assert mapper.execute("Finger Swipe Up") is True
    mapper.execute(None)
    clock.now = 2.5
    assert mapper.execute("Finger Swipe Up") is False
    assert mapper.last_outcome.blocked_reason == "cooldown active"
    clock.now = 2.6
    assert mapper.execute("Pointing Down") is False  # poses still wait after a swipe
