"""Servidor HTTP temporário, restrito à pasta de um preview HTML local."""

from __future__ import annotations

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import quote, unquote, urlsplit


class _PreviewServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class HtmlPreviewServer:
    """Serve arquivos de uma única pasta somente no loopback."""

    def __init__(self, html_path: str):
        requested = Path(html_path).absolute()
        source = requested.resolve(strict=True)
        root_directory = requested.parent.resolve(strict=True)
        if (
            not source.is_file()
            or requested.suffix.lower() not in {".html", ".htm"}
            or not source.is_relative_to(root_directory)
        ):
            raise ValueError("O preview exige um arquivo HTML existente.")

        self.root_directory = root_directory

        root = self.root_directory

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(root), **kwargs)

            def translate_path(self, path: str) -> str:
                relative_path = unquote(urlsplit(path).path)
                parts = relative_path.split("/")
                if ".." in parts:
                    return str(root / "__hen_preview_path_not_found__")
                candidate = root.joinpath(
                    *(part for part in parts if part not in {"", "."})
                )
                try:
                    resolved = candidate.resolve()
                except (OSError, RuntimeError, ValueError):
                    return str(root / "__hen_preview_path_not_found__")
                if not resolved.is_relative_to(root):
                    return str(root / "__hen_preview_path_not_found__")
                return str(resolved)

            def log_message(self, _format: str, *_args) -> None:
                return

        self._server = _PreviewServer(("127.0.0.1", 0), Handler)
        self._thread = Thread(
            target=self._server.serve_forever,
            name="hen-html-preview",
            daemon=True,
        )
        self._closed = False

    def start(self) -> None:
        if self._closed:
            raise RuntimeError("O servidor de preview já foi encerrado.")
        if not self._thread.is_alive():
            self._thread.start()

    def url_for(self, html_path: str) -> str:
        requested = Path(html_path).absolute()
        source = requested.resolve(strict=True)
        if (
            not source.is_file()
            or requested.suffix.lower() not in {".html", ".htm"}
            or requested.parent.resolve(strict=True) != self.root_directory
            or not source.is_relative_to(self.root_directory)
        ):
            raise ValueError("O arquivo HTML está fora da pasta de preview.")
        relative = quote(requested.name, safe="")
        address, port = self._server.server_address[:2]
        return f"http://{address}:{port}/{relative}"

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._thread.is_alive():
            self._server.shutdown()
            self._thread.join(timeout=2)
        self._server.server_close()
