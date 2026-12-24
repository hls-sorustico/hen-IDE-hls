import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


ROOT = Path(__file__).parents[1]
SAC_SOURCE = ROOT / "_MOTORES_/SAC/painel_projeto.py"
LOG_PRINT_SOURCE = ROOT / "LOG_/log_print.py"


def _carregar_metodo(nome, globais):
    arvore = ast.parse(SAC_SOURCE.read_text(encoding="utf-8"))
    classe = next(
        node for node in arvore.body
        if isinstance(node, ast.ClassDef) and node.name == "PainelProjeto"
    )
    metodo = next(
        node for node in classe.body
        if isinstance(node, ast.FunctionDef) and node.name == nome
    )
    modulo = ast.Module(body=[metodo], type_ignores=[])
    namespace = {"_ARQ": "painel_projeto.py", **globais}
    exec(
        compile(ast.fix_missing_locations(modulo), str(SAC_SOURCE), "exec"),
        namespace,
    )
    return namespace[nome]

def _carregar_metodo_log_print(nome):
    arvore = ast.parse(LOG_PRINT_SOURCE.read_text(encoding="utf-8"))
    classe = next(
        node for node in arvore.body
        if isinstance(node, ast.ClassDef) and node.name == "_LogPrint"
    )
    metodo = next(
        node for node in classe.body
        if isinstance(node, ast.FunctionDef) and node.name == nome
    )
    modulo = ast.Module(body=[metodo], type_ignores=[])
    namespace = {
        "datetime": SimpleNamespace(
            now=lambda: SimpleNamespace(strftime=lambda _formato: "12:00:00")
        )
    }
    exec(
        compile(ast.fix_missing_locations(modulo), str(LOG_PRINT_SOURCE), "exec"),
        namespace,
    )
    return namespace[nome]


def _painel_falso():
    return SimpleNamespace(
        _aba_status=SimpleNamespace(
            parar_spinner=Mock(),
            desbloquear_botoes=Mock(),
            set_status=Mock(),
            set_info=Mock(),
            _lbl_alertas=SimpleNamespace(setText=Mock()),
            bloquear_botoes=Mock(),
            iniciar_spinner=Mock(),
        )
    )


class SACOutputFocusTests(unittest.TestCase):
    def test_indexacao_automatica_atualiza_sac_sem_emitir_saida(self):
        log_print = SimpleNamespace(ok=Mock(), aviso=Mock(), info=Mock())
        log = SimpleNamespace(ok=Mock(), aviso=Mock(), info=Mock())
        ao_indexado = _carregar_metodo(
            "_ao_indexado", {"log": log, "log_print": log_print}
        )
        ao_alerta = _carregar_metodo(
            "_ao_alerta", {"log": log, "log_print": log_print}
        )
        painel = _painel_falso()

        ao_indexado(
            painel,
            {"main.py": {"funcoes": [1], "classes": [], "imports": [], "linhas": 4}},
            {},
            {"__total_linhas__": 4},
        )
        ao_alerta(painel, "alerta detectado", 1)

        log_print.ok.assert_not_called()
        log_print.aviso.assert_not_called()
        painel._aba_status.set_info.assert_called_once_with(1, 0, 0, 0, 4)
        painel._aba_status._lbl_alertas.setText.assert_called_once_with(
            "Alertas: 1"
        )

    def test_analise_manual_continua_abrindo_saida_com_mensagem_de_progresso(self):
        log_print = SimpleNamespace(info=Mock())
        log = SimpleNamespace(info=Mock(), aviso=Mock())
        analisar = _carregar_metodo(
            "_analisar", {"log": log, "log_print": log_print}
        )
        painel = _painel_falso()
        painel._sac = SimpleNamespace(
            _indice=SimpleNamespace(_indexar_projeto_completo=Mock())
        )

        analisar(painel)

        log_print.info.assert_called_once_with(
            "Analisando projeto...", focar=True
        )
        painel._sac._indice._indexar_projeto_completo.assert_called_once_with()

    def test_erro_de_geracao_com_ia_pede_foco(self):
        log_print = SimpleNamespace(erro=Mock())
        log = SimpleNamespace(erro=Mock())
        ao_erro = _carregar_metodo(
            "_ao_docstrings_erro", {"log": log, "log_print": log_print}
        )
        painel = _painel_falso()

        ao_erro(painel, "falha do provedor de IA")

        log_print.erro.assert_called_once_with(
            "✗ Erro nas docstrings: falha do provedor de IA", focar=True
        )

    def test_log_print_nao_foca_sem_pedido_explicito(self):
        emitir = _carregar_metodo_log_print("_emitir")
        destino = SimpleNamespace(
            nova_saida=SimpleNamespace(emit=Mock()),
            status_msg=SimpleNamespace(emit=Mock()),
            pedido_foco=SimpleNamespace(emit=Mock()),
        )

        emitir(destino, "INFO", "mensagem de rotina", 5000)

        destino.nova_saida.emit.assert_called_once_with(
            "INFO", "12:00:00", "mensagem de rotina"
        )
        destino.status_msg.emit.assert_called_once_with("mensagem de rotina", 5000)
        destino.pedido_foco.emit.assert_not_called()

        emitir(destino, "ERRO", "erro da IA", 8000, True)

        destino.pedido_foco.emit.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
