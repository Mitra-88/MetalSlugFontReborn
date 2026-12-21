import os
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

from PIL import Image
from PySide6.QtTest import QTest

import main as main_module
import ui_common
from main import MainWindow
from ui_common import Config


def test_generation_runs_on_worker_thread_and_completes_on_gui_thread(
    qapp, tmp_path, monkeypatch
):
    cfg = Config(tmp_path / "config.toml")
    cfg.set("skip_location_prompt", True)
    monkeypatch.setattr(ui_common, "config", cfg)
    main_thread = threading.get_ident()
    worker_calls = []
    gui_calls = []

    def fake_exec(_self):
        gui_calls.append(threading.get_ident())
        return 0

    monkeypatch.setattr("main.QMessageBox.exec", fake_exec)
    monkeypatch.setattr("main.QMessageBox.clickedButton", lambda self: None)
    original_generate = main_module.generate_image

    def spy_generate(*args, **kwargs):
        if kwargs.get("return_image") is False:
            worker_calls.append(threading.get_ident())
        return original_generate(*args, **kwargs)

    monkeypatch.setattr(main_module, "generate_image", spy_generate)

    window = MainWindow()
    try:
        window.save_path = tmp_path
        window.text_input.setPlainText("Hi")
        window.preview_timer.stop()
        assert window._worker.thread() is window._thread
        assert window._thread.isRunning()
        window.generate_image()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (
            window._generating or not worker_calls or not gui_calls
        ):
            QTest.qWait(10)

        assert worker_calls and gui_calls
        assert worker_calls[0] != main_thread
        assert gui_calls[0] == main_thread
        assert not window._generating
        pngs = list(tmp_path.glob("*.png"))
        assert len(pngs) == 1
        with Image.open(pngs[0]) as saved:
            assert saved.width > 0 and saved.height > 0
            assert saved.convert("RGBA").getbbox() is not None
    finally:
        window.close()
        qapp.processEvents()
    assert not window._thread.isRunning()


