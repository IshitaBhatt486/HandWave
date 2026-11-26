"""Small live time-series charts for the diagnostics page.

One measure per chart (never two y-scales), a 2 px line in the theme's
validated chart colour over a faint area wash, recessive grid and axis
labels in text colours, the latest value marked with a ringed dot, and a
hover crosshair with a tooltip. A single series needs no legend: the card
title names it.
"""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from handwave.ui.theme import palette


def nice_ceiling(value: float) -> float:
    """Round up to 1, 2, 2.5 or 5 x 10^n so axis ticks read cleanly."""
    if value <= 0:
        return 1.0
    exponent = math.floor(math.log10(value))
    base = 10 ** exponent
    for step in (1, 2, 2.5, 5, 10):
        if value <= step * base + 1e-9:
            return step * base
    return 10 * base


class TimeSeriesChart(QWidget):
    """A rolling line chart of one metric over the last ``window_seconds``."""

    def __init__(
        self,
        unit: str = "",
        window_seconds: float = 60.0,
        floor_max: float = 1.0,
        formatter: Callable[[float], str] | None = None,
        clock: Callable[[], float] = time.monotonic,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.unit = unit
        self.window_seconds = window_seconds
        self.floor_max = floor_max
        self.formatter = formatter or (lambda value: f"{value:.1f}")
        self._clock = clock
        self._points: deque[tuple[float, float]] = deque(maxlen=2000)
        self._hover_x: float | None = None
        self.colors = {key: QColor(value) for key, value in palette("dark").items() if not value.startswith("rgba")}
        self.setMouseTracking(True)
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    # ----------------------------------------------------------------- data
    def set_theme(self, mode: str) -> None:
        self.colors = {key: QColor(value) for key, value in palette(mode).items() if not value.startswith("rgba")}
        self.update()

    def append(self, value: float, timestamp: float | None = None) -> None:
        now = self._clock() if timestamp is None else timestamp
        self._points.append((now, float(value)))
        while self._points and now - self._points[0][0] > self.window_seconds:
            self._points.popleft()
        self.update()

    def clear(self) -> None:
        self._points.clear()
        self.update()

    @property
    def values(self) -> list[float]:
        return [value for _, value in self._points]

    def y_max(self) -> float:
        # 10% headroom above the data so the line never touches the top; the
        # floor is already a round number and keeps a quiet idle chart steady.
        return nice_ceiling(max(self.floor_max, max(self.values, default=0.0) * 1.1))

    # ------------------------------------------------------------- geometry
    def _plot_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(44, 8, -10, -22)

    def _point_at(self, plot: QRectF, now: float, timestamp: float, value: float, top: float) -> QPointF:
        x = plot.right() - (now - timestamp) / self.window_seconds * plot.width()
        y = plot.bottom() - (value / top) * plot.height()
        return QPointF(x, y)

    def _nearest(self, plot: QRectF, now: float, top: float, x: float) -> tuple[QPointF, float, float] | None:
        best = None
        for timestamp, value in self._points:
            point = self._point_at(plot, now, timestamp, value, top)
            distance = abs(point.x() - x)
            if best is None or distance < best[0]:
                best = (distance, point, timestamp, value)
        return None if best is None else best[1:]

    # ---------------------------------------------------------------- events
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._hover_x = event.position().x()
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_x = None
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        c = self.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot = self._plot_rect()
        top = self.y_max()
        small = QFont(self.font())
        small.setPointSizeF(8)
        painter.setFont(small)

        # Recessive grid: three hairlines with muted tick labels.
        for fraction in (0.0, 0.5, 1.0):
            y = plot.bottom() - fraction * plot.height()
            painter.setPen(QPen(c["line_soft"], 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(c["faint"])
            painter.drawText(QRectF(0, y - 8, plot.left() - 8, 16),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.formatter(top * fraction))
        painter.setPen(c["faint"])
        painter.drawText(QRectF(plot.left(), plot.bottom() + 4, 80, 16), Qt.AlignmentFlag.AlignLeft,
                         f"{self.window_seconds:.0f}s ago")
        painter.drawText(QRectF(plot.right() - 80, plot.bottom() + 4, 80, 16), Qt.AlignmentFlag.AlignRight, "now")

        if len(self._points) < 2:
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, "Waiting for data")
            painter.end()
            return

        now = self._points[-1][0]
        points = [self._point_at(plot, now, t, v, top) for t, v in self._points]
        line = QPainterPath(points[0])
        for point in points[1:]:
            line.lineTo(point)
        area = QPainterPath(line)
        area.lineTo(points[-1].x(), plot.bottom())
        area.lineTo(points[0].x(), plot.bottom())
        area.closeSubpath()
        wash = QLinearGradient(0, plot.top(), 0, plot.bottom())
        top_color = QColor(c["chart"]); top_color.setAlphaF(0.22)
        bottom_color = QColor(c["chart"]); bottom_color.setAlphaF(0.0)
        wash.setColorAt(0, top_color)
        wash.setColorAt(1, bottom_color)
        painter.save()
        painter.setClipRect(plot)
        painter.fillPath(area, wash)
        painter.setPen(QPen(c["chart"], 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(line)
        painter.restore()

        # Latest value: an 8 px marker with a 2 px surface ring.
        last = points[-1]
        painter.setPen(QPen(c["surface"], 2))
        painter.setBrush(c["chart"])
        painter.drawEllipse(last, 4.5, 4.5)

        if self._hover_x is not None and plot.left() <= self._hover_x <= plot.right():
            nearest = self._nearest(plot, now, top, self._hover_x)
            if nearest is not None:
                point, timestamp, value = nearest
                painter.setPen(QPen(c["faint"], 1, Qt.PenStyle.DashLine))
                painter.drawLine(QPointF(point.x(), plot.top()), QPointF(point.x(), plot.bottom()))
                painter.setPen(QPen(c["surface"], 2))
                painter.setBrush(c["chart"])
                painter.drawEllipse(point, 4.5, 4.5)
                ago = now - timestamp
                text = f"{self.formatter(value)} {self.unit}".strip() + (f"  ·  {ago:.0f}s ago" if ago >= 1 else "  ·  now")
                metrics = painter.fontMetrics()
                box = QRectF(0, 0, metrics.horizontalAdvance(text) + 18, metrics.height() + 10)
                box.moveTopLeft(QPointF(point.x() + 10, max(plot.top(), point.y() - box.height() - 6)))
                if box.right() > self.width() - 2:
                    box.moveRight(point.x() - 10)
                painter.setPen(QPen(c["line"], 1))
                painter.setBrush(c["raised"])
                painter.drawRoundedRect(box, 8, 8)
                painter.setPen(c["text"])
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.end()
