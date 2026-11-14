"""Interactive gesture tutorial: show a gesture, the user performs it, HandWave confirms it.

The tutorial runs its own small capture + recognition pipeline with no action
worker, so practising "Open Palm" never pauses your music and practising a
swipe never switches desktops. It reuses ``CameraWorker`` for capture and
``PracticeTracker`` for judging, so a gesture passes here exactly when the
live pipeline would recognise it.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence

from PyQt6.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from handwave.gestures.practice import PracticeFrame, PracticeStep, PracticeTracker, practice_steps
from handwave.ui import motion
from handwave.ui.theme import set_tone
from handwave.vision.camera_manager import CameraWorker, LatestFrameBuffer

logger = logging.getLogger(__name__)


class _PatientCameraWorker(CameraWorker):
    """Retry opening the webcam briefly.

    When the tutorial is opened while recognition was running, the dashboard
    releases the camera asynchronously; a few retries ride that out.
    """

    OPEN_ATTEMPTS = 8
    RETRY_SECONDS = 0.4

    def _open(self) -> bool:
        for _ in range(self.OPEN_ATTEMPTS):
            if super()._open():
                return True
            if self.capture is not None:
                self.capture.release()
            if self.stop_event.wait(self.RETRY_SECONDS):
                break
        return False


class _PracticeWorker(QObject):
    """Recognise the latest frame and report what was seen. Never dispatches actions."""

    frame_ready = pyqtSignal(object)
    observed = pyqtSignal(object)
    error = pyqtSignal(str)
    stopped = pyqtSignal()

    def __init__(self, buffer: LatestFrameBuffer, stop_event: threading.Event, fast_model: bool = False) -> None:
        super().__init__()
        self.buffer, self.stop_event, self.fast_model = buffer, stop_event, fast_model

    @pyqtSlot()
    def run(self) -> None:
        engine = None
        try:
            from handwave.gestures.gesture_engine import GestureEngine

            engine = GestureEngine(overlay_enabled=True, two_hand_probe=False,
                                   model_complexity=0 if self.fast_model else 1)
            tracker = PracticeTracker()
            while not self.stop_event.is_set():
                packet = self.buffer.get_packet()
                if packet is None:
                    continue
                annotated, result = engine.process(packet.frame)
                self.observed.emit(tracker.update(result))
                self.frame_ready.emit(annotated)
        except Exception as exc:  # report to the dialog instead of crashing the app
            logger.exception("Gesture tutorial recognition failed")
            self.error.emit(str(exc))
        finally:
            if engine is not None:
                engine.close()
            self.stopped.emit()


class PracticeSession(QObject):
    """Owns the tutorial's capture and recognition threads."""

    started = pyqtSignal()
    frame_ready = pyqtSignal(object)
    observed = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, camera_index: int = 0, fast_model: bool = False, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.camera_index, self.fast_model = camera_index, fast_model
        self._stop = threading.Event()
        self._threads: list[QThread] = []
        self._workers: list[QObject] = []
        self._buffer: LatestFrameBuffer | None = None

    @property
    def is_running(self) -> bool:
        return bool(self._threads)

    def start(self) -> None:
        if self.is_running:
            return
        self._stop.clear()
        self._buffer = LatestFrameBuffer()
        capture = _PatientCameraWorker(self.camera_index, self._stop, self._buffer)
        practice = _PracticeWorker(self._buffer, self._stop, self.fast_model)
        capture.opened.connect(self.started)
        practice.frame_ready.connect(self.frame_ready)
        practice.observed.connect(self.observed)
        for worker in (capture, practice):
            thread = QThread()
            worker.moveToThread(thread)
            thread.started.connect(worker.run)
            worker.error.connect(self._on_error)
            worker.stopped.connect(thread.quit)
            self._threads.append(thread)
            self._workers.append(worker)
        for thread in self._threads:
            thread.start()

    @pyqtSlot(str)
    def _on_error(self, message: str) -> None:
        self._request_stop()
        self.error.emit(message)

    def _request_stop(self) -> None:
        self._stop.set()
        if self._buffer is not None:
            self._buffer.close()

    def stop(self, timeout_ms: int = 5000) -> None:
        """Stop both threads and wait for them, releasing the webcam."""
        self._request_stop()
        for thread in self._threads:
            thread.quit()
            if not thread.wait(timeout_ms):
                logger.warning("Gesture tutorial thread did not stop in time")
        self._threads.clear()
        self._workers.clear()


