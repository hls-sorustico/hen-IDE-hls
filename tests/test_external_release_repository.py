#ao; test_external_release_repository.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

from io import BytesIO
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from _NUCLEO_.contratos import GitCommandResult
from _MOTORES_.DISTRIBUIR.release.repositorio_externo import (
    preparar_repositorio_release_externo,
)


class _FakeHost:
    def __init__(self, *, repository_exists=False, origin="", refs=""):
        self.repository_exists = repository_exists
        self.origin = origin
        self.refs = refs
        self.readme_tracked = False
        self.calls = []
        self.readme_staged = False
        self.committed = False
        self.pushed = False
        self.license_tracked = False

    def git_has_repository(self, _path):
        return self.repository_exists

    def run_git(self, args, path, authenticated=False):
        args = list(args)
        self.calls.append((args, path, authenticated))
        if args[:2] == ["ls-remote", "--heads"]:
            return GitCommandResult(True, self.refs, "")
        if args[:3] == ["init", "-b", "main"]:
            self.repository_exists = True
            return GitCommandResult(True, "Initialized", "")
        if args[:3] == ["remote", "get-url", "origin"]:
            if self.origin:
                return GitCommandResult(True, self.origin, "")
            return GitCommandResult(False, "", "origin ausente")
        if args[:2] == ["remote", "add"]:
            self.origin = args[3]
            return GitCommandResult(True, "", "")
        if args[:3] == ["ls-files", "--error-unmatch", "README.md"]:
            if self.readme_tracked:
                return GitCommandResult(True, "README.md", "")
            return GitCommandResult(False, "", "arquivo não rastreado")
        if args[:3] == ["ls-files", "--error-unmatch", "LICENSE"]:
            if self.license_tracked:
                return GitCommandResult(True, "LICENSE", "")
            return GitCommandResult(False, "", "arquivo não rastreado")
        if args[:2] == ["status", "--porcelain"]:
            filename = args[-1]
            if filename == "README.md":
                status = "?? README.md" if not self.readme_tracked else ""
            elif filename == "LICENSE":
                status = (
                    "?? LICENSE"
                    if Path(path, "LICENSE").is_file() and not self.license_tracked
                    else ""
                )
            else:
                status = ""
            return GitCommandResult(True, status, "")
        if args[:2] in (["add", "--"], ["add", "--force"]):
            self.readme_staged = True
            return GitCommandResult(True, "", "")
        if args[:2] == ["config", "user.name"] or args[:2] == [
            "config",
            "user.email",
        ]:
            return GitCommandResult(True, "", "")
        if args[:2] == ["commit", "--only"]:
            self.committed = True
            self.readme_tracked = self.readme_tracked or "README.md" in args
            self.license_tracked = self.license_tracked or "LICENSE" in args
            return GitCommandResult(True, "committed", "")
        if args[:2] == ["branch", "--show-current"]:
            return GitCommandResult(True, "main", "")
        if args[:2] == ["push", "-u"]:
            self.pushed = True
            return GitCommandResult(True, "pushed", "")
        if args[:2] == ["clone", "https://github.com/hen/public-app.git"]:
            self.repository_exists = True
            self.origin = "https://github.com/hen/public-app.git"
            self.readme_tracked = True
            return GitCommandResult(True, "cloned", "")
        return GitCommandResult(True, "", "")


