from pathlib import Path

from PySide6.QtWidgets import QApplication

from image_generation import get_font_charset, get_font_ids
from main import (
    ImageWorker,
    MainWindow,
    UnsupportedCharHighlighter,
    pick_style,
)


def test_pick_style_selects_native_style_when_available():
    assert (
        pick_style("Windows", "11", ["windows11", "windowsvista", "Fusion"])
        == "windows11"
    )
    assert pick_style("Darwin", "24", ["macOS", "Fusion"]) == "macOS"
    assert pick_style("Linux", "6", ["windows11", "Fusion"]) == "Fusion"
    assert pick_style("Windows", "10", ["windowsvista", "Fusion"]) == "Fusion"
    assert pick_style("Haiku", "1", []) == "Fusion"


def test_pick_style_falls_back_when_native_style_missing():
    assert pick_style("Windows", "11", ["Fusion"]) == "Fusion"
    assert pick_style("Darwin", "24", ["Windows", "Fusion"]) == "Fusion"


def test_pick_style_matches_names_case_insensitively():
    assert pick_style("Darwin", "24", ["MacOS"]) == "MacOS"
    assert pick_style("Windows", "11", ["WINDOWS11"]) == "WINDOWS11"


def test_every_font_supports_multiline_input():
    for font in get_font_ids():
        assert "\n" in get_font_charset(font), f"Font {font} cannot break lines"


def test_main_window_smoke(qapp, tmp_path, monkeypatch):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    monkeypatch.setattr("main.ImageWorker.process", lambda self, params: None)
    window = MainWindow()
    try:
        assert window.save_path == window.default_save_path
        assert window.default_save_path.is_absolute()
        window.save_path = tmp_path / "saves"
        assert window.default_save_path.is_absolute()
        assert not window.generate_btn.isEnabled()
        assert not window.advanced_btn.isEnabled()
        assert window.preview_label.margin() > 0
        assert window.zoom_label.width() >= 40
        window._last_preview = ("stale", 1)
        window._set_preview_error("boom")
        assert window._last_preview is None
        assert all(action.isCheckable() for action in window._theme_actions.values())
        window._apply_theme("Dark")
        assert window._theme_actions["Dark"].isChecked()
        assert window._theme_actions["Light"].isChecked() is False
        window.text_input.setPlainText("Hi")
        window.generate_image()
        assert window._title_status == "Generating..."
        assert "Generating" in window.windowTitle()
        window._clear_title_status()
        assert "Generating" in window.windowTitle()  # run still active
        window._generating = False
        window._clear_title_status()
        assert "2 characters" in window.windowTitle()
    finally:
        window.close()


def test_color_swatch_palette_is_sampled_from_sprites(qapp):
    palettes = {}
    for color in ("Blue", "Orange", "Gold", "Yellow"):
        palette = MainWindow._sample_color_palette(color)
        assert 1 <= len(palette) <= 6
        assert all(len(rgb) == 3 and all(0 <= v <= 255 for v in rgb) for rgb in palette)
        palettes[color] = palette
    assert (32, 32, 32) in palettes["Blue"]
    assert palettes["Blue"] != palettes["Orange"]


def test_highlighter_uses_theme_error_color(qapp):
    from PySide6.QtGui import QPalette, QTextDocument

    document = QTextDocument()
    highlighter = UnsupportedCharHighlighter(document, font_id=1)
    highlighter.update_theme(QApplication.palette())
    expected = QApplication.palette().color(QPalette.ColorRole.BrightText)
    assert highlighter._format.underlineColor() == expected


def test_open_externally_missing_path_returns_false(tmp_path):
    assert MainWindow._open_externally(tmp_path / "gone.png") is False


def test_open_externally_reports_desktop_services_result(qapp, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "main.QDesktopServices.openUrl", lambda url: calls.append(url) or True
    )
    target = tmp_path / "img.png"
    target.write_bytes(b"png")
    assert MainWindow._open_externally(target) is True
    assert len(calls) == 1
    assert calls[0].toLocalFile().replace("\\", "/").endswith("img.png")


