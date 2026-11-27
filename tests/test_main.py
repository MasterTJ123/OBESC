"""Testes do app (main.py), sem abrir o navegador, com a configuração e os dados fictícios do conftest.py."""

import dataclasses

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import config
from config import RAIZ
from main import construir_popup
from tests.conftest import CONFIG_TESTE, gravar_exemplo


def rodar_app():
    app = AppTest.from_file(str(RAIZ / "main.py"), default_timeout=60)
    app.run()
    assert not app.exception, app.exception
    return app


def test_app_abre_o_mapa_e_filtra(dados_exemplo):
    app = rodar_app()
    assert not app.error
    resumo = app.markdown[0].value
    assert "**Ano:** 2025 · **Município:** Cidade X (Estado X)" in resumo
    assert "**Ações exibidas:** 2 de 2" in resumo
    unidade = next(m for m in app.sidebar.multiselect if m.label == "Unidade Proponente")
    app = unidade.select("DEPARTAMENTO DE LETRAS").run()
    assert "**Ações exibidas:** 1 de 2" in app.markdown[0].value


@pytest.mark.parametrize(
    "preparar, mensagem",
    [
        # Nenhuma coleta feita
        (lambda: None, "Ainda não há ações coletadas"),
        # Coleta feita com outro município no obesc.toml
        (lambda: gravar_exemplo(dataclasses.replace(CONFIG_TESTE, municipio="Cidade Y")), "outra configuração"),
    ],
    ids=["sem_coleta", "outro_municipio"],
)
def test_app_recusa_dados_que_nao_correspondem_ao_obesc_toml(pasta_dados, preparar, mensagem):
    preparar()
    app = rodar_app()
    assert mensagem in app.error[0].value
    assert not app.markdown  # o resumo e o mapa não são montados


def test_popup_escapa_html_vindo_do_sigaa(dados_exemplo):
    acao = pd.read_csv(config.CSV_MAPA, keep_default_na=False).iloc[0].copy()
    acao["titulo"] = "<script>alert(1)</script>"
    html = construir_popup(acao)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
