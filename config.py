"""Leitura e validação do obesc.toml, que concentra tudo o que muda de uma
instituição para outra. Também define os caminhos dos arquivos de dados."""

import json
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from enderecos import normalizar

RAIZ = Path(__file__).resolve().parent
ARQUIVO_CONFIG = RAIZ / "obesc.toml"

# Arquivos de dados
PASTA_DADOS = RAIZ / "dados"
CSV_ACOES = PASTA_DADOS / "acoes_extensao.csv"  # saída do web_scraper.py
ARQUIVO_COLETA = PASTA_DADOS / "coleta.json"  # de onde vieram os dados (web_scraper.py e coordenadas.py)
CACHE_NOMINATIM = PASTA_DADOS / "cache_nominatim.json"  # respostas do OpenStreetMap
CSV_MAPA = PASTA_DADOS / "acoes_extensao_mapa.csv"  # saída do coordenadas.py, lida pelo app

COMANDO_COLETA = "uv run python web_scraper.py"
COMANDO_MAPA = "uv run python coordenadas.py"


class ErroConfig(Exception):
    """Erro no preenchimento do obesc.toml, com uma mensagem para o usuário."""


class ErroDados(Exception):
    """Dados ausentes, inválidos ou de outra configuração, com uma mensagem para o usuário."""


@dataclass(frozen=True)
class Config:
    sigla: str
    nome: str
    url_login: str
    ano: int
    municipio: str
    estado: str
    pausa: float
    navegador_visivel: bool
    titulo: str


def _ler(secao, nome_secao, chave, tipo):
    """Lê `chave` de uma seção do TOML, conferindo o tipo (todas as chaves são obrigatórias)."""
    if chave not in secao:
        raise ErroConfig(f"Falta a chave '{chave}' na seção [{nome_secao}] do obesc.toml.")
    valor = secao[chave]
    # bool é subclasse de int no Python, então só é aceito quando pedido
    if not isinstance(valor, tipo) or (isinstance(valor, bool) and tipo is not bool):
        raise ErroConfig(f"A chave '{chave}' da seção [{nome_secao}] do obesc.toml tem um tipo inválido.")
    return valor


def _ler_texto(secao, nome_secao, chave):
    """Lê uma chave de texto, sem espaços nas pontas, recusando texto vazio."""
    texto = _ler(secao, nome_secao, chave, str).strip()
    if not texto:
        raise ErroConfig(f"A chave '{chave}' da seção [{nome_secao}] do obesc.toml está vazia.")
    return texto


def carregar_config(caminho=ARQUIVO_CONFIG):
    """Lê o obesc.toml e devolve um Config validado (ou lança ErroConfig)."""
    caminho = Path(caminho)
    if not caminho.exists():
        raise ErroConfig(f"Arquivo de configuração não encontrado: {caminho}")
    try:
        with open(caminho, "rb") as f:
            dados = tomllib.load(f)
    except tomllib.TOMLDecodeError as erro:
        raise ErroConfig(f"O obesc.toml tem um erro de sintaxe: {erro}") from erro

    instituicao = dados.get("instituicao", {})
    coleta = dados.get("coleta", {})
    mapa = dados.get("mapa", {})

    ano = _ler(coleta, "coleta", "ano", int)
    if not 1900 <= ano <= 2100:
        raise ErroConfig(f"A chave 'ano' da seção [coleta] tem um ano inválido: {ano}.")
    pausa = float(_ler(coleta, "coleta", "pausa", (int, float)))
    if pausa < 0:
        raise ErroConfig("A chave 'pausa' da seção [coleta] não pode ser negativa.")

    return Config(
        sigla=_ler_texto(instituicao, "instituicao", "sigla"),
        nome=_ler_texto(instituicao, "instituicao", "nome"),
        url_login=_ler_texto(coleta, "coleta", "url_login"),
        ano=ano,
        municipio=_ler_texto(coleta, "coleta", "municipio"),
        estado=_ler_texto(coleta, "coleta", "estado"),
        pausa=pausa,
        navegador_visivel=_ler(coleta, "coleta", "navegador_visivel", bool),
        titulo=_ler_texto(mapa, "mapa", "titulo"),
    )


# Registro da coleta (dados/coleta.json)
#
# O web_scraper.py anota com qual configuração os dados foram coletados. O
# coordenadas.py anota que o mapa foi gerado a partir dessa coleta. Assim, o app
# só abre o mapa se os dados corresponderem ao obesc.toml atual: quem trocar a
# instituição, o ano, o município ou o estado precisa coletar de novo.


def _escrever_coleta(coleta):
    """Grava o registro da coleta em dados/coleta.json."""
    ARQUIVO_COLETA.parent.mkdir(parents=True, exist_ok=True)
    ARQUIVO_COLETA.write_text(json.dumps(coleta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def salvar_coleta(cfg, acoes):
    """Registra uma coleta nova (sem mapa gerado ainda)."""
    _escrever_coleta(
        {
            "sigla": cfg.sigla,
            "url_login": cfg.url_login,
            "ano": cfg.ano,
            "municipio": cfg.municipio,
            "estado": cfg.estado,
            "coletado_em": date.today().isoformat(),
            "acoes": acoes,
        }
    )


def registrar_mapa(marcadores):
    """Anota no registro da coleta que o CSV do mapa foi gerado a partir dela."""
    coleta = json.loads(ARQUIVO_COLETA.read_text(encoding="utf-8"))
    coleta["marcadores"] = marcadores
    _escrever_coleta(coleta)


def conferir_coleta(cfg):
    """Confere se há uma coleta feita com a configuração atual e devolve o registro dela."""
    if not ARQUIVO_COLETA.exists() or not CSV_ACOES.exists():
        raise ErroDados(f"Ainda não há ações coletadas na pasta dados/. Rode a coleta: {COMANDO_COLETA}")
    try:
        coleta = json.loads(ARQUIVO_COLETA.read_text(encoding="utf-8"))
        url, ano = coleta["url_login"], int(coleta["ano"])
        municipio, estado = str(coleta["municipio"]), str(coleta["estado"])
    except (ValueError, KeyError, TypeError) as erro:
        raise ErroDados(f"O arquivo dados/coleta.json está inválido. Rode a coleta de novo: {COMANDO_COLETA}") from erro

    diferencas = []
    if url != cfg.url_login:
        diferencas.append(f"SIGAA {url} (no obesc.toml: {cfg.url_login})")
    if ano != cfg.ano:
        diferencas.append(f"ano {ano} (no obesc.toml: {cfg.ano})")
    if normalizar(municipio) != normalizar(cfg.municipio) or normalizar(estado) != normalizar(cfg.estado):
        diferencas.append(f"município {municipio} em {estado} (no obesc.toml: {cfg.municipio} em {cfg.estado})")
    if diferencas:
        raise ErroDados(
            f"Os dados da pasta dados/ foram coletados com outra configuração: {', '.join(diferencas)}. "
            f"Rode a coleta de novo: {COMANDO_COLETA}"
        )
    return coleta


def conferir_dados(cfg):
    """Confere a coleta e se o mapa foi gerado a partir dela. Devolve o registro da coleta."""
    coleta = conferir_coleta(cfg)
    if "marcadores" not in coleta or not CSV_MAPA.exists():
        raise ErroDados(f"O mapa ainda não foi gerado a partir da última coleta. Rode: {COMANDO_MAPA}")
    return coleta
