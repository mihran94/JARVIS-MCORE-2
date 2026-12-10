"""Windows desktop shell over the existing authenticated loopback HUD."""

from __future__ import annotations

import contextlib
import socket
import sys
import tempfile
import threading
import time
from typing import Any

from .core.errors import Refused


def _load_webview() -> Any:
    if sys.platform != 'win32':
        raise Refused('The desktop shell requires Windows; use serve on this platform.', code='desktop_platform')
    try:
        import webview
    except ImportError:
        raise Refused('Run setup_desktop.cmd first to install the desktop dependencies.',
                      code='desktop_dependencies') from None
    return webview


def run(app: Any, *, port: int | None = None) -> int:
    """Own one server and one native window; never attach to an existing server."""
    from .api.server import create_app, hud_dist_path

    if not (hud_dist_path() / 'index.html').is_file():
        raise Refused('The built HUD is missing from this JARVIS copy. Build it here or use the complete desktop ZIP.',
                      code='desktop_hud_missing')
    webview = _load_webview()
    requested_port = app.config.port if port is None else port
    if not 0 <= requested_port <= 65535:
        raise Refused('Invalid desktop port', code='desktop_port')
    import uvicorn

    # Bind before creating a bootstrap token: a port collision must never send
    # owner authentication to some other process listening on that port.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if sys.platform == 'win32' and hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            listener.bind(('127.0.0.1', requested_port))
            listener.listen(128)
        except OSError:
            raise Refused('Desktop port is unavailable. Close the other JARVIS server or choose --port.',
                          code='desktop_port_busy') from None
        actual_port = listener.getsockname()[1]
        api = create_app(app, port=actual_port, serve_hud=True)
        server = uvicorn.Server(uvicorn.Config(
            api, host='127.0.0.1', port=actual_port, log_level='warning',
            access_log=False, timeout_graceful_shutdown=5,
        ))
        errors: list[BaseException] = []

        def serve() -> None:
            try:
                server.run(sockets=[listener])
            except BaseException as exc:
                errors.append(exc)

        worker = threading.Thread(target=serve, name='jarvis-desktop-server', daemon=True)
        worker.start()
        window = None
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                if errors or not worker.is_alive() or time.monotonic() >= deadline:
                    raise Refused('The desktop backend could not start.', code='desktop_start_failed')
                time.sleep(0.02)
            token = api.state.auth.issue_bootstrap()
            url = f'http://127.0.0.1:{actual_port}/auth/bootstrap?token={token}'
            # Use only the existing HTTP authentication/CSRF path. No custom
            # Python object or tool bridge is exposed to web content.
            webview.settings['ALLOW_DOWNLOADS'] = False
            webview.settings['ALLOW_FILE_URLS'] = False
            webview.settings['REMOTE_DEBUGGING_PORT'] = None
            window = webview.create_window('JARVIS M-CORE 2.0', url, js_api=None,
                                           width=1280, height=800, min_size=(390, 600), resizable=True,
                                           background_color='#080D14', text_select=True)
            def on_window_shown() -> None:
                print('JARVIS desktop window shown. Close it or press Ctrl+C to stop.', flush=True)

            window.events.shown += on_window_shown
            print('JARVIS backend ready. Opening the desktop window.', flush=True)
            with tempfile.TemporaryDirectory(prefix='jarvis-webview-', ignore_cleanup_errors=True) as storage:
                webview.start(gui='edgechromium', debug=False, private_mode=True,
                              storage_path=storage, http_server=False)
            if errors or not worker.is_alive():
                raise Refused('The desktop backend stopped unexpectedly.', code='desktop_backend_stopped')
            return 0
        except KeyboardInterrupt:
            return 0
        except Refused:
            raise
        except Exception:
            # Native exception messages may contain the bootstrap URL. Report a
            # useful prerequisite without echoing private authentication material.
            raise Refused('Desktop window failed. Check Microsoft Edge WebView2 Runtime and desktop dependencies.',
                          code='desktop_window_failed') from None
        finally:
            with contextlib.suppress(Exception):
                api.state.begin_shutdown()
            if window is not None:
                with contextlib.suppress(Exception):
                    window.destroy()
            with contextlib.suppress(Exception):
                app.voice.conversation.end(reason='desktop_close')
            with contextlib.suppress(Exception):
                app.control.emergency_stop(actor='desktop_close')
            server.should_exit = True
            worker.join(timeout=8)
            if worker.is_alive():
                server.force_exit = True
                worker.join(timeout=3)
            if worker.is_alive():
                raise Refused('The backend did not stop cleanly; do not start a second copy.',
                              code='desktop_shutdown_failed')
