import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from _NUCLEO_.APP.html_preview_server import HtmlPreviewServer


class HtmlPreviewServerTests(unittest.TestCase):
    def test_serves_html_and_sibling_assets_on_loopback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            page = root / "index.html"
            asset = root / "style.css"
            page.write_text("<h1>Preview</h1>", encoding="utf-8")
            asset.write_text("body { color: red; }", encoding="utf-8")
            server = HtmlPreviewServer(str(page))
            try:
                server.start()
                page_url = server.url_for(str(page))
                self.assertIn("http://127.0.0.1:", page_url)
                with urlopen(page_url, timeout=2) as response:
                    self.assertEqual(response.read(), b"<h1>Preview</h1>")
                with urlopen(page_url.rsplit("/", 1)[0] + "/style.css", timeout=2) as response:
                    self.assertEqual(response.read(), b"body { color: red; }")
            finally:
                server.close()

    def test_encoded_parent_path_cannot_escape_preview_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "preview"
            root.mkdir()
            page = root / "index.html"
            page.write_text("ok", encoding="utf-8")
            (root.parent / "secret.txt").write_text("secret", encoding="utf-8")
            server = HtmlPreviewServer(str(page))
            try:
                server.start()
                base_url = server.url_for(str(page)).rsplit("/", 1)[0]
                with self.assertRaises(HTTPError) as error:
                    urlopen(base_url + "/%2e%2e/secret.txt", timeout=2)
                self.assertEqual(error.exception.code, 404)
                error.exception.close()
            finally:
                server.close()

    def test_rejects_html_symlink_that_resolves_outside_selected_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "preview"
            root.mkdir()
            outside = Path(temporary) / "outside.html"
            outside.write_text("outside", encoding="utf-8")
            link = root / "linked.html"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks are unavailable in this environment.")

            with self.assertRaises(ValueError):
                HtmlPreviewServer(str(link))


if __name__ == "__main__":
    unittest.main()
