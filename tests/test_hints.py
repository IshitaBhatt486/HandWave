"""The sentence under the live gesture."""

from types import SimpleNamespace as NS

import pytest

from handwave.actions.action_mapper import ActionOutcome
from handwave.application.hints import BLOCKED, SteadyHint, explain, near_miss
from handwave.application.recognition_runtime import RecognitionActionRuntime
from handwave.config.settings_manager import AppSettings


def hand(*extended):
    states = {f: "extended" if f in extended else "folded" for f in ("thumb", "index", "middle", "ring", "pinky")}
    shape = NS(get_finger_states=lambda: states)
    return NS(true_shape=lambda: shape)


def frame(name=None, hands=1, landmarks=None):
    return NS(name=name, hands_detected=hands, landmarks=landmarks, two_hand=NS(name="Unknown"))


def dispatch(action="Unknown", executed=False, stable="Unknown", pinch=False, moving=False):
    return NS(action=action, executed=executed, filtered=NS(stable_gesture=stable), pinch=NS(detected=pinch), swipe=NS(moving=moving))


@pytest.mark.parametrize("result, sent, expected", [
    (frame(hands=0), dispatch(), "Hold a hand up"),
    (frame("Fist"), dispatch(), "a little longer"),
    (frame("Fist"), dispatch(moving=True), "is moving"),
    (frame("Fist"), dispatch(pinch=True), "volume"),
    (frame(landmarks=hand("thumb")), dispatch(), "straight up"),
    (frame(landmarks=hand("index", "middle")), dispatch(), "further apart"),
    (frame(landmarks=hand("pinky")), dispatch(), "not a gesture that I know"),
])
def test_it_says_what_is_missing(result, sent, expected):
    assert expected in explain(result, sent, None)


def test_every_reason_of_the_action_mapper_has_a_sentence():
    import inspect
    import re

    from handwave.actions.action_mapper import ActionMapper
    reasons = re.findall(r'blocked\("([^"]+)"\)', inspect.getsource(ActionMapper.execute))
    assert set(reasons) == set(BLOCKED)


def test_it_follows_a_real_gesture_from_start_to_finish():
    now = [0.0]
    runtime = RecognitionActionRuntime(AppSettings(), dispatcher=lambda name, fn: None)
    runtime.gesture_filter._clock = lambda: now[0]
    seen = []
    for _ in range(20):
        result = frame("Open Palm")
        hint = explain(result, runtime.evaluate(result), runtime.action_mapper.last_outcome)
        if not seen or seen[-1] != hint:
            seen.append(hint)
        now[0] += 0.033
    assert seen == ["Hold it a little longer.", "Did it: Play / Pause.", BLOCKED["gesture not re-armed"]]


def test_failed_action():
    outcome = ActionOutcome("Fist", False, "x", "action failed: boom")
    assert "did not work" in explain(frame("Fist"), dispatch("Fist", stable="Fist"), outcome)


def test_hints_do_not_flicker():
    now = [0.0]
    steady = SteadyHint(clock=lambda: now[0])
    shown = []
    for i in range(40):  # one bad frame in every five
        now[0] += 0.033
        text = steady.update("Keep holding." if i % 5 == 4 else "No action is set for this gesture.")
        if text:
            shown.append(text)
    assert shown == ["No action is set for this gesture."]
    assert steady.update("Did it: Play / Pause.") == "Did it: Play / Pause."


def test_near_miss_without_a_hand():
    assert near_miss(None)
