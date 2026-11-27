"""Testes da leitura do obesc.toml, com arquivos fictícios."""

import pytest

from config import ErroConfig, carregar_config
from tests.conftest import CONFIG_TESTE

COMPLETO = """
[instituicao]
sigla = "UFX"
nome = "Universidade Federal X"

[coleta]
url_login = "https://sigaa.ufx.edu.br/sigaa/verTelaLogin.do"
municipio = "Cidade X"
estado = "Estado X"
ano = 2025
pausa = 0.5
navegador_visivel = false

[mapa]
titulo = "Ações de extensão da UFX"
"""

CHAVES = ["sigla", "nome", "url_login", "municipio", "estado", "ano", "pausa", "navegador_visivel", "titulo"]


def escrever(tmp_path, conteudo):
    caminho = tmp_path / "obesc.toml"
    caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def sem_chave(chave):
    return "\n".join(linha for linha in COMPLETO.splitlines() if not linha.startswith(f"{chave} ="))


def test_le_todas_as_chaves(tmp_path):
    assert carregar_config(escrever(tmp_path, COMPLETO)) == CONFIG_TESTE


@pytest.mark.parametrize("chave", CHAVES)
def test_todas_as_chaves_sao_obrigatorias(tmp_path, chave):
    with pytest.raises(ErroConfig, match=f"Falta a chave '{chave}'"):
        carregar_config(escrever(tmp_path, sem_chave(chave)))


@pytest.mark.parametrize(
    "trocar, por, mensagem",
    [
        ("ano = 2025", 'ano = "2025"', "'ano' .* tipo inválido"),
        ('municipio = "Cidade X"', 'municipio = ["Cidade X"]', "'municipio' .* tipo inválido"),
        ('municipio = "Cidade X"', 'municipio = ""', "'municipio' .* vazia"),
        ("navegador_visivel = false", "navegador_visivel = 1", "'navegador_visivel' .* tipo inválido"),
        ("pausa = 0.5", "pausa =", "erro de sintaxe"),
    ],
)
def test_valores_invalidos(tmp_path, trocar, por, mensagem):
    with pytest.raises(ErroConfig, match=mensagem):
        carregar_config(escrever(tmp_path, COMPLETO.replace(trocar, por)))
