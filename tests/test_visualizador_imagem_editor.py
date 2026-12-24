import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from _MOTORES_.TERMINAIS.visualizador_imagem import ControlesImagem


class ImageEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.image_path = Path(self.tempdir.name) / "source.png"
        image = QImage(120, 80, QImage.Format.Format_ARGB32)
        image.fill(0xFFFFFFFF)
        self.assertTrue(image.save(str(self.image_path)))
        self.controls = ControlesImagem(str(self.image_path))
        self.controls.resize(900, 700)
        self.controls.show()
        self.app.processEvents()

    def tearDown(self):
        self.controls.close()
        self.tempdir.cleanup()

    def test_crop_rotate_and_undo_redo_operate_on_edit_copy(self):
        self.controls._ed_crop_esq.setValue(10)
        self.controls._ed_crop_dir.setValue(10)
        self.controls._aplicar_recorte_edicao()
        self.assertEqual(self.controls._imagem_edicao.size().width(), 100)

        self.controls._girar_edicao()
        self.assertEqual(self.controls._imagem_edicao.size().height(), 100)

        self.controls._desfazer_edicao()
        self.assertEqual(self.controls._imagem_edicao.size().width(), 100)
        self.controls._refazer_edicao()
        self.assertEqual(self.controls._imagem_edicao.size().height(), 100)

        self.assertEqual(QImage(str(self.image_path)).size().width(), 120)

    def test_text_overlay_is_reversible(self):
        self.controls._texto_edicao.setText("Texto topo")
        self.controls._posicao_texto.setCurrentText("Topo")
        self.controls._aplicar_texto_edicao()

        self.assertEqual(len(self.controls._undo_edicao), 1)
        self.controls._desfazer_edicao()
        self.assertEqual(len(self.controls._undo_edicao), 0)


if __name__ == "__main__":
    unittest.main()
