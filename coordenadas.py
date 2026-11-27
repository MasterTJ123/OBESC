"""Localiza o bairro de cada ação de extensão e gera dados/acoes_extensao_mapa.csv,
que é o arquivo lido pelo app do mapa.

Os bairros são localizados automaticamente com o Nominatim (OpenStreetMap),
como explicado no geolocalizacao.py. As ações cujo local não é identificado (campo vazio,
"todos os bairros", nome não encontrado...) ficam no grupo "Outros", com o
marcador no centro do município.

Este script roda sozinho no fim do web_scraper.py. Rode-o à mão só para gerar
o mapa de novo sem repetir a coleta.

Uso:
    uv run python coordenadas.py
"""

import sys
from urllib.error import URLError

import pandas as pd

from config import (
    CACHE_NOMINATIM,
    CSV_ACOES,
    CSV_MAPA,
    RAIZ,
    ErroConfig,
    ErroDados,
    carregar_config,
    conferir_coleta,
    registrar_mapa,
)
from enderecos import esta_em, separar_locais
from geolocalizacao import (
    BAIRRO_OUTROS,
    Lugar,
    Nominatim,
    buscar_lugar,
    extrair_termos,
    localizar_municipio,
    mais_parecido,
)


def _buscar_grupo(alternativas, resolvidos, nominatim, municipio, progresso):
    """Busca as alternativas de um nome em ordem, até achar um lugar.

    Cada resultado (Lugar ou None) é guardado em `resolvidos`, para que um
    nome nunca seja buscado duas vezes.
    """
    for termo in alternativas:
        if termo not in resolvidos:
            progresso(f"Bairro: {termo}")
            resolvidos[termo] = buscar_lugar(nominatim, termo, municipio)
        if resolvidos[termo] is not None:
            return


def _lugar_do_grupo(alternativas, resolvidos):
    """O lugar da primeira alternativa identificada, ou None."""
    return next((resolvidos[termo] for termo in alternativas if resolvidos.get(termo)), None)


def gerar_mapa(acoes, nominatim, nome_municipio, estado, progresso=None):
    """Gera uma linha por ação e lugar, só com os locais no município e estado informados.

    Lança ErroDados se o município não for encontrado no OpenStreetMap.
    """
    progresso = progresso or (lambda _: None)
    colunas = [*acoes.columns, "bairro", "latitude", "longitude"]

    # 1) Nomes de lugares de cada local da ação no município. Cada local vira
    #    uma lista de grupos. Cada grupo é uma lista de alternativas, tentadas
    #    em ordem (veja extrair_termos): 'Centro e Tejuco' -> [['centro'], ['tejuco']]
    grupos_por_acao = []  # (ação, [grupos do 1º local, grupos do 2º local, ...])
    todos_os_grupos = []
    for acao in acoes.to_dict("records"):
        locais = [local for local in separar_locais(acao["endereco"]) if esta_em(local, nome_municipio, estado)]
        grupos_dos_locais = [extrair_termos(local.bairro) for local in locais]
        grupos_por_acao.append((acao, grupos_dos_locais))
        for grupos in grupos_dos_locais:
            todos_os_grupos += grupos
    if not any(grupos_dos_locais for _, grupos_dos_locais in grupos_por_acao):
        return pd.DataFrame(columns=colunas)

    # 2) O município no OpenStreetMap
    progresso(f"Município: {nome_municipio} ({estado})")
    municipio = localizar_municipio(nominatim, nome_municipio, estado)
    if municipio is None:
        raise ErroDados(f"O município '{nome_municipio}' ({estado}) não foi encontrado no OpenStreetMap.")
    outros = Lugar(BAIRRO_OUTROS, municipio.latitude, municipio.longitude, "outros")

    # 3) Busca de cada nome no município (cada nome é buscado uma vez só)
    resolvidos = {}  # nome -> Lugar, ou None se não foi encontrado
    for alternativas in todos_os_grupos:
        _buscar_grupo(alternativas, resolvidos, nominatim, municipio, progresso)

    # 4) Nomes não encontrados (erros de digitação): agrupa com um lugar de nome parecido
    encontrados = {lugar.osm: lugar for lugar in resolvidos.values() if lugar is not None}.values()
    for termo, lugar in list(resolvidos.items()):
        if lugar is None:
            resolvidos[termo] = mais_parecido(termo, encontrados)

    # 5) Uma linha (marcador) por ação e lugar
    linhas = []
    for acao, grupos_dos_locais in grupos_por_acao:
        lugares = {}  # osm -> Lugar: a mesma ação duas vezes no mesmo lugar vira um marcador só
        for grupos in grupos_dos_locais:
            do_local = [_lugar_do_grupo(alternativas, resolvidos) for alternativas in grupos]
            achados = [lugar for lugar in do_local if lugar is not None]
            # Local sem nenhum lugar identificado: marcador em "Outros"
            for lugar in achados or [outros]:
                lugares.setdefault(lugar.osm, lugar)
        for lugar in lugares.values():
            linhas.append({**acao, "bairro": lugar.nome, "latitude": lugar.latitude, "longitude": lugar.longitude})

    return pd.DataFrame(linhas, columns=colunas)


def _mostrar_progresso(texto):
    """Escreve o passo atual sempre na mesma linha do terminal, apagando o anterior.

    '\\r' volta o cursor ao início da linha e '\\033[K' apaga o resto dela.
    """
    print(f"\r\033[K  {texto}", end="", flush=True)


def gerar_csv_mapa():
    """Gera o CSV do mapa a partir do CSV das ações. Encerra o programa em caso de erro."""
    try:
        cfg = carregar_config()
        # As ações precisam ter sido coletadas com o obesc.toml atual
        conferir_coleta(cfg)
    except (ErroConfig, ErroDados) as erro:
        sys.exit(f"Erro: {erro}")

    acoes = pd.read_csv(CSV_ACOES, dtype=str, keep_default_na=False)
    nominatim = Nominatim(CACHE_NOMINATIM)
    print("Localizando os bairros no OpenStreetMap (só os nomes novos são consultados, um por segundo)...")
    try:
        df_mapa = gerar_mapa(acoes, nominatim, cfg.municipio, cfg.estado, progresso=_mostrar_progresso)
    except ErroDados as erro:
        sys.exit(f"\nErro: {erro}")
    except (URLError, TimeoutError) as erro:
        sys.exit(f"\nErro ao consultar o Nominatim (OpenStreetMap): {erro}. Confira a internet e rode de novo.")
    finally:
        nominatim.salvar()
        print("\r\033[K", end="")

    if df_mapa.empty:
        sys.exit(f"Erro: nenhuma ação coletada é de '{cfg.municipio}' ({cfg.estado}). Rode a coleta de novo.")

    df_mapa.to_csv(CSV_MAPA, index=False, encoding="utf-8")
    registrar_mapa(len(df_mapa))
    outros = df_mapa["bairro"] == BAIRRO_OUTROS
    print(
        f"{len(df_mapa)} marcadores salvos em {CSV_MAPA.relative_to(RAIZ)}: "
        f"{(~outros).sum()} em {df_mapa.loc[~outros, 'bairro'].nunique()} lugares identificados e "
        f"{outros.sum()} em \"{BAIRRO_OUTROS}\" (local não identificado). "
        f"Consultas novas ao Nominatim: {nominatim.consultas}."
    )


if __name__ == "__main__":
    gerar_csv_mapa()
    print("Próximo passo: uv run streamlit run main.py")
