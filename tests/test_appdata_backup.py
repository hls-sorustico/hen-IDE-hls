import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from COMPARTILHADO_.APPDATA import backup


class AppDataBackupTests(unittest.TestCase):
    def test_backup_copies_existing_configuration_files_and_logs_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            configs = root / "configuracoes"
            backups = root / "backups"
            configs.mkdir()
            (configs / "configurar.json").write_text(
                '{"ui": {}}', encoding="utf-8"
            )

            with (
                patch(
                    "COMPARTILHADO_.APPDATA.appdata",
                    SimpleNamespace(
                        configuracoes=str(configs),
                        conf_bakup=str(backups),
                    ),
                ),
                patch.object(backup, "log_ok") as log_ok,
                patch.object(backup, "log_aviso") as log_aviso,
            ):
                criados = backup.fazer_backup()

            self.assertEqual(len(criados), 1)
            self.assertEqual(
                Path(criados[0]).read_text(encoding="utf-8"),
                '{"ui": {}}',
            )
            log_ok.assert_called_once()
            log_aviso.assert_not_called()

    def test_copy_failure_is_reported_without_name_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            configs = root / "configuracoes"
            configs.mkdir()
            (configs / "configurar.json").write_text("{}", encoding="utf-8")

            with (
                patch(
                    "COMPARTILHADO_.APPDATA.appdata",
                    SimpleNamespace(
                        configuracoes=str(configs),
                        conf_bakup=str(root / "backups"),
                    ),
                ),
                patch.object(
                    backup.shutil, "copy2", side_effect=OSError("read-only")
                ),
                patch.object(backup, "log_aviso") as log_aviso,
            ):
                criados = backup.fazer_backup()

            self.assertEqual(criados, [])
            log_aviso.assert_called_once()


if __name__ == "__main__":
    unittest.main()