def test_open_externally_propagates_failure(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr("main.QDesktopServices.openUrl", lambda url: False)
    target = tmp_path / "img.png"
    target.write_bytes(b"png")
    assert MainWindow._open_externally(target) is False


def test_worker_preview_emits_rendered_image(qapp):
    worker = ImageWorker()
    results = []
    worker.preview_ready.connect(results.append)
    worker.process_preview({"text": "Hi", "font": 1, "color": "Blue"})
    assert len(results) == 1
    assert results[0].getbbox() is not None


def test_worker_preview_emits_failure_for_unsupported_character(qapp):
    worker = ImageWorker()
    failures = []
    worker.preview_failed.connect(
        lambda message, reveal: failures.append((message, reveal))
    )
    worker.process_preview({"text": "@", "font": 1, "color": "Blue", "scale": 1})
    assert len(failures) == 1
    message, reveal = failures[0]
    assert "not available" in message
    assert reveal is True


def test_worker_preview_rejects_oversized_text_before_rendering(qapp):
    worker = ImageWorker()
    failures = []
    ready = []
    worker.preview_failed.connect(
        lambda message, reveal: failures.append((message, reveal))
    )
    worker.preview_ready.connect(lambda image, scale: ready.append(image))
    worker.process_preview({"text": "a" * 5000, "font": 1, "color": "Blue", "scale": 1})
    assert ready == []
    assert len(failures) == 1
    message, reveal = failures[0]
    assert "too large" in message
    assert reveal is False


def test_generate_ignores_requests_while_generating(qapp, tmp_path, monkeypatch):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    monkeypatch.setattr("main.ImageWorker.process", lambda self, params: None)
    window = MainWindow()
    try:
        window.save_path = tmp_path / "saves"
        window.text_input.setPlainText("Hi")
        window.generate_image()
        assert window._generating is True
        assert not window.generate_btn.isEnabled()
        assert not window.advanced_btn.isEnabled()
        window.text_input.setPlainText("More")
        window.update_generate_button_state()
        assert not window.generate_btn.isEnabled()
        window.generate_image()
        assert window._title_status == "Generating..."
        window._generating = False
        window.update_generate_button_state()
        assert window.generate_btn.isEnabled()
    finally:
        window.close()


def test_expanding_output_settings_never_overlaps_sections(qapp, tmp_path, monkeypatch):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    window = MainWindow()
    try:
        window.show()
        window.resize(480, 360)
        window.output_group.setChecked(True)
        qapp.processEvents()

        assert window.height() >= window.minimumSizeHint().height() - 1
        assert window.preview_group.rect().contains(window.preview_scroll.geometry()), (
            "preview scroll escapes its group when output settings expand"
        )
        assert (
            window.output_group.geometry().top()
            >= window.preview_group.geometry().bottom()
        ), "output settings overlap the preview section"
        assert (
            window.generate_btn.mapTo(window, window.generate_btn.rect().center()).y()
            < window.height()
        ), "action buttons pushed outside the window"
    finally:
        window.close()


def test_unsupported_hint_stays_single_line_and_elides(qapp, tmp_path, monkeypatch):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    window = MainWindow()
    try:
        window.font_select.setCurrentIndex(0)
        long_text = "é" * 400
        window.text_input.setPlainText(long_text)
        window.update_generate_button_state()
        window._update_unsupported_hint(long_text)
        from PySide6.QtCore import Qt as QtEnum

        assert window.unsupported_hint.alignment() == QtEnum.AlignmentFlag.AlignCenter
        metrics_height = window.fontMetrics().height() + 2
        assert window.unsupported_hint.height() == metrics_height
        assert "not supported by this font" in window.unsupported_hint.toolTip()
        window.resize(900, window.height())
        assert window.unsupported_hint.height() == metrics_height
    finally:
        window.close()


def test_missing_plugin_message_diagnoses_frozen_installs(tmp_path):
    from main import missing_plugin_message

    assert missing_plugin_message(False, tmp_path) is None

    message = missing_plugin_message(True, tmp_path)
    assert message is not None
    assert "incomplete" in message
    assert str(tmp_path) in message

    platforms = tmp_path / "PySide6" / "plugins" / "platforms"
    platforms.mkdir(parents=True)
    (platforms / "qwindows.dll").write_bytes(b"x")
    assert missing_plugin_message(True, tmp_path) is None


def test_missing_plugin_message_accepts_qt_subdir_layout(tmp_path):
    from main import missing_plugin_message

    platforms = tmp_path / "PySide6" / "Qt" / "plugins" / "platforms"
    platforms.mkdir(parents=True)
    (platforms / "libqxcb.so").write_bytes(b"x")
    assert missing_plugin_message(True, tmp_path) is None


def test_theme_follows_live_system_change(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt

    import ui_common
    from ui_common import Config

    cfg = Config(tmp_path / "config.toml")
    cfg.set("skip_location_prompt", True)
    monkeypatch.setattr(ui_common, "config", cfg)
    window = MainWindow()  # no saved theme: follows the system

    try:
        window._apply_theme("Dark")
        assert ui_common.load_config("theme") == "Dark"
        QApplication.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Light)
        assert QApplication.palette() == ui_common.dark_mode()

        monkeypatch.setattr(ui_common, "config", Config(tmp_path / "fresh.toml"))
        QApplication.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Light)
        assert QApplication.palette() == ui_common.light_mode()
    finally:
        window.close()


