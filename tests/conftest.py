"""Configuração, dados e Nominatim fictícios para os testes.

Os testes não leem o obesc.toml, o .env nem a pasta dados/ de quem roda o
projeto e não acessam a internet. Eles conferem o código, não a configuração
de cada instituição, que o próprio programa já valida ao rodar.
"""

import pandas as pd
import pytest

import config
from config import Config, registrar_mapa, salvar_coleta
from enderecos import Local, montar_endereco
from geolocalizacao import Nominatim

# Configuração fictícia, a mesma descrita pelo toml de exemplo do test_config.py
CONFIG_TESTE = Config(
    sigla="UFX",
    nome="Universidade Federal X",
    url_login="https://sigaa.ufx.edu.br/sigaa/verTelaLogin.do",
    ano=2025,
    municipio="Cidade X",
    estado="Estado X",
    pausa=0.5,
    navegador_visivel=False,
    titulo="Ações de extensão da UFX",
)

# Ações fictícias, com os bairros onde foram realizadas (nome, latitude, longitude).
# A primeira tem dois bairros, então vira dois marcadores no mapa, mas conta como
# uma ação só. O município e o estado do endereço vêm da configuração.
ACOES_EXEMPLO = [
    {
        "codigo": "PJ001-2025",
        "titulo": "Horta comunitária",
        "tipo": "PROJETO",
        "situacao": "EM EXECUÇÃO",
        "unidade_proponente": "DEPARTAMENTO DE BIOLOGIA",
        "coordenador": "Pessoa A",
        "equipe": "Pessoa B;Pessoa C",
        "area_principal": "Meio Ambiente",
        "ods": "2 - Fome Zero e Agricultura Sustentável;15 - Vida Terrestre",
        "periodo_realizacao": "01/03/2025 a 30/11/2025",
        "bairros": [("Centro", -21.1356, -44.2617), ("Tejuco", -21.1290, -44.2480)],
    },
    {
        "codigo": "PG002-2025",
        "titulo": "Oficinas de leitura",
        "tipo": "PROGRAMA",
        "situacao": "CONCLUÍDA",
        "unidade_proponente": "DEPARTAMENTO DE LETRAS",
        "coordenador": "Pessoa D",
        "equipe": "",
        "area_principal": "Educação",
        "ods": "4 - Educação de Qualidade",
        "periodo_realizacao": "01/02/2025 a 31/12/2025",
        "bairros": [("Tejuco", -21.1290, -44.2480)],
    },
]


@pytest.fixture
def pasta_dados(tmp_path, monkeypatch):
    """Aponta os arquivos de dados para uma pasta temporária vazia e usa a configuração fictícia."""
    monkeypatch.setattr(config, "carregar_config", lambda: CONFIG_TESTE)
    monkeypatch.setattr(config, "CSV_ACOES", tmp_path / "acoes_extensao.csv")
    monkeypatch.setattr(config, "ARQUIVO_COLETA", tmp_path / "coleta.json")
    monkeypatch.setattr(config, "CSV_MAPA", tmp_path / "acoes_extensao_mapa.csv")
    return tmp_path


def gravar_exemplo(cfg):
    """Simula uma coleta feita com a configuração `cfg`, seguida da geração do mapa."""
    acoes, marcadores = [], []
    for exemplo in ACOES_EXEMPLO:
        acao = {chave: valor for chave, valor in exemplo.items() if chave != "bairros"}
        locais = [Local(bairro, cfg.municipio, cfg.estado) for bairro, _, _ in exemplo["bairros"]]
        acao["endereco"] = montar_endereco(locais)
        acoes.append(acao)
        for bairro, latitude, longitude in exemplo["bairros"]:
            marcadores.append({**acao, "bairro": bairro, "latitude": latitude, "longitude": longitude})

    pd.DataFrame(acoes).to_csv(config.CSV_ACOES, index=False)
    salvar_coleta(cfg, len(acoes))
    pd.DataFrame(marcadores).to_csv(config.CSV_MAPA, index=False)
    registrar_mapa(len(marcadores))


@pytest.fixture
def dados_exemplo(pasta_dados):
    """Pasta de dados temporária com as ações fictícias, coletadas com a configuração fictícia."""
    gravar_exemplo(CONFIG_TESTE)
    return pasta_dados


# Nominatim fictício: o município "Cidade X" (UF) e alguns lugares, pelo nome buscado
CIDADE_X = {
    "osm_type": "relation", "osm_id": 1, "lat": "-21.0", "lon": "-44.0", "name": "Cidade X",
    "category": "boundary", "addresstype": "city", "boundingbox": ["-21.2", "-20.8", "-44.2", "-43.8"],
    "address": {"city": "Cidade X", "state": "UF"},
}  # fmt: skip


def lugar(osm_id, nome, categoria="place", tipo="suburb", cidade="Cidade X"):
    return {
        "osm_type": "node", "osm_id": osm_id, "lat": "-21.01", "lon": "-44.01", "name": nome,
        "category": categoria, "addresstype": tipo, "address": {"suburb": nome, "city": cidade},
    }  # fmt: skip


RESPOSTAS = {
    "centro": [lugar(10, "Centro")],
    "tejuco": [lugar(11, "Tejuco")],
    "matozinhos": [lugar(12, "Matosinhos")],
    "matosinhos": [lugar(12, "Matosinhos")],
    # Loja com o nome buscado: não é bairro
    "itapua": [lugar(13, "Itapuã Calçados", categoria="shop", tipo="shop")],
    # Bairro com o mesmo nome em outra cidade
    "bela vista": [lugar(14, "Bela Vista", cidade="Cidade Y")],
    # Rua com o nome buscado
    "das flores": [lugar(15, "Rua das Flores", categoria="highway", tipo="road")],
}


def consultar_falso(parametros):
    if "city" in parametros:
        return [CIDADE_X] if parametros["city"] == "Cidade X" else []
    return RESPOSTAS.get(parametros["q"].split(",")[0], [])


@pytest.fixture
def nominatim(tmp_path):
    """Nominatim com as respostas fictícias acima, sem internet e sem espera entre consultas."""
    return Nominatim(tmp_path / "cache.json", consultar=consultar_falso, intervalo=0)