class GestureTutorialDialog(QDialog):
    """Walk through gestures one at a time; each is confirmed live or skipped.

    ``results`` maps each gesture to ``"recognized"`` or ``"skipped"`` once
    the user has reached it.
    """

    SUCCESS_PAUSE_MS = 1100

    def __init__(
        self,
        camera_index: int = 0,
        gestures: Sequence[str] | None = None,
        theme: str = "dark",
        parent=None,
        session: PracticeSession | None = None,
        fast_model: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("onboarding")
        self.setWindowTitle("Learn the gestures")
        self.setModal(True)
        self.setMinimumSize(760, 640)
        self.steps: list[PracticeStep] = practice_steps(gestures)
        self.results: dict[str, str] = {}
        self._index = 0
        self._succeeded = False
        self.session = session or PracticeSession(camera_index, fast_model, self)
        self.session.started.connect(self._camera_started)
        self.session.frame_ready.connect(self._show_frame)
        self.session.observed.connect(self.observe)
        self.session.error.connect(self._camera_error)
        self._advance_timer = QTimer(self)
        self._advance_timer.setSingleShot(True)
        self._advance_timer.timeout.connect(self.next_step)
        self._build_ui()
        from handwave.ui.theme import stylesheet
        self.setStyleSheet(stylesheet(theme))
        self._show_step()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.counter = QLabel(); self.counter.setObjectName("eyebrow")
        self.title = QLabel(); self.title.setObjectName("onboardingTitle")
        self.glyph = QLabel(); self.glyph.setObjectName("onboardingHero")
        self.glyph.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.how = QLabel(); self.how.setObjectName("onboardingCopy"); self.how.setWordWrap(True)
        heading = QHBoxLayout()
        text = QVBoxLayout(); text.setSpacing(6)
        text.addWidget(self.counter); text.addWidget(self.title); text.addWidget(self.how)
        heading.addLayout(text, 1)
        heading.addWidget(self.glyph)

        self.preview = QLabel("Starting the camera…")
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(480, 300)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.feedback = QLabel("Getting the camera ready. This takes a few seconds the first time.")
        self.feedback.setObjectName("note")
        self.feedback.setWordWrap(True)
        self.seen = QLabel("")
        self.seen.setObjectName("onboardingCopy")

        self.skip_all_button = motion.UnderlineButton("Skip tutorial")
        self.skip_all_button.setObjectName("ghostButton")
        self.skip_button = motion.UnderlineButton("Skip this gesture")
        self.skip_button.setObjectName("ghostButton")
        self.next_button = QPushButton("Next")
        self.next_button.setObjectName("primaryButton")
        self.next_button.setCursor(Qt.CursorShape.PointingHandCursor)
        controls = QHBoxLayout()
        controls.addWidget(self.skip_all_button)
        controls.addStretch()
        controls.addWidget(self.skip_button)
        controls.addSpacing(8)
        controls.addWidget(self.next_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 26)
        layout.setSpacing(10)
        layout.addLayout(heading)
        layout.addWidget(self.preview, 1)
        layout.addWidget(self.seen)
        layout.addWidget(self.feedback)
        layout.addSpacing(6)
        layout.addLayout(controls)

        self.skip_all_button.clicked.connect(self.skip_tutorial)
        self.skip_button.clicked.connect(self.skip_step)
        self.next_button.clicked.connect(self._next_clicked)

    @property
    def current_step(self) -> PracticeStep | None:
        return self.steps[self._index] if self._index < len(self.steps) else None

    def _show_step(self) -> None:
        self._succeeded = False
        self._advance_timer.stop()
        step = self.current_step
        if step is None:
            self._show_summary()
            return
        kind = "Hold this pose" if step.kind == "pose" else "Do this movement"
        self.counter.setText(f"GESTURE {self._index + 1} OF {len(self.steps)}  ·  {kind.upper()}")
        self.title.setText(step.gesture)
        self.glyph.setText(step.glyph)
        self.how.setText(step.how)
        self.seen.setText("")
        self.next_button.setText("Next")
        self.next_button.setEnabled(False)
        self.skip_button.setVisible(True)
        if self.session.is_running:
            self._set_feedback(self._waiting_text(step), "idle")

    @staticmethod
    def _waiting_text(step: PracticeStep) -> str:
        if step.kind == "pose":
            return "Hold the pose until it turns green. It needs about a quarter of a second of steady pose."
        return "Make one quick, straight movement. If it doesn't register, start a little further back and move faster."

    def _show_summary(self) -> None:
        recognized = sum(1 for result in self.results.values() if result == "recognized")
        self.counter.setText("TUTORIAL COMPLETE")
        self.title.setText("Nice work")
        self.glyph.setText("✓")
        self.how.setText(
            f"HandWave recognised {recognized} of {len(self.steps)} gestures. "
            "Practise again any time from Configure Gestures."
        )
        self.seen.setText("")
        self._set_feedback("Gestures are matched the same way when recognition is on.", "idle")
        self.skip_button.setVisible(False)
        self.skip_all_button.setVisible(False)
        self.next_button.setText("Done")
        self.next_button.setEnabled(True)
        self.session.stop()
        self.preview.clear()
        self.preview.setText("Camera off")

    def _set_feedback(self, text: str, tone: str) -> None:
        self.feedback.setText(text)
        set_tone(self.feedback, tone)

    # ----------------------------------------------------------- behaviour
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self.current_step is not None and not self.session.is_running:
            self.session.start()

    @pyqtSlot()
    def _camera_started(self) -> None:
        step = self.current_step
        if step is not None:
            self._set_feedback(self._waiting_text(step), "idle")

    @pyqtSlot(str)
    def _camera_error(self, message: str) -> None:
        self.preview.clear()
        self.preview.setText("Camera unavailable")
        self._set_feedback(
            f"{message} Close any app using the camera and open the tutorial again, or skip it.", "error"
        )

    @pyqtSlot(object)
    def observe(self, frame: PracticeFrame) -> None:
        """Judge one recognised frame against the current gesture."""
        step = self.current_step
        if step is None or self._succeeded:
            return
        if frame.matches(step):
            self._succeeded = True
            self.results[step.gesture] = "recognized"
            self.seen.setText(f"✓  Recognised: {step.gesture}")
            set_tone(self.seen, "live")
            self._set_feedback("That's exactly what HandWave looks for.", "live")
            self.next_button.setEnabled(True)
            self.next_button.setText("Finish" if self._index == len(self.steps) - 1 else "Next")
            self._advance_timer.start(self.SUCCESS_PAUSE_MS)
            return
        if frame.hands == 0:
            self.seen.setText("No hand in view yet")
        elif frame.seen == "Unknown":
            self.seen.setText("Seeing a hand, but not a known gesture yet")
        else:
            self.seen.setText(f"Seeing: {frame.seen}")
        set_tone(self.seen, "idle")

    @pyqtSlot(object)
    def _show_frame(self, frame: object) -> None:
        if not hasattr(frame, "shape") or self.current_step is None:
            return
        height, width = frame.shape[:2]
        image = QImage(frame.data, width, height, frame.strides[0], QImage.Format.Format_BGR888)
        pixmap = QPixmap.fromImage(image).scaled(
            self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.preview.setPixmap(pixmap)

    def _next_clicked(self) -> None:
        if self.current_step is None:
            self.accept()
        else:
            self.next_step()

    @pyqtSlot()
    def next_step(self) -> None:
        if self.current_step is None:
            return
        self._index += 1
        self._show_step()

    def skip_step(self) -> None:
        step = self.current_step
        if step is not None:
            self.results.setdefault(step.gesture, "skipped")
            self.next_step()

    def skip_tutorial(self) -> None:
        for step in self.steps[self._index:]:
            self.results.setdefault(step.gesture, "skipped")
        self.reject()

    def done(self, result: int) -> None:  # noqa: D401 - Qt override
        self._advance_timer.stop()
        self.session.stop()
        super().done(result)

    @property
    def recognized_count(self) -> int:
        return sum(1 for result in self.results.values() if result == "recognized")
