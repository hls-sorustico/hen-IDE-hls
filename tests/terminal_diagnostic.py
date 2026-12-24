"""Interface isolada para testar os widgets reais de terminal da HEN-IDE.

Exemplos:
    python tests/terminal_diagnostic.py --diagnostics
    python tests/terminal_diagnostic.py --project D:/projeto --task-file D:/projeto/.hen/tarefas.json
    python tests/terminal_diagnostic.py --run-probe
"""

from __future__ import annotations

import argparse
import os
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _argumentos():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--task-file", type=Path)
    parser.add_argument("--run-file", type=Path)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument(
        "--run-probe",
        action="store_true",
        help="executa o fixture que produz saída durante a digitação",
    )
    parser.add_argument(
        "--diagnostics",
        nargs="?",
        const="1",
        metavar="JSONL",
        help="habilita registro local; sem caminho, grava em temp",
    )
    return parser.parse_args()


def main() -> int:
    args = _argumentos()
    if args.diagnostics is not None:
        os.environ["HEN_TERMINAL_DIAGNOSTICS"] = args.diagnostics

    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import QApplication, QMainWindow, QToolBar
        from _NUCLEO_.APP.terminal_tab_widget import TerminalTabWidget
    except ImportError as exc:
        print(
            "Não foi possível iniciar o diagnóstico real: "
            f"dependência ausente: {exc}",
            file=sys.stderr,
        )
        return 2

    app = QApplication.instance() or QApplication(sys.argv[:1])
    janela = QMainWindow()
    projeto = args.project.expanduser().resolve()
    janela.project_path = str(projeto) if projeto.is_dir() else ""
    janela.current_project_path = janela.project_path

    abas = TerminalTabWidget(parent=janela, terminal_host=janela)
    janela.terminal_tabs = abas
    janela.setCentralWidget(abas)

    shell = abas.add_new_terminal(
        modo="powershell",
        nome_aba="PTY interativo",
        project_path=janela.project_path or None,
    )
    run = abas.add_new_terminal(modo="saida", nome_aba="Run / QProcess")
    janela.run_widget = run

    barra = QToolBar("Diagnóstico de terminais", janela)
    janela.addToolBar(barra)
    acao_probe = QAction("Executar probe interativo", janela)
    acao_probe.triggered.connect(
        lambda: run.executar_python(
            str(ROOT / "tests" / "fixtures" / "terminal_interactive_probe.py"),
            args.python,
            janela.project_path or str(Path.cwd()),
        )
    )
    barra.addAction(acao_probe)
    if args.run_file:
        arquivo_run = args.run_file.expanduser().resolve()
        acao_arquivo = QAction(f"Executar {arquivo_run.name}", janela)
        acao_arquivo.triggered.connect(
            lambda: run.executar_python(
                str(arquivo_run),
                args.python,
                janela.project_path or str(arquivo_run.parent),
            )
        )
        barra.addAction(acao_arquivo)

    gerenciador = None
    if args.task_file:
        from CONFIGURA_.gerenciador_tarefas import GerenciadorTarefas

        gerenciador = GerenciadorTarefas(janela)
        gerenciador._tarefas_projeto = gerenciador._ler(
            str(args.task_file.expanduser().resolve())
        )
        gerenciador._registrar_shortcuts()
        menu_tarefas = janela.menuBar().addMenu("Tarefas reais")
        for tarefa in gerenciador._todos():
            atalho = tarefa.get("atalho", "")
            nome = tarefa.get("nome", "Tarefa")
            acao = QAction(f"{nome} [{atalho}]", janela)
            acao.triggered.connect(
                lambda checked=False, item=tarefa: gerenciador.executar(item)
            )
            menu_tarefas.addAction(acao)
        janela.task_manager = gerenciador

    estado = shell._pty_backend.diagnostico_estado()
    janela.setWindowTitle(
        "HEN-IDE — Diagnóstico isolado de terminais "
        f"({platform.platform()}; backend={estado['mode']})"
    )
    print(
        f"SO: {platform.platform()}\n"
        f"Python: {sys.version.split()[0]}\n"
        f"Backend: {estado['mode']}\n"
        f"Processo: {estado['resolved_command']} (pid={estado['pid']})\n"
        f"WinPTY: {estado['winpty_agent_path'] or 'não detectado'}\n"
        f"PowerShell: {estado['resolved_command'] if os.name == 'nt' else 'não é PowerShell neste SO'}\n"
        f"Diagnóstico JSONL: {os.environ.get('HEN_TERMINAL_DIAGNOSTICS', 'desativado')}",
        flush=True,
    )
    janela.resize(1100, 700)
    janela.show()

    if args.run_probe:
        QTimer.singleShot(
            500,
            lambda: run.executar_python(
                str(ROOT / "tests" / "fixtures" / "terminal_interactive_probe.py"),
                args.python,
                janela.project_path or str(Path.cwd()),
            ),
        )
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