def test_close_without_follower_never_warns(qapp, tmp_path, monkeypatch, capsys):
    import ui_common
    from ui_common import Config

    cfg = Config(tmp_path / "config.toml")
    cfg.set("skip_location_prompt", True)
    cfg.set("theme", "Dark")
    monkeypatch.setattr(ui_common, "config", cfg)
    window = MainWindow()
    window.close()
    assert "Failed to disconnect" not in capsys.readouterr().err


def test_close_with_follower_disconnects_cleanly(qapp, tmp_path, monkeypatch, capsys):
    from PySide6.QtCore import Qt

    import ui_common
    from ui_common import Config

    cfg = Config(tmp_path / "config.toml")
    cfg.set("skip_location_prompt", True)
    monkeypatch.setattr(ui_common, "config", cfg)
    window = MainWindow()
    window.show()
    qapp.processEvents()
    window.close()
    assert "Failed to disconnect" not in capsys.readouterr().err
    QApplication.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
    assert QApplication.palette() == ui_common.light_mode()


def test_save_prompt_moves_to_first_generation(qapp, tmp_path, monkeypatch):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.ImageWorker.process", lambda self, params: None)
    config_path = tmp_path / "config.toml"
    config_path.write_text("skip_location_prompt = true\n", encoding="utf-8")
    monkeypatch.setattr(ui_common, "config", Config(config_path))

    window = MainWindow()
    try:
        window.text_input.setPlainText("Hi")
        asked = []
        monkeypatch.setattr(window, "_ask_save_location", lambda: asked.append(1) or (False, False))
        window.generate_image()
        assert asked == []
    finally:
        window._generating = False
        window.close()

    config_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(ui_common, "config", Config(config_path))
    window = MainWindow()
    try:
        window.text_input.setPlainText("Hi")
        asked = []
        monkeypatch.setattr(window, "_ask_save_location", lambda: asked.append(1) or (False, False))
        window.generate_image()
        assert asked == [1]
    finally:
        window._generating = False
        window.close()


def test_default_marker_ignores_path_casing(qapp, tmp_path, monkeypatch):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    window = MainWindow()
    try:
        window.save_path = Path(str(window.default_save_path).upper())
        window.update_save_location_display()
        assert "(default)" in window.save_location_label.text()
    finally:
        window.close()


