#ao; test_browser_storage.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import tempfile
import unittest
from pathlib import Path

from _MOTORES_.NAVEGADOR.storage import (
    NavegadorStorage,
    resolver_caminho_banco,
)


class NavegadorStorageTests(unittest.TestCase):
    def test_legacy_database_is_copied_to_canonical_name_without_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            legado = raiz / "navegador.sqlite3"
            legado.write_bytes(b"legacy database")

            atual = resolver_caminho_banco(raiz)

            self.assertEqual(atual.name, "hen-nave.sqlite3")
            self.assertEqual(atual.read_bytes(), b"legacy database")
            self.assertTrue(legado.is_file())

    def test_favorites_are_persistent_and_http_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "navegador.sqlite3"
            storage = NavegadorStorage(db)
            self.assertTrue(
                storage.add_favorite("https://example.com", "Example")
            )
            self.assertFalse(storage.add_favorite("javascript:alert(1)"))
            storage.close()

            reopened = NavegadorStorage(db)
            self.assertTrue(reopened.is_favorite("https://example.com"))
            self.assertEqual(reopened.get_favorites()[0]["title"], "Example")
            reopened.close()

    def test_history_and_session_keep_only_valid_http_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = NavegadorStorage(Path(tmp) / "browser.sqlite3")
            self.assertTrue(storage.record_visit("https://example.com", "Example"))
            self.assertFalse(storage.record_visit("file:///secret"))
            storage.save_session(
                ["https://example.com", "javascript:alert(1)", "https://example.com"]
            )

            self.assertEqual(
                [entry["url"] for entry in storage.recent_unique()],
                ["https://example.com"],
            )
            self.assertEqual(storage.load_session(), ["https://example.com"])
            storage.close()

    def test_session_deduplicates_local_aliases_by_origin_and_keeps_latest_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = NavegadorStorage(Path(tmp) / "browser.sqlite3")
            storage.save_session([
                "http://localhost:8000/",
                "https://127.0.0.1:8000/secure",
                "http://0.0.0.0:8000/docs",
                "http://127.0.0.1:8000/docs",
            ])

            self.assertEqual(
                storage.load_session(),
                [
                    "http://127.0.0.1:8000/docs",
                    "https://127.0.0.1:8000/secure",
                ],
            )
            storage.close()

    def test_private_navigation_can_skip_history_while_favorites_remain_shared(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = NavegadorStorage(Path(tmp) / "browser.sqlite3")
            storage.add_favorite("https://example.com", "Example")
            # A private view deliberately does not call record_visit/save_session.
            self.assertTrue(storage.get_favorites())
            self.assertEqual(storage.recent_unique(), [])
            self.assertEqual(storage.load_session(), [])
            storage.close()

    def test_sqlite_does_not_create_a_duplicate_browser_preference_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = NavegadorStorage(resolver_caminho_banco(tmp))
            tabela = storage._connection.execute(
                "SELECT 1 FROM sqlite_master "
                "WHERE type = 'table' AND name = 'browser_preferences'"
            ).fetchone()
            self.assertIsNone(tabela)
            storage.close()

    def test_search_engine_preference_syncs_from_config_without_sqlite_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "configurar.json"
            config.write_text(
                '{"navegador": {"buscador_padrao": "DuckDuckGo"}}',
                encoding="utf-8",
            )
            storage = NavegadorStorage(Path(tmp) / "browser.sqlite3")

            self.assertEqual(
                storage.sincronizar_buscador_padrao(config),
                "DuckDuckGo",
            )
            self.assertEqual(storage.buscador_padrao, "DuckDuckGo")
            tabela = storage._connection.execute(
                "SELECT 1 FROM sqlite_master "
                "WHERE type = 'table' AND name = 'browser_preferences'"
            ).fetchone()
            self.assertIsNone(tabela)
            storage.close()


if __name__ == "__main__":
    unittest.main()
