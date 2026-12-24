"""Tests for the opt-in terminal diagnostic recorder."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from COMPARTILHADO_ import terminal_diagnostics as diagnostics_module
from terminal_diagnostics import (
    extrair_controles_ansi,
    inicializar_rastro_ansi,
    registrar_evento,
    registrar_controles_ansi,
    registrar_evento_operacional,
)


class TerminalDiagnosticRecorderTests(unittest.TestCase):
    def test_ansi_trace_extracts_controls_without_terminal_text(self):
        controls, pending, inside_osc = extrair_controles_ansi(
            b"secret\x1b[2K\x1b[3D\x08\x7f\r\n"
        )

        self.assertEqual(
            controls,
            ["1b5b324b", "1b5b3344", "08", "7f", "0d", "0a"],
        )
        self.assertEqual(pending, b"")
        self.assertFalse(inside_osc)

    def test_ansi_trace_preserves_split_csi_and_ignores_osc_payload(self):
        first = extrair_controles_ansi(b"secret\x1b[2")
        second = extrair_controles_ansi(
            b"m\x1b]0;private\x1b[3D\x07\x1b[2K",
            first[1],
            first[2],
        )

        self.assertEqual(first, ([], b"\x1b[2", False))
        self.assertEqual(second, (["1b5b326d", "1b5b324b"], b"", False))

    def test_ansi_trace_is_created_in_app_logs_when_opted_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta_logs = Path(tmp) / "logs"
            with patch.dict(
                os.environ,
                {"HEN_TERMINAL_ANSI_TRACE": "1"},
                clear=True,
            ), patch("CONFIGURA_.PASTA_LOGS", str(pasta_logs)), patch(
                "CONFIGURA_.logs_arquivos_ativos",
                return_value=True,
            ), patch.object(
                diagnostics_module, "_ANSI_TRACE_PATH", None
            ), patch.object(
                diagnostics_module, "_ANSI_TRACE_INITIALIZED", False
            ):
                caminho = inicializar_rastro_ansi("session-1")
                registrar_controles_ansi("session-1", ["1b5b324b"])

            self.assertEqual(caminho, pasta_logs / "hen_terminal_ansi.jsonl")
            registros = [
                json.loads(linha)
                for linha in caminho.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(registros[0]["event"], "trace_started")
            self.assertEqual(registros[1]["session_id"], "session-1")
            self.assertEqual(registros[1]["controls_hex"], ["1b5b324b"])
            self.assertNotIn("text", registros[1])
            self.assertNotIn("command", registros[1])

    def test_ansi_trace_is_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(
            diagnostics_module, "_ANSI_TRACE_PATH", None
        ), patch.object(
            diagnostics_module, "_ANSI_TRACE_INITIALIZED", False
        ):
            self.assertIsNone(inicializar_rastro_ansi("session-1"))

    def test_diagnostics_environment_enables_ansi_trace_and_zero_disables_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta_logs = Path(tmp) / "logs"
            with patch.dict(
                os.environ, {"HEN_TERMINAL_DIAGNOSTICS": "1"}, clear=True
            ), patch("CONFIGURA_.PASTA_LOGS", str(pasta_logs)), patch(
                "CONFIGURA_.logs_arquivos_ativos", return_value=True
            ), patch.object(
                diagnostics_module, "_ANSI_TRACE_PATH", None
            ), patch.object(
                diagnostics_module, "_ANSI_TRACE_INITIALIZED", False
            ):
                caminho = inicializar_rastro_ansi("session-1")
            self.assertEqual(caminho, pasta_logs / "hen_terminal_ansi.jsonl")

            with patch.dict(
                os.environ, {"HEN_TERMINAL_DIAGNOSTICS": "0"}, clear=True
            ), patch.object(
                diagnostics_module, "_ANSI_TRACE_PATH", None
            ), patch.object(
                diagnostics_module, "_ANSI_TRACE_INITIALIZED", False
            ):
                self.assertIsNone(inicializar_rastro_ansi("session-1"))

    def test_ansi_trace_respects_disabled_file_logging_preference(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta_logs = Path(tmp) / "logs"
            with patch.dict(
                os.environ, {"HEN_TERMINAL_ANSI_TRACE": "1"}, clear=True
            ), patch(
                "CONFIGURA_.PASTA_LOGS",
                str(pasta_logs),
            ), patch(
                "CONFIGURA_.logs_arquivos_ativos",
                return_value=False,
            ), patch.object(
                diagnostics_module, "_ANSI_TRACE_PATH", None
            ), patch.object(
                diagnostics_module, "_ANSI_TRACE_INITIALIZED", False
            ):
                caminho = inicializar_rastro_ansi("session-1")
                registrar_controles_ansi("session-1", ["1b5b324b"])
            self.assertIsNone(caminho)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_legacy_import_works_without_project_root_on_sys_path(self):
        raiz = Path(__file__).resolve().parents[1]
        codigo = """
