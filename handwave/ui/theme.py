"""HandWave's visual language: one palette per theme and one stylesheet.

Green, soft and tactile, matching the app icon: a deep green-black (or mint
white) canvas, content grouped on rounded raised cards with soft shadows,
buttons with a gentle 3D bevel that presses in, and one green accent for what
is live or actionable.

Type uses two families, each with one job: Poppins (bundled, SIL OFL) for
display text and numbers, the platform UI face (Segoe UI Variable / San
Francisco) for body text, where it is sharpest at small sizes.

Widgets express state through a ``tone`` property ("idle", "live",
"pending", "error") rather than inline colours, so both themes stay
consistent.
"""

from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFontDatabase, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QWidget

logger = logging.getLogger(__name__)

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0b1311", "surface": "#121c19", "raised": "#18241f", "raised_hi": "#1f2e28",
        "line": "#26362f", "line_soft": "#1c2925", "edge": "#060b09",
        "text": "#e7f3ed", "muted": "#93ab9f", "faint": "#61786d",
        "accent": "#3ddc84", "accent_hi": "#6ee7a4", "accent_hover": "#5ae597", "accent_press": "#2bbf6e",
        "accent_edge": "#1d8a4f", "on_accent": "#04140b",
        "accent_soft": "rgba(61, 220, 132, 0.12)",
        # Chart line: the accent stepped into the dark-mode lightness band
        # (validated with the dataviz palette checker against "surface").
        "chart": "#25a862",
        "pending": "#e0b85c", "error": "#f2877b", "preview": "#060c0a",
        "shadow": "rgba(0, 0, 0, 0.55)",
    },
    "light": {
        "bg": "#eef5f1", "surface": "#ffffff", "raised": "#f4f9f6", "raised_hi": "#ffffff",
        "line": "#cfe0d6", "line_soft": "#dfebe4", "edge": "#b9cec2",
        "text": "#10211a", "muted": "#4f665a", "faint": "#86a093",
        "accent": "#15803d", "accent_hi": "#22a052", "accent_hover": "#166d36", "accent_press": "#11612f",
        "accent_edge": "#0c4a24", "on_accent": "#ffffff",
        "accent_soft": "rgba(21, 128, 61, 0.10)",
        "chart": "#15803d",
        "pending": "#a16207", "error": "#b42318", "preview": "#dce9e2",
        "shadow": "rgba(16, 51, 33, 0.16)",
    },
}

DISPLAY_FAMILY = "Poppins"
DISPLAY_FONT = f"'{DISPLAY_FAMILY}', 'Segoe UI Variable Display', 'Segoe UI', '.AppleSystemUIFont', 'Helvetica Neue'"
TEXT_FONT = "'Segoe UI Variable Text', 'Segoe UI', '.AppleSystemUIFont', 'Helvetica Neue'"
MONO_FONT = "'Cascadia Mono', 'Consolas', 'SF Mono', 'Menlo'"

RADIUS_CARD = 18
RADIUS_CONTROL = 12

_fonts_loaded = False


def fonts_dir() -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return root / "handwave" / "assets" / "fonts"


def load_fonts() -> bool:
    """Register the bundled display font with Qt (idempotent). Returns True if available."""
    global _fonts_loaded
    if _fonts_loaded:
        return True
    loaded = 0
    for path in sorted(fonts_dir().glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(path)) >= 0:
            loaded += 1
        else:
            logger.warning("Could not load font %s", path.name)
    _fonts_loaded = loaded > 0
    return _fonts_loaded


def palette(mode: str) -> dict[str, str]:
    return PALETTES["light" if mode == "light" else "dark"]


def set_tone(widget: QWidget, tone: str) -> None:
    """Apply a semantic state colour defined by the stylesheet."""
    if widget.property("tone") == tone:
        return
    widget.setProperty("tone", tone)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


def _rgba(value: str) -> QColor:
    if value.startswith("rgba"):
        r, g, b, a = (part.strip() for part in value[5:-1].split(","))
        color = QColor(int(r), int(g), int(b))
        color.setAlphaF(float(a))
        return color
    return QColor(value)


def add_button_shadow(widget: QWidget, mode: str = "dark", blur: int = 18, offset: float = 3.0) -> None:
    """A soft drop shadow under a raised button (small widgets only: it re-renders the widget)."""
    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsDropShadowEffect):
        if effect is not None:
            return  # another effect (e.g. a fade) owns this widget
        effect = QGraphicsDropShadowEffect(widget)
        widget.setGraphicsEffect(effect)
    color = _rgba(palette(mode)["shadow"])
    color.setAlphaF(min(1.0, color.alphaF() * 0.9))
    effect.setColor(color)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset)


