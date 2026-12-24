import sys
import types
import unittest
from unittest.mock import Mock, patch

from COMPARTILHADO_.UTILITARIOS.qr_code import gerar_qr_code_png


class EditorQrCodeTests(unittest.TestCase):
    def test_generates_png_with_given_payload_and_destination(self):
        image = Mock()
        qr = Mock()
        qr.make_image.return_value = image
        qrcode = types.ModuleType("qrcode")
        qrcode.QRCode = Mock(return_value=qr)
        qrcode.constants = types.ModuleType("qrcode.constants")
        qrcode.constants.ERROR_CORRECT_M = 2
        qrcode.exceptions = types.SimpleNamespace(DataOverflowError=OverflowError)

        with patch.dict(
            sys.modules,
            {"qrcode": qrcode, "qrcode.constants": qrcode.constants},
        ):
            gerar_qr_code_png("https://example.test", "codigo.png")

        qr.add_data.assert_called_once_with("https://example.test")
        qr.make.assert_called_once_with(fit=True)
        image.save.assert_called_once_with("codigo.png")

    def test_rejects_empty_payload_before_importing_generator(self):
        with self.assertRaisesRegex(ValueError, "conteúdo"):
            gerar_qr_code_png("  ", "codigo.png")


if __name__ == "__main__":
    unittest.main()
