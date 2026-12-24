"""Outline leve de seletores e grupos CSS/SCSS."""

import re


_RE_COMENTARIO = re.compile(r"/\*.*?\*/", re.DOTALL)
_RE_ESPACOS = re.compile(r"\s+")


def analisar_css(codigo: str) -> list[dict]:
    """Retorna regras CSS em árvore sem bloquear com análise sintática pesada."""
    sem_comentarios = _RE_COMENTARIO.sub(
        lambda match: "\n" * match.group(0).count("\n"),
        codigo,
    )
    itens: list[dict] = []
    pilha: list[dict] = []
    cabecalhos: list[str] = []

    for numero, linha in enumerate(sem_comentarios.splitlines(), 1):
        cabecalho, separador, _resto = linha.partition("{")
        if separador:
            partes = [
                parte.strip()
                for parte in (*cabecalhos, cabecalho)
                if parte.strip()
            ]
            nome = _RE_ESPACOS.sub(" ", " ".join(partes)).strip()
            cabecalhos.clear()
            if nome:
                grupo = nome.startswith("@")
                item: dict = {
                    "tipo": "grupo" if grupo else "seletor",
                    "nome": nome,
                    "linha": numero,
                    "filhos": [],
                }
                (pilha[-1]["filhos"] if pilha else itens).append(item)
                if linha.count("{") > linha.count("}"):
                    pilha.append(item)
        elif "}" in linha:
            cabecalhos.clear()
        elif linha.strip() and not linha.lstrip().startswith("@") and (
            not pilha or pilha[-1]["tipo"] == "grupo"
        ):
            cabecalhos.append(linha.strip())

        fechamentos = linha.count("}")
        while fechamentos and pilha:
            pilha.pop()
            fechamentos -= 1

    return itens