class ElevatedCard(QFrame):
    """A rounded surface on a soft shadow, painted directly.

    ``QGraphicsDropShadowEffect`` would re-render and blur the whole subtree
    every time any child changes; on a card holding the 30 fps camera preview
    that is a real CPU cost. Painting a few translucent rounded rectangles is
    effectively free and looks the same. ``SHADOW`` pixels around the card
    are reserved for the shadow through the contents margins.
    """

    SHADOW = 12
    colors = {key: _rgba(value) for key, value in palette("dark").items()}

    def __init__(self, parent: QWidget | None = None, padding: int = 24) -> None:
        super().__init__(parent)
        self.setObjectName("elevatedCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.padding = padding
        self.setContentsMargins(self.SHADOW, self.SHADOW - 4, self.SHADOW, self.SHADOW + 4)

    @classmethod
    def set_theme(cls, mode: str) -> None:
        cls.colors = {key: _rgba(value) for key, value in palette(mode).items()}

    def body_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(self.SHADOW, self.SHADOW - 4, -self.SHADOW, -self.SHADOW - 4)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = self.body_rect()
        shadow = QColor(self.colors["shadow"])
        base_alpha = shadow.alphaF()
        steps = 8
        painter.setPen(Qt.PenStyle.NoPen)
        for step in range(steps, 0, -1):
            grow = step * 1.4
            shadow.setAlphaF(base_alpha * 0.16 * (1 - step / (steps + 1)) ** 1.6)
            painter.setBrush(shadow)
            painter.drawRoundedRect(body.adjusted(-grow, -grow + 3, grow, grow + 4), RADIUS_CARD + grow, RADIUS_CARD + grow)
        painter.setBrush(self.colors["surface"])
        painter.setPen(QPen(self.colors["line_soft"], 1))
        painter.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS_CARD, RADIUS_CARD)
        # A one-pixel top highlight sells the raised surface.
        highlight = QColor(self.colors["raised_hi"])
        highlight.setAlphaF(0.55)
        painter.setPen(QPen(highlight, 1))
        painter.drawLine(QPointF(body.left() + RADIUS_CARD, body.top() + 1.5), QPointF(body.right() - RADIUS_CARD, body.top() + 1.5))
        painter.end()


def _check_image(color: str) -> str:
    """A crisp checkmark PNG for checkbox indicators (generated once, cached)."""
    folder = Path(tempfile.gettempdir()) / "handwave-theme"
    path = folder / f"check-{color.strip('#')}.png"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        pixmap = QPixmap(28, 28)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        tick = QPainterPath(QPointF(7, 14.5))
        tick.lineTo(12, 19.5)
        tick.lineTo(21, 9)
        painter.drawPath(tick)
        painter.end()
        pixmap.save(str(path))
    return path.as_posix()