import sys
raiz = sys.argv[1]
sys.path.insert(0, raiz)
import COMPARTILHADO_
sys.path.remove(raiz)
from COMPARTILHADO_.terminal_diagnostics import registrar_evento as namespaced
from terminal_diagnostics import registrar_evento as legado
from COMPARTILHADO_ import terminal_diagnostics
assert namespaced is terminal_diagnostics.registrar_evento
assert legado is namespaced
assert "_MOTORES_.TERMINAIS" not in sys.modules
"""
        with tempfile.TemporaryDirectory() as cwd:
            subprocess.run(
                [sys.executable, "-c", codigo, str(raiz)],
                cwd=cwd,
                check=True,
                capture_output=True,
                text=True,
            )

    def test_recorder_is_disabled_without_environment_setting(self):
        with patch.dict(os.environ, {}, clear=True), tempfile.TemporaryDirectory() as tmp:
            with patch("tempfile.gettempdir", return_value=tmp):
                registrar_evento("pty", "write", text="must not be logged")
                with patch("LOG_.log.log") as logger:
                    logger.habilitado = True
                    registrar_evento_operacional(
                        "pty", "write", session_id="session-1"
                    )
                    logger.debug.assert_not_called()
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_operational_trace_logs_only_allowlisted_metadata(self):
        with patch.dict(
            os.environ, {"HEN_TERMINAL_DIAGNOSTICS": "1"}
        ), patch("LOG_.log.log") as logger:
            logger.habilitado = True
            registrar_evento_operacional(
                "pty",
                "write_request",
                session_id="session-1",
                trace_id="session-1:key:1",
                bytes_count=3,
                text="secret command",
                data_hex="736563726574",
                shadow_buffer="secret command",
            )

        payload = logger.debug.call_args.args[3]
        self.assertEqual(
            payload,
            {
                "session_id": "session-1",
                "trace_id": "session-1:key:1",
                "bytes_count": 3,
            },
        )

    @unittest.skipUnless(os.name == "posix", "teste requer descritores PTY POSIX")
    def test_pty_write_trace_correlates_task_without_logging_payload(self):
        origem = (
            Path(__file__).resolve().parents[1]
            / "_MOTORES_"
            / "TERMINAIS"
            / "pty_backend.py"
        )
        spec = importlib.util.spec_from_file_location(
            "hen_trace_pty_backend",
            origem,
        )
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        master_fd, slave_fd = os.openpty()
        parent = types.SimpleNamespace(
            _terminal_id="terminal-1",
            _task_trace_id="task-1",
            _terminal_write_source="task",
            _terminal_write_trace_id="task-1",
            _terminal_trace_event_id=None,
        )
        backend = modulo.PtyBackend(parent=parent)
        backend._mode = "posix_pty"
        backend._master_fd = master_fd
        try:
            with patch.object(modulo, "registrar_evento_operacional") as trace:
                self.assertEqual(backend.escrever(b"private command"), 15)

            request = next(
                chamada.kwargs
                for chamada in trace.call_args_list
                if chamada.args[1] == "write_request"
            )
            result = next(
                chamada.kwargs
                for chamada in trace.call_args_list
                if chamada.args[1] == "write_result"
            )
            self.assertEqual(request["task_id"], "task-1")
            self.assertEqual(request["trace_id"], "task-1")
            self.assertEqual(request["source"], "task")
            self.assertEqual(request["bytes_count"], 15)
            self.assertEqual(result["bytes_written"], 15)
            self.assertNotIn("text", request)
            self.assertNotIn("data_hex", request)
        finally:
            backend._master_fd = None
            os.close(master_fd)
            os.close(slave_fd)

    def test_recorder_appends_jsonl_to_requested_local_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "nested" / "diagnostics.jsonl"
            with patch.dict(
                os.environ,
                {"HEN_TERMINAL_DIAGNOSTICS": str(caminho)},
                clear=True,
            ):
                registrar_evento(
                    "pty",
                    "write",
                    session_id="session-1",
                    data_hex="706970",
                    text="pip",
                )
                registrar_evento(
                    "pty",
                    "read",
                    session_id="session-1",
                    text="pip",
                )

            registros = [
                json.loads(linha)
                for linha in caminho.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual([item["evento"] for item in registros], ["write", "read"])
            self.assertEqual(registros[0]["text"], "pip")
            self.assertEqual(registros[0]["session_id"], "session-1")

    @unittest.skipUnless(os.name == "posix", "teste requer PTY POSIX real")
    def test_real_posix_pty_records_input_and_process_echo(self):
        origem = (
            Path(__file__).resolve().parents[1]
            / "_MOTORES_"
            / "TERMINAIS"
            / "pty_backend.py"
        )
        spec = importlib.util.spec_from_file_location(
            "hen_live_diagnostic_pty_backend",
            origem,
        )
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        backend = modulo.PtyBackend()
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "pty-live.jsonl"
            try:
                with patch.dict(
                    os.environ,
                    {"HEN_TERMINAL_DIAGNOSTICS": str(caminho)},
                ):
                    backend.iniciar(
                        sys.executable,
                        [
                            "-u",
                            "-c",
                            "value=input(); print('PROCESS:'+value, flush=True)",
                        ],
                    )
                    self.assertEqual(backend.mode, "posix_pty")
                    backend.escrever(b"diagnostic-pty-input\n")

                    output = bytearray()
                    limite = time.monotonic() + 5
                    while time.monotonic() < limite and b"PROCESS:" not in output:
                        output.extend(backend.read_available())
                        time.sleep(0.02)
                    output.extend(backend.read_available())

                self.assertIn(b"diagnostic-pty-input", output)
                self.assertIn(b"PROCESS:diagnostic-pty-input", output)
                eventos = [
                    json.loads(linha)
                    for linha in caminho.read_text(encoding="utf-8").splitlines()
                ]
                self.assertTrue(
                    any(
                        item["componente"] == "pty"
                        and item["evento"] == "write"
                        and item["text"] == "diagnostic-pty-input\n"
                        for item in eventos
                    )
                )
                self.assertTrue(
                    any(
                        item["componente"] == "pty"
                        and item["evento"] == "read"
                        and "PROCESS:diagnostic-pty-input" in item["text"]
                        for item in eventos
                    )
                )
            finally:
                backend.encerrar_arvore()


if __name__ == "__main__":
    unittest.main()
