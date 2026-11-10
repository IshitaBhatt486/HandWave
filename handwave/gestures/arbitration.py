"""Resolve competing gesture recognizers into one action candidate."""

from __future__ import annotations


UNKNOWN_GESTURE = "Unknown"


def select_action_candidate(
    *,
    two_hand_gesture: str = UNKNOWN_GESTURE,
    pinch_detected: bool = False,
    swipe_gesture: str = UNKNOWN_GESTURE,
    stable_gesture: str = UNKNOWN_GESTURE,
    motion_active: bool = False,
) -> str:
    """Return the one gesture eligible for action dispatch in this frame.

    Recognition layers deliberately remain independent. This small, pure policy
    is their single arbitration point: two-hand motions take precedence over a
    pinch, then swipe, then a filtered static pose. A held pinch consumes the
    frame because pinch control dispatches its own volume request.

    While a hand is visibly moving (``motion_active``) a static pose is held
    back: the pointing or open-palm pose a swipe starts from must not fire its
    own action halfway through the swipe.
    """
    if two_hand_gesture != UNKNOWN_GESTURE:
        return two_hand_gesture
    if pinch_detected:
        return UNKNOWN_GESTURE
    if swipe_gesture != UNKNOWN_GESTURE:
        return swipe_gesture
    if motion_active:
        return UNKNOWN_GESTURE
    return stable_gesture