def test_close_during_active_generation_waits_for_worker(tmp_path):
    script = textwrap.dedent(
        """
        import atexit
        import faulthandler
        import os
        import sys
        import threading
        import time
        from pathlib import Path

        faulthandler.dump_traceback_later(20, exit=True)
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        repo = Path.cwd()
        sys.path[:0] = [
            str(repo / "Src"),
            str(repo / "Tools"),
            str(repo / "Tools" / "palette-changer"),
        ]
        from PIL import Image
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        import main as main_module
        import ui_common
        from ui_common import Config

        base = Path(sys.argv[1])
        config = Config(base / "config.toml")
        config.set("skip_location_prompt", True)
        config.set("skip_theme_prompt", True)
        ui_common.config = config
        QMessageBox.exec = lambda self: 0
        QMessageBox.clickedButton = lambda self: None

        window = main_module.MainWindow()
        window.save_path = base
        real_generate = main_module.generate_image
        entered = threading.Event()
        release = threading.Event()
        import atexit

        def cleanup():
            release.set()
            if window._thread.isRunning():
                window._closed = True
                window._generating = False
                window._preview_pending = False
                window._close_pending = False
                window._thread.quit()
                window._thread.wait(3000)

        atexit.register(cleanup)

        def slow_generate(*args, **kwargs):
            entered.set()
            if not release.wait(10):
                raise RuntimeError("worker was not released")
            return real_generate(*args, **kwargs)

        main_module.generate_image = slow_generate
        window.show()
        window.preview_timer.stop()
        QTest.qWait(50)
        window.text_input.setPlainText("Hi")
        window.preview_timer.stop()
        window.generate_image()
        deadline = time.monotonic() + 5
        while not entered.is_set() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert entered.is_set(), "generation never entered slow worker"

        window.close()
        assert window._close_pending is True, "close was not deferred"
        assert window.isVisible(), "window closed while worker active"
        assert window._thread.isRunning(), "worker thread stopped early"

        deadline = time.monotonic() + 3.4
        while time.monotonic() < deadline:
            window.close()
            QTest.qWait(20)
            assert window._close_pending is True
            assert window.isVisible()
            assert window._thread.isRunning()

        release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (
            window._close_pending
            or window._thread.isRunning()
            or window.isVisible()
        ):
            QTest.qWait(10)
        assert not window._close_pending, "close remained pending"
        assert not window._thread.isRunning(), "worker thread did not exit"
        assert not window.isVisible(), "window did not close after worker finished"
        pngs = sorted(base.glob("*.png"))
        assert len(pngs) == 1, f"expected one PNG, found {pngs}"
        with Image.open(pngs[0]) as saved:
            assert saved.width > 0 and saved.height > 0
            assert saved.convert("RGBA").getbbox() is not None
        print("OK", pngs[0], flush=True)
        """
    )
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    repo = Path(__file__).resolve().parents[1]
    proc = None
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(tmp_path)],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AssertionError(
            f"child timed out after {exc.timeout}s\nstdout:\n{exc.stdout}\nstderr:\n{exc.stderr}"
        ) from exc
    assert proc.returncode == 0, (
        f"child exited {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    assert "OK" in proc.stdout
    pngs = sorted(tmp_path.glob("*.png"))
    assert len(pngs) == 1
    with Image.open(pngs[0]) as saved:
        assert saved.width > 0 and saved.height > 0
        assert saved.convert("RGBA").getbbox() is not None


def test_close_while_generation_queued_preserves_accepted_work(tmp_path):
    script = textwrap.dedent(
        """
        import atexit
        import faulthandler
        import os
        import sys
        import threading
        import time
        from pathlib import Path

        faulthandler.dump_traceback_later(20, exit=True)
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        repo = Path.cwd()
        sys.path[:0] = [
            str(repo / "Src"),
            str(repo / "Tools"),
            str(repo / "Tools" / "palette-changer"),
        ]
        from PIL import Image
        from PySide6.QtCore import QMetaObject, QObject, Qt, Slot
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        import main as main_module
        import ui_common
        from ui_common import Config

        base = Path(sys.argv[1])
        config = Config(base / "config.toml")
        config.set("skip_location_prompt", True)
        config.set("skip_theme_prompt", True)
        ui_common.config = config
        QMessageBox.exec = lambda self: 0
        QMessageBox.clickedButton = lambda self: None

        entered = threading.Event()
        release = threading.Event()

        class Gate(QObject):
            @Slot()
            def block(self):
                entered.set()
                if not release.wait(10):
                    raise RuntimeError("gate was not released")

        window = main_module.MainWindow()
        window.save_path = base
        window.preview_timer.stop()
        import atexit

        def cleanup():
            release.set()
            if window._thread.isRunning():
                window._closed = True
                window._generating = False
                window._preview_pending = False
                window._close_pending = False
                window._thread.quit()
                window._thread.wait(3000)

        atexit.register(cleanup)
        gate = Gate()
        gate.moveToThread(window._thread)
        window.show()
        window.preview_timer.stop()
        QMetaObject.invokeMethod(gate, "block", Qt.ConnectionType.QueuedConnection)
        deadline = time.monotonic() + 5
        while not entered.is_set() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert entered.is_set(), "worker gate never started"

        real_generate = main_module.generate_image
        generation_started = threading.Event()

        def spy_generate(*args, **kwargs):
            if kwargs.get("return_image") is False:
                generation_started.set()
            return real_generate(*args, **kwargs)

        main_module.generate_image = spy_generate
        window.text_input.setPlainText("Hi")
        window.preview_timer.stop()
        window.generate_image()
        assert window._generating is True
        assert not generation_started.is_set(), "generation ran before close"

        window.close()
        assert window._close_pending is True, "queued generation close not deferred"
        assert window.isVisible(), "window closed before queued generation ran"
        assert window._thread.isRunning(), "worker thread stopped too early"
        assert not generation_started.is_set(), "generation started during close"

        release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (
            window._close_pending
            or window._thread.isRunning()
            or window.isVisible()
        ):
            QTest.qWait(10)
        assert not window._close_pending, "close remained pending"
        assert not window._thread.isRunning(), "worker thread did not exit"
        assert not window.isVisible(), "window did not close after generation"
        assert not window._generating
        pngs = sorted(base.glob("*.png"))
        assert len(pngs) == 1, f"expected one PNG, found {pngs}"
        with Image.open(pngs[0]) as saved:
            assert saved.width > 0 and saved.height > 0
            assert saved.convert("RGBA").getbbox() is not None
        print("OK", pngs[0], flush=True)
        """
    )
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    repo = Path(__file__).resolve().parents[1]
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(tmp_path)],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AssertionError(
            f"child timed out after {exc.timeout}s\nstdout:\n{exc.stdout}\nstderr:\n{exc.stderr}"
        ) from exc
    assert proc.returncode == 0, (
        f"child exited {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    assert "OK" in proc.stdout
    pngs = sorted(tmp_path.glob("*.png"))
    assert len(pngs) == 1
    with Image.open(pngs[0]) as saved:
        assert saved.width > 0 and saved.height > 0
        assert saved.convert("RGBA").getbbox() is not None


def test_close_while_generation_queued_waits_for_worker_cleanup(tmp_path):
    script = textwrap.dedent(
        """
        import atexit
        import faulthandler
        import os
        import sys
        import threading
        import time
        from pathlib import Path

        faulthandler.dump_traceback_later(20, exit=True)
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        repo = Path.cwd()
        sys.path[:0] = [
            str(repo / "Src"),
            str(repo / "Tools"),
            str(repo / "Tools" / "palette-changer"),
        ]
        from PIL import Image
        from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, Qt, Slot
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        import main as main_module
        import ui_common
        from ui_common import Config

        base = Path(sys.argv[1])
        config = Config(base / "config.toml")
        config.set("skip_location_prompt", True)
        config.set("skip_theme_prompt", True)
        ui_common.config = config
        QMessageBox.exec = lambda self: 0
        QMessageBox.clickedButton = lambda self: None

        entered = threading.Event()
        release = threading.Event()

        class Gate(QObject):
            @Slot()
            def block(self):
                entered.set()
                if not release.wait(10):
                    raise RuntimeError("gate was not released")

        window = main_module.MainWindow()
        window.save_path = base
        window.preview_timer.stop()

        cleanup_entered = threading.Event()
        allow_cleanup = threading.Event()
        cleanup_done = threading.Event()
        cleanup_done_at = []
        cleanup_threads = []

        def block_finished_cleanup():
            cleanup_threads.append(threading.get_ident())
            cleanup_entered.set()
            if not allow_cleanup.wait(10):
                raise RuntimeError("finished cleanup gate was not released")
            cleanup_done_at.append(time.monotonic())
            cleanup_done.set()

        window._thread.finished.connect(
            block_finished_cleanup, Qt.ConnectionType.DirectConnection
        )
        close_times = []
        real_close = window.close

        def tracked_close():
            before = window.isVisible()
            result = real_close()
            if before and not window.isVisible():
                close_times.append(time.monotonic())
            return result

        window.close = tracked_close

        def cleanup():
            release.set()
            allow_cleanup.set()
            window._closed = True
            window._generating = False
            window._preview_pending = False
            window._close_pending = False
            window._thread.quit()
            window._thread.wait(3000)

        atexit.register(cleanup)

        gate = Gate()
        gate.moveToThread(window._thread)
        window.show()
        window.preview_timer.stop()
        QMetaObject.invokeMethod(gate, "block", Qt.ConnectionType.QueuedConnection)
        deadline = time.monotonic() + 5
        while not entered.is_set() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert entered.is_set(), "worker gate never started"

        real_generate = main_module.generate_image
        generation_started = threading.Event()

        def spy_generate(*args, **kwargs):
            if kwargs.get("return_image") is False:
                generation_started.set()
            return real_generate(*args, **kwargs)

        main_module.generate_image = spy_generate
        window.text_input.setPlainText("Hi")
        window.preview_timer.stop()
        window.generate_image()
        assert window._generating is True
        assert not generation_started.is_set(), "generation ran before close"

        window.close()
        assert window._close_pending is True, "queued generation close not deferred"
        assert window.isVisible(), "window closed before queued generation ran"
        assert window._thread.isRunning(), "worker thread stopped too early"
        assert not generation_started.is_set(), "generation started during close"

        release.set()
        deadline = time.monotonic() + 5
        while not cleanup_entered.is_set() and time.monotonic() < deadline:
            QTest.qWait(5)
        assert cleanup_entered.is_set(), "thread finished cleanup hook never ran"
        assert cleanup_threads and cleanup_threads[0] != threading.main_thread().ident
        assert generation_started.is_set(), "accepted generation never ran"

        QCoreApplication.processEvents()
        assert window.isVisible(), "window closed while worker cleanup was blocked"
        assert window._close_pending is True, "close pending cleared before thread finished"
        assert not cleanup_done.is_set()
        assert not window._thread.wait(0), "thread finished despite cleanup hook block"

        allow_cleanup.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (
            not cleanup_done.is_set()
            or window._close_pending
            or window.isVisible()
            or not window._thread.wait(0)
        ):
            QTest.qWait(10)
        assert cleanup_done.is_set(), "worker cleanup hook did not finish"
        assert close_times, "window was never closed"
        assert close_times[-1] >= cleanup_done_at[0], "window closed before worker cleanup"
        assert not window.isVisible(), "window did not close after worker finished"
        assert not window._close_pending
        assert window._thread.wait(0), "worker thread was not fully finished"
        pngs = sorted(base.glob("*.png"))
        assert len(pngs) == 1, f"expected one PNG, found {pngs}"
        with Image.open(pngs[0]) as saved:
            assert saved.width > 0 and saved.height > 0
            assert saved.convert("RGBA").getbbox() is not None
        print("OK", pngs[0], flush=True)
        """
    )
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    repo = Path(__file__).resolve().parents[1]
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(tmp_path)],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AssertionError(
            f"child timed out after {exc.timeout}s\nstdout:\n{exc.stdout}\nstderr:\n{exc.stderr}"
        ) from exc
    assert proc.returncode == 0, (
        f"child exited {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    assert "OK" in proc.stdout
    pngs = sorted(tmp_path.glob("*.png"))
    assert len(pngs) == 1
    with Image.open(pngs[0]) as saved:
        assert saved.width > 0 and saved.height > 0
        assert saved.convert("RGBA").getbbox() is not None


def test_close_during_active_preview_finishes_safely(qapp, tmp_path, monkeypatch):
    import main as main_module
    import ui_common
    from main import MainWindow
    from ui_common import Config

    cfg = Config(tmp_path / "config.toml")
    cfg.set("skip_location_prompt", True)
    cfg.set("skip_theme_prompt", True)
    monkeypatch.setattr(ui_common, "config", cfg)
    monkeypatch.setattr(main_module.QMessageBox, "exec", lambda _self: 0)
    monkeypatch.setattr(main_module.QMessageBox, "clickedButton", lambda _self: None)

    entered = threading.Event()
    release = threading.Event()
    original_generate = main_module.generate_image

    def slow_preview(*args, **kwargs):
        if kwargs.get("return_image") is True:
            entered.set()
            if not release.wait(10):
                raise RuntimeError("preview was not released")
        return original_generate(*args, **kwargs)

    window = MainWindow()
    monkeypatch.setattr(main_module, "generate_image", slow_preview)
    editor_dialogs = []
    picker_calls = []

    class FakeEditorDialog:
        def __init__(self, *args, **kwargs):
            editor_dialogs.append(args)

        def exec(self):
            pass

    monkeypatch.setattr(main_module, "AdvancedEditorDialog", FakeEditorDialog)
    monkeypatch.setattr(
        main_module.QFileDialog,
        "getExistingDirectory",
        lambda *args, **kwargs: picker_calls.append(args) or "",
    )
    window.preview_timer.stop()
    try:
        window.show()
        window.preview_timer.stop()
        window.text_input.setPlainText("Hi")
        window.preview_timer.stop()
        window._request_preview({"text": "Hi", "font": 1, "color": "Blue"})
        deadline = time.monotonic() + 5
        while not entered.is_set() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert entered.is_set(), "preview never entered worker"

        window.close()
        assert window._close_pending is True
        assert window.isVisible()
        assert window._thread.isRunning()
        assert not window.isEnabled()
        window.open_advanced_editor()
        window.select_save_path()
        window.update_generate_button_state()
        assert editor_dialogs == []
        assert picker_calls == []
        assert not window.generate_btn.isEnabled()
        assert not window.advanced_btn.isEnabled()

        release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (
            window._close_pending
            or window._thread.isRunning()
            or window.isVisible()
        ):
            QTest.qWait(10)
        assert not window._close_pending
        assert not window._thread.isRunning()
        assert not window.isVisible()
        assert not window._preview_pending
        assert window._last_preview is None
    finally:
        release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and window._thread.isRunning():
            QTest.qWait(10)
        window.close()
        qapp.processEvents()


def test_close_discards_queued_preview_without_hanging(qapp, tmp_path, monkeypatch):
    import main as main_module
    import ui_common
    from main import MainWindow
    from ui_common import Config

    cfg = Config(tmp_path / "config.toml")
    cfg.set("skip_location_prompt", True)
    cfg.set("skip_theme_prompt", True)
    monkeypatch.setattr(ui_common, "config", cfg)
    entered = threading.Event()
    release = threading.Event()
    preview_calls = []
    original_generate = main_module.generate_image

    def slow_generate(*args, **kwargs):
        if kwargs.get("return_image") is True:
            preview_calls.append(args[0])
            if len(preview_calls) == 1:
                entered.set()
                if not release.wait(10):
                    raise RuntimeError("preview was not released")
        return original_generate(*args, **kwargs)

    window = MainWindow()
    monkeypatch.setattr(main_module, "generate_image", slow_generate)
    window.preview_timer.stop()
    try:
        window.show()
        window.preview_timer.stop()
        window._request_preview({"text": "Hi", "font": 1, "color": "Blue"})
        deadline = time.monotonic() + 5
        while not entered.is_set() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert entered.is_set(), "preview never entered worker"

        window._request_preview({"text": "Bye", "font": 1, "color": "Blue"})
        assert window._preview_pending is True
        assert window._preview_queued is not None
        window.close()
        assert window._close_pending is True
        assert window.isVisible()
        assert window._thread.isRunning()

        release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (
            window._close_pending
            or window._thread.isRunning()
            or window.isVisible()
        ):
            QTest.qWait(10)
        assert not window._close_pending
        assert not window._thread.isRunning()
        assert not window.isVisible()
        assert not window._preview_pending
        assert window._preview_queued is None
        assert preview_calls == ["Hi"]
        assert window._last_preview is None
    finally:
        release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and window._thread.isRunning():
            QTest.qWait(10)
        window.close()
        qapp.processEvents()


def test_close_during_generation_failure_skips_dialogs(qapp, tmp_path, monkeypatch):
    import main as main_module
    import ui_common
    from main import MainWindow
    from ui_common import Config

    cfg = Config(tmp_path / "config.toml")
    cfg.set("skip_location_prompt", True)
    cfg.set("skip_theme_prompt", True)
    monkeypatch.setattr(ui_common, "config", cfg)
    dialogs = []
    monkeypatch.setattr(
        main_module.QMessageBox, "critical", lambda *args: dialogs.append(args)
    )
    entered = threading.Event()
    release = threading.Event()
    original_generate = main_module.generate_image

    def failing_generate(*args, **kwargs):
        if kwargs.get("return_image") is False:
            entered.set()
            if not release.wait(10):
                raise RuntimeError("generation was not released")
            raise RuntimeError("simulated generation failure")
        return original_generate(*args, **kwargs)

    monkeypatch.setattr(main_module, "generate_image", failing_generate)
    window = MainWindow()
    window.preview_timer.stop()
    try:
        window.show()
        window.preview_timer.stop()
        window.save_path = tmp_path
        window.text_input.setPlainText("Hi")
        window.preview_timer.stop()
        window.generate_image()
        deadline = time.monotonic() + 5
        while not entered.is_set() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert entered.is_set(), "generation never entered worker"

        window.close()
        assert window._close_pending is True
        assert window.isVisible()
        assert window._thread.isRunning()

        release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (
            window._close_pending
            or window._thread.isRunning()
            or window.isVisible()
        ):
            QTest.qWait(10)
        assert not window._close_pending
        assert not window._thread.isRunning()
        assert not window.isVisible()
        assert not window._generating
        assert dialogs == []
        assert list(tmp_path.glob("*.png")) == []
    finally:
        release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and window._thread.isRunning():
            QTest.qWait(10)
        window.close()
        qapp.processEvents()
