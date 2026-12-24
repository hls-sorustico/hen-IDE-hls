"""Ajuda do SAC — Sistema de Análise e Conhecimento."""

from COMPARTILHADO_.ajuda.atalhos import tecla_de
from CONFIGURA_.gerenciador_tema import tema_global


def texto() -> str:
    destaque = tema_global().cor("grafo.no_texto", "#4ec994")
    atalho_json = tecla_de("ide::AbrirConfiguracoesSAC")
    atalho_cabecalhos = tecla_de("sac::AtualizarCabecalhos")
    atalho_formatar = tecla_de("sac::FormatarProjeto")
    return f"""
<h3 style='color:{destaque}'>SAC — Sistema de Análise e Conhecimento</h3>
<ul>
  <li><b>Projeto:</b> analisa a estrutura e mostra índice, árvore e alertas.</li>
  <li><b>Cabeçalhos:</b> atualize os cabeçalhos configurados com
      <code>{atalho_cabecalhos}</code>.</li>
  <li><b>Formatação do projeto:</b> formate os arquivos do projeto com
      <code>{atalho_formatar}</code>.</li>
  <li><b>Documentação:</b> gere documentos, README e docstrings quando quiser;
      ações de IA só rodam quando solicitadas.</li>
  <li><b>Configurações:</b> ajuste extensões, itens ignorados e limites no
      Explorer inferior; salve pelo Explorer ou edite o JSON no editor.</li>
  <li><b>JSON do SAC:</b> abra <code>sac.json</code> e o Explorer vinculado com
      <code>{atalho_json}</code>.</li>
</ul>
<p>Os dados do projeto ficam em <code>.hen/sac/</code>. O SAC não sobrescreve
as notas nem as decisões do usuário.</p>
"""