def test_clean_text_normalizes_carriage_returns(qapp, tmp_path, monkeypatch):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    window = MainWindow()
    try:
        monkeypatch.setattr(
            window.text_input,
            "toPlainText",
            lambda: "HI\r\nYO\rK",
        )
        font, text, skipped = window._clean_text()
        assert font == 1
        assert skipped == []
        assert text == "HI\nYO\nK"
    finally:
        window.close()


def test_main_window_and_app_carry_the_icon(qapp, tmp_path, monkeypatch):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    window = MainWindow()
    try:
        assert not window.windowIcon().isNull()
    finally:
        window.close()


def test_window_title_shows_font_and_color(qapp, monkeypatch, tmp_path):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    monkeypatch.setattr("main.ImageWorker.process", lambda self, params: None)
    window = MainWindow()
    try:
        window.text_input.setPlainText("HI")
        assert "Font 1 Blue" in window.windowTitle()
        window.color_select.setCurrentText("Orange")
        assert "Font 1 Orange" in window.windowTitle()
        window.font_select.setCurrentText("2")
        assert "Font 2" in window.windowTitle()
        assert "2 characters" in window.windowTitle()
    finally:
        window.close()


def test_output_size_updates_preview_immediately(qapp, monkeypatch, tmp_path):
    from PIL import Image as PILImage

    import ui_common
    from ui_common import Config

    monkeypatch.setattr("main.load_config", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    monkeypatch.setattr("main.ImageWorker.process", lambda self, params: None)
    monkeypatch.setattr(
        "main.ImageWorker.process_preview", lambda self, params: None
    )
    window = MainWindow()
    try:
        window.text_input.setPlainText("HI")
        window._display_preview_image(PILImage.new("RGBA", (56, 32)))
        assert "56 x 32" in window.dimensions_label.text()
        before = window.preview_label.size().width()
        window.scale_select.setCurrentIndex(3)
        assert "224 x 128" in window.dimensions_label.text()
        assert window.preview_label.size().width() > before
        window.scale_select.setCurrentIndex(0)
        assert "56 x 32" in window.dimensions_label.text()
    finally:
        window.close()


def test_worker_process_saves_scaled_png_and_reports_dimensions(qapp, tmp_path):
    import time
    from pathlib import Path

    from PIL import Image

    from image_generation import generate_image, get_font_paths

    scale = 2
    reference, base_width, base_height = generate_image(
        "Hi",
        "reference.png",
        get_font_paths(1, "Blue"),
        None,
        compress_level=0,
        return_image=True,
        scale=1,
    )
    expected_width = base_width * scale
    expected_height = base_height * scale
    worker = ImageWorker()
    finished = []
    failed = []
    worker.finished.connect(
        lambda path, width, height, start: finished.append(
            (path, width, height, start)
        )
    )
    worker.failed.connect(lambda message, reveal: failed.append((message, reveal)))
    worker.process(
        {
            "text": "Hi",
            "font": 1,
            "color": "Blue",
            "save_path": str(tmp_path),
            "compress_level": 0,
            "scale": scale,
        }
    )
    assert failed == []
    assert len(finished) == 1
    path, width, height, start = finished[0]
    assert (width, height) == (expected_width, expected_height)
    assert Path(path).parent == tmp_path
    assert Path(path).is_file()
    assert start <= time.time()
    expected_pixels = reference.resize(
        (expected_width, expected_height), Image.Resampling.NEAREST
    ).tobytes()
    with Image.open(path) as saved:
        assert saved.size == (expected_width, expected_height)
        assert saved.convert("RGBA").tobytes() == expected_pixels


def test_worker_process_failure_reports_missing_asset(qapp, tmp_path):
    worker = ImageWorker()
    failed = []
    worker.failed.connect(lambda message, reveal: failed.append((message, reveal)))
    worker.process(
        {
            "text": "@",
            "font": 1,
            "color": "Blue",
            "save_path": str(tmp_path),
            "compress_level": 0,
            "scale": 1,
        }
    )
    assert len(failed) == 1
    message, reveal = failed[0]
    assert "not available" in message
    assert reveal is True


def test_worker_process_failure_reports_unavailable_save_folder(qapp, tmp_path):
    worker = ImageWorker()
    failed = []
    finished = []
    worker.finished.connect(lambda *args: finished.append(args))
    worker.failed.connect(lambda message, reveal: failed.append((message, reveal)))
    missing = tmp_path / "missing"
    worker.process(
        {
            "text": "Hi",
            "font": 1,
            "color": "Blue",
            "save_path": str(missing),
            "compress_level": 0,
            "scale": 1,
        }
    )
    assert finished == []
    assert len(failed) == 1
    message, reveal = failed[0]
    assert "save folder does not exist" in message
    assert reveal is False


def test_preview_queue_drops_stale_result_and_emits_latest(
    qapp, tmp_path, monkeypatch
):
    from PIL import Image

    import ui_common
    from ui_common import Config

    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    window = MainWindow()
    try:
        window._thread.quit()
        window._thread.wait()
        emitted = []
        window.trigger_preview.connect(lambda params: emitted.append(params))
        first = {"text": "First", "font": 1, "color": "Blue"}
        latest = {"text": "Latest", "font": 1, "color": "Blue"}
        window._request_preview(first)
        assert emitted == [first]
        assert window._preview_pending
        window._request_preview(latest)
        assert emitted == [first]
        assert window._preview_queued is latest

        stale = Image.new("RGBA", (2, 2), (255, 0, 0, 255))
        window._on_preview_ready(stale)
        assert emitted == [first, latest]
        assert window._preview_pending
        assert window._last_preview is None

        fresh = Image.new("RGBA", (3, 3), (0, 0, 255, 255))
        window._on_preview_ready(fresh)
        assert not window._preview_pending
        assert window._last_preview is fresh
    finally:
        window.close()


def test_generation_failed_resets_ui_and_reveals_supported_button(
    qapp, tmp_path, monkeypatch
):
    import ui_common
    from ui_common import Config

    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    errors = []
    monkeypatch.setattr(
        "main.QMessageBox.critical",
        lambda *args: errors.append(args),
    )
    window = MainWindow()
    try:
        window.text_input.setPlainText("Hi")
        window._generating = True
        window.generate_btn.setText("Generating...")
        window._title_status = "Generating..."
        window.on_generation_failed("Missing asset", True)
        assert not window._generating
        assert window.generate_btn.text() == "Generate Image"
        assert window.generate_btn.isEnabled()
        assert "Generating" not in window.windowTitle()
        assert errors and "Missing asset" in errors[0][2]
        assert "Some characters are missing" in window.supported_btn.text()
    finally:
        window.close()


def test_generation_finished_resets_ui_and_marks_saved(
    qapp, tmp_path, monkeypatch
):
    import time

    from PIL import Image

    import ui_common
    from ui_common import Config

    monkeypatch.setattr(ui_common, "config", Config(tmp_path / "config.toml"))
    monkeypatch.setattr("main.QMessageBox.exec", lambda self: 0)
    monkeypatch.setattr("main.QMessageBox.clickedButton", lambda self: None)
    window = MainWindow()
    try:
        window.text_input.setPlainText("Hi")
        window._generating = True
        window.generate_btn.setText("Generating...")
        window._title_status = "Generating..."
        saved = tmp_path / "saved.png"
        Image.new("RGBA", (6, 4), (255, 0, 0, 255)).save(saved)
        window.on_generation_finished(str(saved), 6, 4, time.time() - 0.1)
        assert not window._generating
        assert window.generate_btn.text() == "Generate Image"
        assert window.generate_btn.isEnabled()
        assert window._title_status == "Image saved"
        assert "Image saved" in window.windowTitle()
    finally:
        window.close()
