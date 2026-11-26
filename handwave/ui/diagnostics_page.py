"""Real-time diagnostics workspace for HandWave."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from handwave.ui.charts import TimeSeriesChart
from handwave.ui.theme import ElevatedCard, set_tone


class DiagnosticsPage(QWidget):
    """Present live pipeline health without coupling to processing internals.

    Layout, top to bottom: what is recognised right now; four trend charts
    for the measures that change (recognition rate, latency, CPU, memory);
    then the steadier numbers as plain tiles.
    """

    CHARTS = (
        # key, label, caption, unit, floor for the y-axis maximum, formatter
        ("recognition_fps", "Recognition FPS", "frames recognised per second", "fps", 30.0, lambda v: f"{v:.0f}"),
        ("latency", "Latency", "capture to recognition", "ms", 50.0, lambda v: f"{v:.0f}"),
        ("cpu", "CPU", "HandWave process", "%", 25.0, lambda v: f"{v:.0f}"),
        ("memory", "Memory", "working set", "MB", 200.0, lambda v: f"{v:.0f}"),
    )
    TILES = (
        ("camera_fps", "Camera FPS", "0.0", "frames / second"),
        ("threads", "Active threads", "0", "pipeline workers"),
        ("cursor_overlay", "Cursor overlay", "Idle", "visual-assist state"),
        ("overlay_fps", "Overlay FPS", "0.0", "overlay renders / second"),
        ("overlay_cpu", "Overlay CPU", "0.000%", "paint-time CPU estimate"),
        ("overlay_memory", "Overlay memory", "0.0 KB", "ARGB overlay surface estimate"),
    )
    INITIAL = {"recognition_fps": "0.0", "latency": "0.0 ms", "cpu": "0.0%", "memory": "0.0 MB"}

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._values: dict[str, QLabel] = {}
        self.charts: dict[str, TimeSeriesChart] = {}

        title = QLabel("Diagnostics")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Live performance and recognition, over the last minute")
        subtitle.setObjectName("pageSubtitle")
        self.live_status = QLabel("●  PAUSED")
        self.live_status.setObjectName("diagnosticsStatus")
        heading = QHBoxLayout()
        heading_text = QVBoxLayout()
        heading_text.setSpacing(2)
        heading_text.addWidget(title)
        heading_text.addWidget(subtitle)
        heading.addLayout(heading_text, 1)
        heading.addWidget(self.live_status, 0, Qt.AlignmentFlag.AlignVCenter)

        # --- what is recognised right now
        gesture_card = ElevatedCard()
        gesture_layout = QVBoxLayout(gesture_card)
        gesture_layout.setSpacing(4)
        gesture_layout.addWidget(self._label("CURRENT GESTURE", "metricName"))
        self.current_gesture = self._label("No gesture detected", "currentGestureValue")
        self.gesture_detail = self._label("Raw  Unknown   •   Stable  Unknown", "metricCaption")
        gesture_layout.addWidget(self.current_gesture)
        gesture_layout.addWidget(self.gesture_detail)
        self._pad(gesture_layout)

        # --- trends
        chart_grid = QGridLayout()
        chart_grid.setSpacing(4)
        for index, (key, label, caption, unit, floor, formatter) in enumerate(self.CHARTS):
            card = ElevatedCard()
            layout = QVBoxLayout(card)
            layout.setSpacing(2)
            top = QHBoxLayout()
            names = QVBoxLayout()
            names.setSpacing(2)
            names.addWidget(self._label(label.upper(), "metricName"))
            names.addWidget(self._label(caption, "metricCaption"))
            top.addLayout(names, 1)
            value = self._label(self.INITIAL[key], "metricValue")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            top.addWidget(value)
            layout.addLayout(top)
            layout.addSpacing(6)
            chart = TimeSeriesChart(unit=unit, floor_max=floor, formatter=formatter)
            chart.setAccessibleName(f"{label} over the last minute")
            layout.addWidget(chart, 1)
            self._pad(layout)
            card.setMinimumHeight(230)
            chart_grid.addWidget(card, index // 2, index % 2)
            self._values[key] = value
            self.charts[key] = chart

        # --- steady numbers
        tiles_card = ElevatedCard()
        tiles = QGridLayout(tiles_card)
        tiles.setHorizontalSpacing(28)
        tiles.setVerticalSpacing(20)
        for index, (key, label, initial, caption) in enumerate(self.TILES):
            block = QFrame()
            block.setObjectName("metricCard")
            block_layout = QVBoxLayout(block)
            block_layout.setContentsMargins(0, 0, 0, 0)
            block_layout.setSpacing(2)
            block_layout.addWidget(self._label(label.upper(), "metricName"))
            value = self._label(initial, "metricValue")
            block_layout.addWidget(value)
            block_layout.addWidget(self._label(caption, "metricCaption"))
            tiles.addWidget(block, index // 3, index % 3)
            self._values[key] = value
        self._pad(tiles)

        content = QWidget()
        content.setObjectName("workspace")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 28)
        layout.setSpacing(12)
        heading.setContentsMargins(12, 0, 12, 4)
        layout.addLayout(heading)
        layout.addWidget(gesture_card)
        layout.addLayout(chart_grid)
        layout.addWidget(tiles_card)
        layout.addStretch()

        scroll = QScrollArea()
        scroll.setObjectName("workspaceScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    @staticmethod
    def _label(text: str, name: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName(name)
        return label

    @staticmethod
    def _pad(layout) -> None:
        """Inner padding; the card already reserves its shadow through its own margins."""
        layout.setContentsMargins(22, 18, 22, 18)

    def set_theme(self, mode: str) -> None:
        for chart in self.charts.values():
            chart.set_theme(mode)

    def update_metrics(self, metrics: object) -> None:
        self._values["camera_fps"].setText(f"{metrics.camera_fps:.1f}")
        self._values["recognition_fps"].setText(f"{metrics.recognition_fps:.1f}")
        self._values["latency"].setText(f"{metrics.latency_ms:.1f} ms")
        self._values["cpu"].setText(f"{metrics.cpu_percent:.1f}%")
        self._values["memory"].setText(f"{metrics.memory_mb:.1f} MB")
        self._values["threads"].setText(str(metrics.active_threads))
        self.charts["recognition_fps"].append(metrics.recognition_fps)
        self.charts["latency"].append(metrics.latency_ms)
        self.charts["cpu"].append(metrics.cpu_percent)
        self.charts["memory"].append(metrics.memory_mb)

    def update_gesture(self, raw: str, stable: str) -> None:
        current = stable if stable != "Unknown" else raw
        self.current_gesture.setText(
            "No gesture detected" if current == "Unknown" else current
        )
        self.gesture_detail.setText(f"Raw  {raw}   •   Stable  {stable}")

    def update_cursor_overlay(self, state: object, metrics: object) -> None:
        """Show overlay-local measurements; no pipeline worker is sampled here."""
        self._values["cursor_overlay"].setText(str(getattr(state, "value", state)).replace("_", " ").title())
        self._values["overlay_fps"].setText(f"{getattr(metrics, 'render_fps', 0.0):.1f}")
        self._values["overlay_cpu"].setText(f"{getattr(metrics, 'paint_cpu_percent', 0.0):.3f}%")
        self._values["overlay_memory"].setText(f"{getattr(metrics, 'framebuffer_kb', 0.0):.1f} KB")

    def set_pipeline_active(self, active: bool) -> None:
        self.live_status.setText("●  LIVE" if active else "●  PAUSED")
        set_tone(self.live_status, "live" if active else "idle")
        if not active:
            self._values["threads"].setText("0")