class ExternalReleaseRepositoryTests(unittest.TestCase):
    def _metadata(self):
        return {
            "owner": "hen",
            "name": "public-app",
            "clone_url": "https://github.com/hen/public-app.git",
            "private": False,
        }

    def test_existing_repository_fetches_and_pulls_before_public_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "private-code"
            project.mkdir()
            (project / "README.md").write_text("Private project docs\n", encoding="utf-8")
            destination = project.parent / "public-app-release"
            destination.mkdir()
            host = _FakeHost(
                repository_exists=True,
                origin="https://github.com/hen/public-app.git",
            )

            preparar_repositorio_release_externo(
                str(project),
                "public-app",
                self._metadata(),
                host,
                license="none",
            )

            comandos = [args for args, _path, _auth in host.calls]
            indice_fetch = next(
                i for i, args in enumerate(comandos)
                if args == ["fetch", "origin"]
            )
            indice_pull = next(
                i for i, args in enumerate(comandos)
                if args[:3] == ["pull", "--rebase", "origin"]
            )
            indice_commit = next(
                i for i, args in enumerate(comandos)
                if args[:2] == ["commit", "--only"]
            )
            self.assertLess(indice_fetch, indice_commit)
            self.assertLess(indice_pull, indice_commit)

    def test_initializes_sibling_and_only_copies_root_readme(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "private-code"
            project.mkdir()
            (project / "README.md").write_text("Private project docs\n", encoding="utf-8")
            (project / "secret.py").write_text("secret code\n", encoding="utf-8")
            host = _FakeHost()

            result = preparar_repositorio_release_externo(
                str(project),
                "public-app",
                self._metadata(),
                host,
            )

            sibling = Path(result)
            self.assertEqual(sibling, project.parent / "public-app-release")
            self.assertEqual(
                (sibling / "README.md").read_text(encoding="utf-8"),
                "Private project docs\n",
            )
            self.assertFalse((sibling / "secret.py").exists())
            self.assertTrue(host.committed)
            self.assertTrue(host.pushed)
            self.assertIn(
                (
                    ["push", "-u", "origin", "main"],
                    str(sibling),
                    True,
                ),
                host.calls,
            )

    def test_existing_different_origin_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "private-code"
            project.mkdir()
            sibling = project.parent / "public-app-release"
            sibling.mkdir()
            (sibling / "README.md").write_text("keep this\n", encoding="utf-8")
            host = _FakeHost(
                repository_exists=True,
                origin="https://github.com/other/other.git",
            )

            with self.assertRaisesRegex(RuntimeError, "outro origin"):
                preparar_repositorio_release_externo(
                    str(project),
                    "public-app",
                    self._metadata(),
                    host,
                )

            self.assertEqual(
                (sibling / "README.md").read_text(encoding="utf-8"),
                "keep this\n",
            )
            self.assertFalse(any(call[0][:2] == ["remote", "add"] for call in host.calls))

    def test_existing_remote_history_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "private-code"
            project.mkdir()
            sibling = project.parent / "public-app-release"
            sibling.mkdir()
            (sibling / "notes.txt").write_text("local file\n", encoding="utf-8")
            host = _FakeHost(refs="abc123\trefs/heads/main\n")

            with self.assertRaisesRegex(RuntimeError, "já tem histórico"):
                preparar_repositorio_release_externo(
                    str(project),
                    "public-app",
                    self._metadata(),
                    host,
                )

            self.assertTrue((sibling / "notes.txt").is_file())
            self.assertFalse(host.pushed)

    def test_creates_each_supported_license_with_year_and_repository_owner(self):
        license_sources = {
            "MIT": (
                "MIT License\n\nCopyright (c) <year> "
                "<copyright holders>\nPermission granted.\n"
            ),
            "Apache-2.0": "Apache License\nVersion 2.0\n",
            "GPL-3.0": "GNU GENERAL PUBLIC LICENSE\nVersion 3\n",
        }
        for license_name, source_text in license_sources.items():
            with (
                self.subTest(license=license_name),
                tempfile.TemporaryDirectory() as temporary,
            ):
                project = Path(temporary) / "private-code"
                project.mkdir()
                host = _FakeHost()

                with patch(
                    "_MOTORES_.DISTRIBUIR.release.repositorio_externo.urlopen"
                ) as open_url:
                    open_url.return_value = BytesIO(source_text.encode("utf-8"))
                    result = preparar_repositorio_release_externo(
                        str(project),
                        "public-app",
                        self._metadata(),
                        host,
                        license=license_name,
                    )

                license_text = (Path(result) / "LICENSE").read_text(
                    encoding="utf-8"
                )
                self.assertIn(str(date.today().year), license_text)
                self.assertIn("hen", license_text)
                self.assertIn(source_text.splitlines()[0], license_text)
                self.assertNotIn("<year>", license_text)
                self.assertNotIn("<copyright holders>", license_text)
                self.assertTrue(host.license_tracked)
                self.assertTrue(host.pushed)
                open_url.assert_called_once()

    def test_existing_license_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "private-code"
            project.mkdir()
            sibling = project.parent / "public-app-release"
            sibling.mkdir()
            existing_license = sibling / "LICENSE"
            existing_license.write_text("custom license\n", encoding="utf-8")
            host = _FakeHost()

            with (
                patch(
                    "_MOTORES_.DISTRIBUIR.release.repositorio_externo.urlopen"
                ) as open_url,
                patch(
                    "_MOTORES_.DISTRIBUIR.release.repositorio_externo.log.aviso"
                ) as log_warning,
            ):
                result = preparar_repositorio_release_externo(
                    str(project),
                    "public-app",
                    self._metadata(),
                    host,
                    license="MIT",
                )

            self.assertEqual(
                (Path(result) / "LICENSE").read_text(encoding="utf-8"),
                "custom license\n",
            )
            open_url.assert_not_called()
            self.assertIn(
                "preservado sem sobrescrita",
                log_warning.call_args.args[2],
            )

    def test_none_does_not_create_license_or_fetch_template(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "private-code"
            project.mkdir()
            host = _FakeHost()

            with patch(
                "_MOTORES_.DISTRIBUIR.release.repositorio_externo.urlopen"
            ) as open_url:
                result = preparar_repositorio_release_externo(
                    str(project),
                    "public-app",
                    self._metadata(),
                    host,
                )

            self.assertFalse((Path(result) / "LICENSE").exists())
            open_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
