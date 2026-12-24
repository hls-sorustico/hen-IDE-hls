# 📁 LOG_/log_print.py
"""
Output voltado ao usuário — aparece no painel Saída da IDE e na status bar.

Não salva em arquivo. Não tem arquivo/método — só a mensagem.
Use para tudo que o usuário precisa saber: progresso, resultados, avisos de ação.

Uso:
    from LOG_.log_print import log_print
    log_print.info("Formatando 24 arquivos...", focar=True)
    log_print.ok("Formatação concluída!")
    log_print.aviso("2 funções muito longas detectadas")
    log_print.erro("Arquivo não encontrado: main.py")

Mensagens não abrem a aba Saída por padrão. Use focar=True somente quando a
ação precisar trazer o painel para a frente.
"""
from datetime import datetime
from PySide6.QtCore import QObject, Signal

class _LogPrint(QObject):
    """Emissor singleton de output voltado ao usuário."""

    # (nivel, hora, mensagem) → PainelSaida
    nova_saida = Signal(str, str, str)

    # (mensagem, duracao_ms) → StatusBar da MainWindow
    status_msg = Signal(str, int)

    # () → abre/foca a aba Saída no terminal (somente por pedido explícito)
    pedido_foco = Signal()

    def _emitir(
        self, nivel: str, mensagem: str, duracao_ms: int, focar: bool = False
    ) -> None:
        hora = datetime.now().strftime("%H:%M:%S")
        self.nova_saida.emit(nivel, hora, mensagem)
        self.status_msg.emit(mensagem, duracao_ms)
        if focar:
            self.pedido_foco.emit()

    def info(
        self, mensagem: str, duracao_ms: int = 5000, *, focar: bool = False
    ) -> None:
        """Informação de progresso — o que está acontecendo agora."""
        self._emitir("INFO", mensagem, duracao_ms, focar)

    def ok(
        self, mensagem: str, duracao_ms: int = 5000, *, focar: bool = False
    ) -> None:
        """Conclusão com sucesso."""
        self._emitir("OK", mensagem, duracao_ms, focar)

    def aviso(
        self, mensagem: str, duracao_ms: int = 6000, *, focar: bool = False
    ) -> None:
        """Atenção — algo que o usuário deve notar."""
        self._emitir("AVISO", mensagem, duracao_ms, focar)

    def erro(
        self, mensagem: str, duracao_ms: int = 8000, *, focar: bool = False
    ) -> None:
        """Erro que afeta o usuário."""
        self._emitir("ERRO", mensagem, duracao_ms, focar)

# instância global — importar sempre assim:
#   from LOG_.log_print import log_print
log_print = _LogPrint()
