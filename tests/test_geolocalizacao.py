"""Testes da busca dos bairros no Nominatim, com o Nominatim fictício do conftest.py."""

import pytest

from geolocalizacao import Municipio, Nominatim, buscar_lugar, extrair_termos
from tests.conftest import consultar_falso


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Dom Bosco, Matozinhos e Centro", [["dom bosco"], ["matozinhos"], ["centro"]]),
        ("São Pedro (Colônia do Marçal)", [["sao pedro", "colonia do marcal"]]),
        ("Bairros Guarda-Mor e Fábricas, entre outros", [["guarda-mor"], ["fabricas"]]),
        ("Todos os bairros", []),
        ("não se aplica", []),
        ("", []),
    ],
)
def test_extrair_termos(texto, esperado):
    assert extrair_termos(texto) == esperado


@pytest.mark.parametrize("termo", ["itapua", "bela vista", "das flores", "cidade x", "inexistente"])
def test_buscar_lugar_recusa_resultados_que_nao_sao_bairros_do_municipio(nominatim, termo):
    municipio = Municipio("Cidade X", "UF", -21.0, -44.0, (-21.2, -20.8, -44.2, -43.8), "relation/1")
    assert buscar_lugar(nominatim, termo, municipio) is None


def test_cache_evita_consultas_repetidas_ao_nominatim(tmp_path):
    chamadas = []

    def consultar(parametros):
        chamadas.append(parametros)
        return consultar_falso(parametros)

    arquivo = tmp_path / "cache.json"
    primeira_execucao = Nominatim(arquivo, consultar=consultar, intervalo=0)
    primeira_execucao.buscar(q="centro, Cidade X, UF")
    primeira_execucao.buscar(q="centro, Cidade X, UF")
    primeira_execucao.salvar()

    # Uma nova execução lê o cache do arquivo e não consulta de novo
    segunda_execucao = Nominatim(arquivo, consultar=consultar, intervalo=0)
    assert segunda_execucao.buscar(q="centro, Cidade X, UF")[0]["name"] == "Centro"
    assert len(chamadas) == 1
