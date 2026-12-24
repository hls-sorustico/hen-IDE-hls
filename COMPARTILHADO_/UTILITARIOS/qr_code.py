"""Geração de QR Codes PNG a partir de texto fornecido pelo usuário."""

from __future__ import annotations

import os


def gerar_qr_code_png(texto: str, destino: str) -> None:
    """Gera um QR Code PNG. Exige os pacotes qrcode e Pillow no runtime."""
    conteudo = str(texto or "").strip()
    if not conteudo:
        raise ValueError("Informe o conteúdo do QR Code.")
    if not destino:
        raise ValueError("Informe o caminho para salvar o QR Code.")

    import qrcode
    import qrcode.constants

    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(conteudo)
    try:
        qr.make(fit=True)
    except qrcode.exceptions.DataOverflowError as exc:
        raise ValueError(
            "O conteúdo é grande demais para ser codificado em um QR Code."
        ) from exc
    imagem = qr.make_image(fill_color="black", back_color="white")
    imagem.save(os.fspath(destino))


def abrir_dialogo_qr_code(parent, texto_inicial: str = "") -> None:
    """Pede o conteúdo e o destino e apresenta erros ao usuário."""
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

    texto, aceito = QInputDialog.getMultiLineText(
        parent,
        "Criar QR Code",
        "Conteúdo (URL, texto, telefone etc.):",
        str(texto_inicial or "").replace("\u2029", "\n"),
    )
    if not aceito:
        return
    if not texto.strip():
        QMessageBox.warning(parent, "Criar QR Code", "Informe o conteúdo.")
        return

    destino, _ = QFileDialog.getSaveFileName(
        parent,
        "Salvar QR Code",
        "qrcode.png",
        "Imagem PNG (*.png)",
    )
    if not destino:
        return
    if not destino.casefold().endswith(".png"):
        destino += ".png"

    try:
        gerar_qr_code_png(texto, destino)
    except ImportError as exc:
        QMessageBox.critical(
            parent,
            "QR Code indisponível",
            "Não foi possível carregar qrcode/Pillow no ambiente da IDE. "
            "Instale ou habilite esses pacotes pelo gerenciador de runtime "
            "da hen IDE e tente novamente.\n\n"
            f"Detalhe: {exc}",
        )
        return
    except (OSError, ValueError) as exc:
        QMessageBox.critical(
            parent,
            "Falha ao criar QR Code",
            f"Não foi possível salvar o QR Code:\n{exc}",
        )
        return

    QMessageBox.information(
        parent,
        "QR Code criado",
        f"Imagem salva em:\n{destino}",
    )
