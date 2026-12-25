# 📁 _MOTORES_/NAVEGADOR/storage.py
"""Persistência SQLite isolada para favoritos, histórico e sessão web."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from _NUCLEO_.APP.browser_address import (
    is_http_url,
    normalizar_url_servidor_local,
)


def ler_buscador_padrao_config(caminho_config: str | Path | None = None) -> str | None:
    if caminho_config is None:
        candidatos: list[Path] = []
        try:
            from CONFIGURA_ import ARQUIVO_CONFIG

            candidatos.append(Path(ARQUIVO_CONFIG))
        except (ImportError, AttributeError):
            pass
        candidatos.append(
            Path(__file__).resolve().parents[2] / "CONFIGURA_" / "configurar.json"
        )
    else:
        candidatos = [Path(caminho_config)]

    for caminho in candidatos:
        if not caminho.is_file():
            continue
        try:
            texto = caminho.read_text(encoding="utf-8-sig")
            texto = re.sub(
                r'"(?:[^"\\]|\\.)*"|//[^\n]*',
                lambda match: (
                    match.group(0)
                    if match.group(0).startswith('"')
                    else ""
                ),
                texto,
            )
            dados = json.loads(texto)
        except (OSError, json.JSONDecodeError):
            continue
        navegador = dados.get("navegador") if isinstance(dados, dict) else None
        if not isinstance(navegador, dict):
            continue
        buscador = navegador.get("buscador_padrao")
        if isinstance(buscador, str) and buscador.strip():
            return buscador.strip()
    return None


def resolver_caminho_banco(caminho_dados: str | Path) -> Path:
    """Resolve o nome canônico e copia o banco legado sem remover a origem."""
    raiz = Path(caminho_dados)
    raiz.mkdir(parents=True, exist_ok=True)
    destino = raiz / "hen-nave.sqlite3"
    legado = raiz / "navegador.sqlite3"
    if not destino.exists() and legado.is_file():
        shutil.copy2(legado, destino)
    return destino


class NavegadorStorage:
    """Guarda dados normais do navegador; abas anônimas não gravam histórico."""

    def __init__(self, caminho_banco: str | Path):
        self.database_path = Path(caminho_banco)
        self.buscador_padrao: str | None = None
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            str(self.database_path), timeout=10, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        with self._lock, self._connection:
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    visited_at REAL NOT NULL
                )
                """
            )
            self._connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_browser_history_time "
                "ON history(visited_at DESC)"
            )
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS favorites (
                    url TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT '',
                    added_at REAL NOT NULL
                )
                """
            )
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS browser_session (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    urls_json TEXT NOT NULL
                )
                """
            )

    def sincronizar_buscador_padrao(
        self, caminho_config: str | Path | None = None
    ) -> str | None:
        buscador = ler_buscador_padrao_config(caminho_config)
        self.buscador_padrao = buscador
        return buscador

    def record_visit(self, url: str, title: str = "") -> bool:
        if not is_http_url(url):
            return False
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO history(url, title, visited_at) VALUES (?, ?, ?)",
                (url, (title or "").strip() or url, time.time()),
            )
        return True

    def recent_unique(self, limit: int = 8) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT id, url, title, visited_at FROM history "
                "ORDER BY visited_at DESC, id DESC"
            ).fetchall()
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for row in rows:
            item = dict(row)
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            result.append(item)
            if len(result) >= max(1, int(limit)):
                break
        return result

    def add_favorite(self, url: str, title: str = "") -> bool:
        if not is_http_url(url):
            return False
        with self._lock, self._connection:
            self._connection.execute(
                """
                INSERT INTO favorites(url, title, added_at) VALUES (?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET title = excluded.title
                """,
                (url, (title or "").strip() or url, time.time()),
            )
        return True

    def remove_favorite(self, url: str) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM favorites WHERE url = ?", (url,)
            )
        return cursor.rowcount > 0

    def is_favorite(self, url: str) -> bool:
        with self._lock:
            row = self._connection.execute(
                "SELECT 1 FROM favorites WHERE url = ?", (url,)
            ).fetchone()
        return row is not None

    def get_favorites(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT url, title, added_at FROM favorites "
                "ORDER BY title COLLATE NOCASE, url LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def save_session(self, urls: list[str]) -> None:
        clean_urls: list[str] = []
        seen_urls: set[str] = set()
        local_indices: dict[str, int] = {}
        for url in urls:
            if not is_http_url(url):
                continue
            local = normalizar_url_servidor_local(url)
            if local is not None:
                target, origin = local
                indice = local_indices.get(origin)
                if indice is None:
                    local_indices[origin] = len(clean_urls)
                    clean_urls.append(target)
                else:
                    clean_urls[indice] = target
                continue
            if url not in seen_urls:
                clean_urls.append(url)
                seen_urls.add(url)
        with self._lock, self._connection:
            self._connection.execute(
                """
                INSERT INTO browser_session(id, urls_json) VALUES (1, ?)
                ON CONFLICT(id) DO UPDATE SET urls_json = excluded.urls_json
                """,
                (json.dumps(clean_urls, ensure_ascii=False),),
            )

    def load_session(self) -> list[str]:
        with self._lock:
            row = self._connection.execute(
                "SELECT urls_json FROM browser_session WHERE id = 1"
            ).fetchone()
        if not row:
            return []
        try:
            decoded = json.loads(row["urls_json"])
        except (TypeError, json.JSONDecodeError):
            return []
        if not isinstance(decoded, list):
            return []
        clean_urls: list[str] = []
        seen_urls: set[str] = set()
        local_indices: dict[str, int] = {}
        for url in decoded:
            if not isinstance(url, str) or not is_http_url(url):
                continue
            local = normalizar_url_servidor_local(url)
            if local is not None:
                target, origin = local
                indice = local_indices.get(origin)
                if indice is None:
                    local_indices[origin] = len(clean_urls)
                    clean_urls.append(target)
                else:
                    clean_urls[indice] = target
                continue
            if url not in seen_urls:
                clean_urls.append(url)
                seen_urls.add(url)
        return clean_urls

    def close(self) -> None:
        with self._lock:
            connection = getattr(self, "_connection", None)
            if connection is not None:
                self._connection = None
                connection.close()

