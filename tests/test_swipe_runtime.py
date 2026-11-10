"""Swipes through the full action runtime, and the tray icon that shows the logo."""

from types import SimpleNamespace

from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import QApplication

from handwave.application.recognition_runtime import RecognitionActionRuntime
from handwave.config.settings_manager import AppSettings
from handwave.gestures.swipe_recognizer import SwipeResult
from handwave.ui.main_window import MainWindow


class ScriptedSwipes:
    """Stand-in swipe recognizer that replays prepared results."""

    def __init__(self, results):
        self.results = list(results)

    def update(self, landmarks):
        return self.results.pop(0)


def _result(name):
    return SimpleNamespace(name=name, landmarks=None, two_hand=SimpleNamespace(name="Unknown"))


def test_pose_a_swipe_was_made_with_does_not_fire_after_the_swipe():
    dispatched = []
    runtime = RecognitionActionRuntime(AppSettings(gesture_cooldown=0.0), dispatcher=lambda name, fn: dispatched.append(name))
    runtime.gesture_filter.update = lambda name: SimpleNamespace(raw_gesture=name, stable_gesture=name)
    still, swipe = SwipeResult(source="hand"), SwipeResult(name="Hand Swipe Up", source="hand", moving=True)
    runtime.swipe_recognizer = ScriptedSwipes([swipe, still, still, still, still])

    actions = [runtime.evaluate(_result(name)).action for name in ("Open Palm", "Open Palm", "Open Palm", "Fist", "Open Palm")]
    assert actions == ["Hand Swipe Up", "Unknown", "Unknown", "Fist", "Open Palm"]
    assert dispatched == ["win+tab", "Play / Pause"]  # Fist has no default action


def test_static_pose_is_held_back_while_moving():
    runtime = RecognitionActionRuntime(AppSettings())
    runtime.gesture_filter.update = lambda name: SimpleNamespace(raw_gesture=name, stable_gesture=name)
    runtime.swipe_recognizer = ScriptedSwipes([SwipeResult(source="finger", moving=True)])
    assert runtime.evaluate(_result("Pointing Up")).action == "Unknown"


def test_tray_icon_uses_the_application_logo(qapp):
    previous = QApplication.windowIcon()
    logo = QPixmap(64, 64)
    logo.fill(QColor("#2255ff"))
    QApplication.setWindowIcon(QIcon(logo))
    try:
        active = MainWindow._make_status_icon(True).pixmap(32, 32).toImage()
        paused = MainWindow._make_status_icon(False).pixmap(32, 32).toImage()
    finally:
        QApplication.setWindowIcon(previous)
    assert active.pixelColor(4, 4).blue() > 200  # the logo, not a drawn ring
    assert paused.pixelColor(4, 4).alpha() < active.pixelColor(4, 4).alpha()  # faded when paused
    assert active.pixelColor(28, 28) != paused.pixelColor(28, 28)  # live dot in the corner
