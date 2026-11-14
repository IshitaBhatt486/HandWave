"""Gesture tutorial: practice judging, the tutorial dialog and its onboarding step."""

from types import SimpleNamespace

import numpy as np
from PyQt6.QtCore import QObject, pyqtSignal

from handwave.config.settings_manager import AppSettings
from handwave.gestures.practice import PRACTICE_STEPS, PracticeFrame, PracticeTracker, practice_steps
from handwave.ui.gesture_tutorial import GestureTutorialDialog
from handwave.ui.onboarding import OnboardingDialog


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class FakeSession(QObject):
    started = pyqtSignal()
    frame_ready = pyqtSignal(object)
    observed = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.is_running = False
        self.start_calls = self.stop_calls = 0

    def start(self):
        self.is_running = True
        self.start_calls += 1
        self.started.emit()

    def stop(self):
        self.is_running = False
        self.stop_calls += 1


def test_every_default_gesture_with_an_action_has_a_practice_step():
    defaults = AppSettings().enabled_gestures
    practised = {step.gesture for step in PRACTICE_STEPS}
    # Plain "Pointing" is never emitted by the engine (it always adds a direction).
    assert {gesture for gesture, on in defaults.items() if on and gesture != "Pointing"} <= practised
    assert all(step.kind in {"pose", "swipe"} and step.how for step in PRACTICE_STEPS)


def test_practice_steps_keep_teaching_order_and_filter():
    assert [s.gesture for s in practice_steps(["Hand Swipe Up", "Open Palm"])] == ["Open Palm", "Hand Swipe Up"]
    assert len(practice_steps()) == len(PRACTICE_STEPS)


def test_poses_need_a_stable_pose_and_swipes_need_the_swipe():
    pose = practice_steps(["Thumbs Up"])[0]
    swipe = practice_steps(["Hand Swipe Up"])[0]
    assert not PracticeFrame(raw="Thumbs Up").matches(pose)  # one raw frame is not enough
    assert PracticeFrame(raw="Thumbs Up", stable="Thumbs Up").matches(pose)
    assert not PracticeFrame(stable="Open Palm").matches(swipe)
    assert PracticeFrame(stable="Open Palm", swipe="Hand Swipe Up").matches(swipe)
    assert PracticeFrame(raw="Fist", stable="Open Palm", swipe="Hand Swipe Up").seen == "Hand Swipe Up"
    assert PracticeFrame(raw="Fist").seen == "Fist"


def test_tracker_stabilises_a_held_pose_like_the_live_pipeline():
    clock = Clock()
    tracker = PracticeTracker(clock=clock)
    frames = []
    for index in range(12):
        clock.now = index * 0.033
        frames.append(tracker.update(SimpleNamespace(name="Peace Sign", landmarks=None, hands_detected=1)))
    assert frames[0].stable == "Unknown"
    assert frames[-1].stable == "Peace Sign" and frames[-1].hands == 1


def _dialog(qtbot, gestures=("Open Palm", "Hand Swipe Up")):
    session = FakeSession()
    dialog = GestureTutorialDialog(gestures=list(gestures), session=session)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, session


def test_tutorial_confirms_a_gesture_and_moves_on(qtbot):
    dialog, session = _dialog(qtbot)
    assert session.start_calls == 1
    assert dialog.title.text() == "Open Palm" and not dialog.next_button.isEnabled()

    session.observed.emit(PracticeFrame(raw="Fist", stable="Fist", hands=1))
    assert "Fist" in dialog.seen.text() and dialog.current_step.gesture == "Open Palm"

    session.observed.emit(PracticeFrame(raw="Open Palm", stable="Open Palm", hands=1))
    assert dialog.results == {"Open Palm": "recognized"}
    assert dialog.next_button.isEnabled()
    qtbot.waitUntil(lambda: dialog.title.text() == "Hand Swipe Up", timeout=3000)


def test_tutorial_steps_can_be_skipped_and_shows_a_summary(qtbot):
    dialog, session = _dialog(qtbot)
    dialog.skip_step()
    session.observed.emit(PracticeFrame(stable="Open Palm", swipe="Hand Swipe Up", hands=1))
    dialog.next_button.click()
    assert dialog.current_step is None
    assert dialog.results == {"Open Palm": "skipped", "Hand Swipe Up": "recognized"}
    assert "1 of 2" in dialog.how.text() and dialog.next_button.text() == "Done"
    assert session.stop_calls >= 1
    dialog.next_button.click()
    assert dialog.result() == GestureTutorialDialog.DialogCode.Accepted


def test_whole_tutorial_is_skippable_and_releases_the_camera(qtbot):
    dialog, session = _dialog(qtbot)
    dialog.skip_tutorial()
    assert dialog.recognized_count == 0
    assert set(dialog.results.values()) == {"skipped"}
    assert not session.is_running