def stylesheet(mode: str = "dark") -> str:
    p = palette(mode)
    check = _check_image(p["on_accent"])
    rc, rk = RADIUS_CARD, RADIUS_CONTROL
    raised = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p['raised_hi']}, stop:1 {p['raised']})"
    raised_hover = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p['raised_hi']}, stop:1 {p['raised_hi']})"
    accent = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p['accent_hi']}, stop:1 {p['accent']})"
    accent_hover = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p['accent_hi']}, stop:1 {p['accent_hover']})"
    return f"""
        /* ---------- canvas & type ---------- */
        QMainWindow, QDialog, QMessageBox {{ background: {p['bg']}; }}
        QWidget {{ background: {p['bg']}; color: {p['text']}; font-family: {TEXT_FONT}; font-size: 13px; }}
        QLabel, QCheckBox, QRadioButton {{ background: transparent; }}
        QToolTip {{ background: {p['raised']}; color: {p['text']}; border: 1px solid {p['line']};
                    border-radius: 8px; padding: 6px 10px; }}
        QFrame#elevatedCard, QFrame#elevatedCard QWidget#cardBody {{ background: transparent; }}
        QFrame#elevatedCard QLabel, QFrame#elevatedCard QCheckBox {{ background: transparent; }}

        /* ---------- header ---------- */
        QLabel#brand {{ font-family: {DISPLAY_FONT}; font-size: 26px; font-weight: 600; letter-spacing: 0.2px; }}
        QLabel#tagline {{ color: {p['faint']}; font-size: 10px; font-weight: 600; letter-spacing: 2px; }}
        QFrame#statusBadge {{ background: {p['surface']}; border: 1px solid {p['line_soft']}; border-radius: 13px; }}
        QLabel#statusText {{ color: {p['muted']}; font-size: 12px; font-weight: 600; }}
        QLabel#statusDot {{ font-size: 10px; color: {p['faint']}; }}
        QLabel#statusDot[tone="live"] {{ color: {p['accent']}; }}
        QLabel#statusDot[tone="pending"] {{ color: {p['pending']}; }}
        QLabel#statusDot[tone="error"] {{ color: {p['error']}; }}

        /* ---------- status chips ---------- */
        QFrame#statusStrip {{ background: transparent; border: none; }}
        QLabel#systemIndicator {{ color: {p['faint']}; background: {p['surface']}; border: 1px solid {p['line_soft']};
                                  border-radius: 13px; padding: 5px 12px; font-size: 10px; font-weight: 700;
                                  letter-spacing: 1.2px; }}
        QLabel#systemIndicator[tone="live"] {{ color: {p['accent']}; border-color: {p['accent_edge']}; background: {p['accent_soft']}; }}
        QLabel#systemIndicator[tone="pending"] {{ color: {p['pending']}; }}
        QLabel#systemIndicator[tone="error"] {{ color: {p['error']}; }}

        /* ---------- workspace ---------- */
        QScrollArea#workspaceScroll, QWidget#workspace {{ background: {p['bg']}; border: none; }}
        QFrame#card {{ background: transparent; border: none; }}
        QFrame#sidebar {{ background: transparent; border: none; }}
        QLabel#cardTitle {{ font-family: {DISPLAY_FONT}; font-size: 18px; font-weight: 600; }}
        QLabel#cardSubtitle {{ color: {p['muted']}; font-size: 12px; }}
        QLabel#privacyNotice {{ color: {p['faint']}; font-size: 11px; }}
        QLabel#preview {{ background: {p['preview']}; border: 1px solid {p['line_soft']}; border-radius: 14px;
                          color: {p['faint']}; font-size: 12px; font-weight: 600; letter-spacing: 1.5px; }}
        QLabel#sectionLabel {{ color: {p['faint']}; font-size: 10px; font-weight: 700; letter-spacing: 1.8px; }}
        QLabel#liveGesture {{ font-family: {DISPLAY_FONT}; font-size: 26px; font-weight: 500; color: {p['accent']}; }}
        QLabel#liveGesture[tone="idle"] {{ color: {p['faint']}; font-weight: 400; }}
        QLabel#liveHint {{ color: {p['text']}; font-size: 13px; }}
        QLabel#liveGestureDetail, QLabel#confidenceLabel {{ color: {p['muted']}; font-size: 12px; }}
        QProgressBar {{ background: {p['line_soft']}; border: none; border-radius: 4px; color: {p['muted']};
                        text-align: right; font-size: 11px; }}
        QProgressBar::chunk {{ background: {accent}; border-radius: 4px; }}
        QProgressBar#confidenceBar {{ border-radius: 4px; }}
        QProgressBar#confidenceBar::chunk {{ border-radius: 4px; }}
        QListWidget#activityList {{ background: transparent; border: none; outline: none; color: {p['text']}; }}
        QListWidget#activityList::item {{ padding: 8px 6px; border-bottom: 1px solid {p['line_soft']}; }}
        QListWidget#activityList::item:selected {{ background: {p['accent_soft']}; color: {p['text']}; border-radius: 8px; }}
        QLabel#diagnostics {{ color: {p['muted']}; font-family: {MONO_FONT}; font-size: 11px; line-height: 150%; }}

        /* ---------- buttons: raised, with an edge that presses in ---------- */
        QPushButton {{ background: {raised}; color: {p['text']}; border: 1px solid {p['line']};
                       border-bottom: 3px solid {p['edge']}; border-radius: {rk}px;
                       padding: 8px 18px; font-size: 12px; font-weight: 600; }}
        QPushButton:hover {{ background: {raised_hover}; border-color: {p['faint']}; border-bottom-color: {p['edge']}; }}
        QPushButton:pressed {{ background: {p['raised']}; border-bottom-width: 1px; padding-top: 10px; }}
        QPushButton:disabled {{ color: {p['faint']}; background: {p['surface']}; border-color: {p['line_soft']};
                                border-bottom-color: {p['line_soft']}; }}
        QPushButton:default {{ border-color: {p['accent_edge']}; color: {p['accent']}; }}
        QPushButton#primaryButton {{ background: {accent}; color: {p['on_accent']}; border: 1px solid {p['accent']};
                                     border-bottom: 3px solid {p['accent_edge']}; font-family: {DISPLAY_FONT};
                                     font-weight: 600; font-size: 13px; letter-spacing: 0.2px; padding: 9px 22px; }}
        QPushButton#primaryButton:hover {{ background: {accent_hover}; }}
        QPushButton#primaryButton:pressed {{ background: {p['accent_press']}; border-bottom-width: 1px; padding-top: 11px; }}
        QPushButton#primaryButton:disabled {{ background: {p['raised']}; color: {p['faint']}; border-color: {p['line']};
                                              border-bottom-color: {p['line']}; }}
        QPushButton#toolButton {{ padding: 6px 14px; font-size: 12px; font-weight: 600; color: {p['muted']}; }}
        QPushButton#toolButton:hover {{ color: {p['text']}; }}
        QPushButton#ghostButton {{ background: transparent; border: none; color: {p['muted']}; padding: 8px 10px; }}
        QPushButton#ghostButton:hover {{ color: {p['text']}; background: {p['accent_soft']}; border-radius: {rk}px; }}
        QPushButton#ghostButton:pressed {{ color: {p['accent']}; background: transparent; padding-top: 8px; }}
        QPushButton#themeButton, QPushButton#helpButton, QPushButton#headerButton {{
            padding: 6px 14px; font-size: 12px; color: {p['muted']}; border-radius: 16px; }}
        QPushButton#themeButton:hover, QPushButton#helpButton:hover, QPushButton#headerButton:hover {{ color: {p['text']}; }}

        /* ---------- page navigation: a segmented pill in the header ---------- */
        QFrame#segmented {{ background: {p['surface']}; border: 1px solid {p['line_soft']}; border-radius: 15px; }}
        QPushButton#navButton {{ background: transparent; border: none; border-radius: 12px; color: {p['muted']};
            padding: 5px 16px; font-size: 12px; font-weight: 600; }}
        QPushButton#navButton:hover {{ color: {p['text']}; background: {p['accent_soft']}; }}
        QPushButton#navButton:checked {{ background: {accent}; color: {p['on_accent']}; }}
        QPushButton#navButton:pressed {{ padding-top: 5px; }}
        QTabWidget#mainPages::pane {{ border: none; background: {p['bg']}; padding: 0; margin: 0; }}
        QTabWidget#mainPages::tab-bar {{ left: 40px; }}
        QTabWidget#mainPages > QTabBar {{ background: {p['bg']}; }}
        QTabWidget#mainPages > QTabBar::tab {{ background: {p['surface']}; color: {p['muted']}; border: 1px solid {p['line_soft']};
            padding: 8px 20px; margin: 14px 0 4px 0; font-size: 11px; font-weight: 700; letter-spacing: 1.4px; }}
        QTabWidget#mainPages > QTabBar::tab:first {{ border-top-left-radius: 16px; border-bottom-left-radius: 16px; }}
        QTabWidget#mainPages > QTabBar::tab:last {{ border-top-right-radius: 16px; border-bottom-right-radius: 16px; }}
        QTabWidget#mainPages > QTabBar::tab:hover {{ color: {p['text']}; }}
        QTabWidget#mainPages > QTabBar::tab:selected {{ background: {accent}; color: {p['on_accent']}; border-color: {p['accent']}; }}

        /* ---------- dialog tabs & forms ---------- */
        QTabWidget::pane {{ border: 1px solid {p['line_soft']}; border-radius: {rc}px; background: {p['bg']};
                            top: -1px; padding: 10px; }}
        QTabBar::tab {{ background: transparent; color: {p['muted']}; border: none; border-radius: 10px;
                        padding: 8px 14px; margin: 0 2px 8px 0; font-size: 12px; font-weight: 600; }}
        QTabBar::tab:hover {{ color: {p['text']}; background: {p['accent_soft']}; }}
        QTabBar::tab:selected {{ color: {p['on_accent']}; background: {accent}; }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {p['bg']}; color: {p['text']};
            border: 1px solid {p['line']}; border-radius: 10px; padding: 6px 10px; min-height: 18px;
            selection-background-color: {p['accent']}; selection-color: {p['on_accent']}; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {p['accent']}; }}
        QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
            color: {p['faint']}; background: transparent; border-color: {p['line_soft']}; }}
        QComboBox::drop-down {{ border: none; width: 24px; }}
        QComboBox QAbstractItemView {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['line']};
            border-radius: 10px; selection-background-color: {p['accent_soft']}; selection-color: {p['text']};
            outline: none; padding: 4px; }}
        QCheckBox {{ spacing: 10px; }}
        QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {p['faint']}; border-radius: 5px; background: transparent; }}
        QCheckBox::indicator:hover {{ border-color: {p['accent']}; }}
        QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; image: url("{check}"); }}
        QCheckBox::indicator:disabled {{ border-color: {p['line']}; }}
        QLabel#note {{ color: {p['faint']}; font-size: 11px; }}
        QLabel#formHeading {{ color: {p['faint']}; font-size: 10px; font-weight: 700; letter-spacing: 1.4px; }}
        QGroupBox {{ border: 1px solid {p['line_soft']}; border-radius: {rk}px; margin-top: 14px; padding-top: 12px; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {p['muted']}; }}

        /* ---------- diagnostics page ---------- */
        QLabel#pageTitle {{ font-family: {DISPLAY_FONT}; font-size: 26px; font-weight: 600; }}
        QLabel#pageSubtitle {{ color: {p['muted']}; font-size: 12px; }}
        QLabel#diagnosticsStatus {{ color: {p['faint']}; background: {p['surface']}; border: 1px solid {p['line_soft']};
                                    border-radius: 13px; padding: 5px 12px; font-size: 10px; font-weight: 700; letter-spacing: 1.4px; }}
        QLabel#diagnosticsStatus[tone="live"] {{ color: {p['accent']}; background: {p['accent_soft']}; border-color: {p['accent_edge']}; }}
        QFrame#metricCard {{ background: transparent; border: none; }}
        QLabel#metricName {{ color: {p['faint']}; font-size: 10px; font-weight: 700; letter-spacing: 1.4px; }}
        QLabel#metricValue {{ font-family: {DISPLAY_FONT}; font-size: 24px; font-weight: 500; }}
        QLabel#metricCaption {{ color: {p['faint']}; font-size: 11px; }}
        QLabel#currentGestureValue {{ font-family: {DISPLAY_FONT}; font-size: 30px; font-weight: 600; color: {p['accent']}; }}

        /* ---------- help & onboarding ---------- */
        QDialog#helpDialog, QDialog#onboarding {{ background: {p['bg']}; }}
        QLabel#helpTitle, QLabel#onboardingTitle {{ font-family: {DISPLAY_FONT}; font-size: 26px; font-weight: 600; }}
        QLabel#helpSubtitle, QLabel#helpCardBody, QLabel#onboardingCopy {{ color: {p['muted']}; font-size: 13px; }}
        QFrame#helpCard {{ background: {p['surface']}; border: 1px solid {p['line_soft']}; border-radius: {rk}px; }}
        QLabel#helpCardTitle {{ font-family: {DISPLAY_FONT}; font-size: 14px; font-weight: 600; }}
        QLabel#eyebrow {{ color: {p['accent']}; font-size: 10px; font-weight: 700; letter-spacing: 1.8px; }}
        QLabel#onboardingHero {{ font-family: {DISPLAY_FONT}; font-size: 42px; font-weight: 600; letter-spacing: 0.2px; }}
        QLabel#note[tone="error"] {{ color: {p['error']}; }}
        QLabel#note[tone="live"], QLabel#onboardingCopy[tone="live"] {{ color: {p['accent']}; }}

        /* ---------- chrome ---------- */
        QMenu {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['line']}; border-radius: {rk}px; padding: 6px; }}
        QMenu::item {{ padding: 8px 28px 8px 12px; border-radius: 8px; background: transparent; }}
        QMenu::item:selected {{ background: {p['accent_soft']}; color: {p['text']}; }}
        QMenu::separator {{ height: 1px; background: {p['line_soft']}; margin: 6px 8px; }}
        QStatusBar {{ background: {p['bg']}; color: {p['faint']}; font-size: 11px; border-top: 1px solid {p['line_soft']}; }}
        QStatusBar::item {{ border: none; }}
        QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
        QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
        QScrollBar::handle {{ background: {p['line']}; border-radius: 4px; min-height: 32px; min-width: 32px; }}
        QScrollBar::handle:hover {{ background: {p['faint']}; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
    """
