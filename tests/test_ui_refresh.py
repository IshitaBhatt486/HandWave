"""Green theme, mirrored capture, Configure Gestures, diagnostics charts and header logo."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import QApplication

from handwave.config.settings_manager import AppSettings
from handwave.ui.charts import TimeSeriesChart, nice_ceiling
from handwave.ui.diagnostics_page import DiagnosticsPage
from handwave.ui.settings_dialog import SettingsDialog
from handwave.ui.theme import ElevatedCard, PALETTES, fonts_dir, load_fonts, stylesheet
from handwave.vision.camera_manager import mirror


def test_frames_are_mirrored_into_the_users_point_of_view():
    frame = np.zeros((2, 3, 3), dtype=np.uint8)
    frame[:, 0] = 255  # bright column on the camera's left = the user's right
    flipped = mirror(frame)
    assert flipped[:, 2].min() == 255 and flipped[:, 0].max() == 0


def test_both_themes_are_green_and_build_valid_stylesheets():
    for mode, colors in PALETTES.items():
        accent = QColor(colors["accent"])
        assert accent.green() > accent.red() and accent.green() > accent.blue(), mode
        css = stylesheet(mode)
        assert colors["accent"] in css and "border-radius" in css and "qlineargradient" in css


def test_bundled_display_font_loads(qapp):
    assert any(fonts_dir().glob("Poppins-*.ttf")) and (fonts_dir() / "OFL.txt").exists()
    assert load_fonts()
    from PyQt6.QtGui import QFontDatabase
    assert "Poppins" in QFontDatabase.families()


def test_elevated_card_paints_in_both_themes(qtbot):
    card = ElevatedCard()
    qtbot.addWidget(card)
    card.resize(200, 120)
    for mode in ("light", "dark"):
        ElevatedCard.set_theme(mode)
        image = card.grab().toImage()
        centre = image.pixelColor(100, 60)
        assert centre == QColor(PALETTES[mode]["surface"])


def test_nice_axis_maximum():
    assert nice_ceiling(0) == 1.0
    assert nice_ceiling(23) == 25
    assert nice_ceiling(31) == 50
    assert nice_ceiling(180) == 200


def test_chart_keeps_only_the_last_window_and_paints(qtbot):
    clock = SimpleNamespace(now=0.0)
    chart = TimeSeriesChart(unit="ms", window_seconds=10, floor_max=50, clock=lambda: clock.now)
    qtbot.addWidget(chart)
    chart.resize(300, 140)
    chart.grab()  # empty state paints
    for second in range(15):
        clock.now = float(second)
        chart.append(10 + second)
    assert chart.values[0] == 14 and chart.values[-1] == 24  # older than 10 s dropped
    assert chart.y_max() == 50
    chart._hover_x = 200.0
    assert not chart.grab().isNull()  # line, marker and hover tooltip paint


def test_diagnostics_page_feeds_its_charts(qtbot):
    page = DiagnosticsPage()
    qtbot.addWidget(page)
    metrics = SimpleNamespace(camera_fps=30.0, recognition_fps=29.5, latency_ms=41.7,
                              cpu_percent=12.0, memory_mb=180.0, active_threads=3)
    page.update_metrics(metrics)
    page.update_metrics(metrics)
    assert page._values["latency"].text() == "41.7 ms"
    assert page.charts["latency"].values == [41.7, 41.7]
    assert set(page.charts) == {"recognition_fps", "latency", "cpu", "memory"}
    page.set_theme("light")


def test_configure_gestures_tab_offers_practice(qtbot):
    practised = []
    dialog = SettingsDialog(AppSettings(), practice=lambda gestures: practised.append(gestures),
                            initial_tab=SettingsDialog.GESTURES_TAB)
    qtbot.addWidget(dialog)
    assert dialog.tabs.currentIndex() == dialog.gestures_tab_index
    assert dialog.tabs.tabText(dialog.gestures_tab_index) == "Configure Gestures"
    dialog.practice_all_button.click()
    dialog.practice_buttons["Hand Swipe Up"].click()
    assert practised == [None, ["Hand Swipe Up"]]
    assert "Pointing" not in dialog.practice_buttons  # never emitted on its own, nothing to practise


def test_practice_is_disabled_without_a_camera_owner(qtbot):
    dialog = SettingsDialog(AppSettings())
    qtbot.addWidget(dialog)
    assert not dialog.practice_all_button.isEnabled()


def test_dashboard_has_logo_and_configure_gestures(qtbot, tmp_path, monkeypatch):
    from PyQt6.QtCore import QSettings

    from handwave.config.settings_manager import SettingsManager
    from handwave.ui.main_window import MainWindow
    from tests.test_auto_pause import FakeCamera, FakeClap

    previous = QApplication.windowIcon()
    logo = QPixmap(48, 48)
    logo.fill(QColor("#3ddc84"))
    QApplication.setWindowIcon(QIcon(logo))
    try:
        onboarding = QSettings(str(tmp_path / "o.ini"), QSettings.Format.IniFormat)
        window = MainWindow(camera_manager=FakeCamera(), clap_detector=FakeClap(),
                            settings_manager=SettingsManager(tmp_path / "s.json"), onboarding_settings=onboarding)
        qtbot.addWidget(window)
        assert window.logo.pixmap() is not None and not window.logo.pixmap().isNull()
        window.open_settings = MagicMock()
        window.configure_gestures_button.click()
        window.open_settings.assert_called_once_with(SettingsDialog.GESTURES_TAB)
        assert window.configure_gestures_action.text() == "Configure gestures…"
        window.exit_application()
    finally:
        QApplication.setWindowIcon(previous)