def test_camera_errors_are_shown_with_a_way_out(qtbot):
    dialog, session = _dialog(qtbot)
    session.error.emit("Could not open webcam 0.")
    assert "Could not open webcam 0." in dialog.feedback.text()
    assert dialog.skip_all_button.isVisible()


def test_tutorial_preview_draws_frames(qtbot):
    dialog, session = _dialog(qtbot)
    session.frame_ready.emit(np.zeros((48, 64, 3), dtype=np.uint8))
    assert dialog.preview.pixmap() is not None and not dialog.preview.pixmap().isNull()


def test_onboarding_offers_an_optional_tutorial_step(qtbot):
    calls = []

    def launcher(camera_index, gestures, theme, parent):
        calls.append((camera_index, list(gestures), theme))
        return 9, 14

    dialog = OnboardingDialog(AppSettings(), tutorial_launcher=launcher)
    qtbot.addWidget(dialog)
    dialog.camera_group.button(1).setChecked(True)
    dialog.navigation_card.setChecked(False)
    for _ in range(3):
        dialog.next_button.click()
    assert dialog.pages.currentIndex() == 3
    dialog.tutorial_button.click()
    camera_index, gestures, theme = calls[0]
    assert camera_index == 1 and theme == "dark"
    assert "Open Palm" in gestures and not any("Swipe" in gesture for gesture in gestures)
    assert "9 of 14" in dialog.tutorial_status.text() and dialog.tutorial_result == (9, 14)


def test_onboarding_tutorial_can_be_skipped_with_continue(qtbot):
    def launcher(*args):
        raise AssertionError("the tutorial must not open unless asked")

    dialog = OnboardingDialog(AppSettings(), tutorial_launcher=launcher)
    qtbot.addWidget(dialog)
    for _ in range(dialog.pages.count() - 1):
        dialog.next_button.click()
    assert dialog.tutorial_result is None and dialog.next_button.text() == "Finish"


class AsyncStopCamera(QObject):
    """A camera whose stop finishes later, like the real threaded CameraManager."""

    frame_ready = pyqtSignal(object)
    started = pyqtSignal()
    stopped = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, stops_in_ms=150):
        super().__init__()
        self.is_running = True
        self.stops_in_ms = stops_in_ms
        self.start_calls = 0

    def start_camera(self):
        self.start_calls += 1
        self.is_running = True
        self.started.emit()

    def stop_camera(self):
        from PyQt6.QtCore import QTimer

        if self.stops_in_ms is not None:
            QTimer.singleShot(self.stops_in_ms, self._finish_stop)

    def _finish_stop(self):
        self.is_running = False
        self.stopped.emit()


def _window(qtbot, tmp_path, camera):
    from unittest.mock import MagicMock

    from PyQt6.QtCore import QSettings

    from handwave.config.settings_manager import SettingsManager
    from handwave.ui.main_window import MainWindow
    from tests.test_auto_pause import FakeClap

    onboarding = QSettings(str(tmp_path / "o.ini"), QSettings.Format.IniFormat)
    onboarding.setValue("onboarding/completed", True)
    window = MainWindow(camera_manager=camera, clap_detector=FakeClap(),
                        settings_manager=SettingsManager(tmp_path / "s.json"), onboarding_settings=onboarding)
    qtbot.addWidget(window)
    window.auto_pause.start = MagicMock()
    return window


def test_tutorial_waits_until_recognition_has_released_the_camera(qtbot, tmp_path, monkeypatch):
    # Opening the webcam while the recognition thread is still releasing it
    # corrupted the heap and crashed the app (0xc0000374).
    camera = AsyncStopCamera()
    window = _window(qtbot, tmp_path, camera)
    camera_running_when_opened = []

    class RecordingTutorial:
        def __init__(self, *args, **kwargs):
            camera_running_when_opened.append(camera.is_running)
            self.recognized_count, self.steps = 0, []

        def exec(self):
            return 0

    monkeypatch.setattr("handwave.ui.main_window.GestureTutorialDialog", RecordingTutorial)
    assert window.run_gesture_tutorial(0, ["Open Palm"], "dark") == (0, 0)
    assert camera_running_when_opened == [False]
    assert camera.start_calls == 1  # recognition resumes afterwards


def test_tutorial_is_not_opened_if_the_camera_never_stops(qtbot, tmp_path, monkeypatch):
    camera = AsyncStopCamera(stops_in_ms=None)
    window = _window(qtbot, tmp_path, camera)
    window.CAMERA_RELEASE_TIMEOUT_MS = 50
    monkeypatch.setattr("handwave.ui.main_window.QMessageBox.warning", lambda *args: None)
    monkeypatch.setattr("handwave.ui.main_window.GestureTutorialDialog",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not open")))
    assert window.run_gesture_tutorial(0, ["Open Palm"], "dark") is None
