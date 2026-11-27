"""App Streamlit com o mapa interativo das ações de extensão.

Lê dados/acoes_extensao_mapa.csv (gerado pelo coordenadas.py) e o obesc.toml.
Só abre o mapa se os dados tiverem sido coletados com o obesc.toml atual
(conferido em dados/coleta.json) e se o CSV do mapa for válido.

Uso:
    uv run streamlit run main.py
"""

from datetime import date
from html import escape

import branca
import folium
import pandas as pd
import streamlit as st
from folium.plugins import Fullscreen, OverlappingMarkerSpiderfier
from jinja2 import Template
from streamlit_folium import st_folium

from config import COMANDO_MAPA, CSV_MAPA, ErroConfig, ErroDados, carregar_config, conferir_dados
from enderecos import formatar_local, separar_locais
from geolocalizacao import BAIRRO_OUTROS

# Código-fonte exibido no app, como pede a licença AGPL-3.0 (seção 13): quem
# publicar uma versão modificada deve apontar este link para o código dela.
URL_CODIGO_FONTE = "https://github.com/MasterTJ123/OBESC"

# Créditos da localização dos bairros: o serviço de busca (Nominatim) e os
# dados que ele usa (OpenStreetMap, cuja licença ODbL pede a atribuição)
URL_NOMINATIM_SITE = "https://nominatim.org"
URL_OSM_DIREITOS = "https://www.openstreetmap.org/copyright"

# Obs: Os ícones vêm do Glyphicons ou do Font Awesome. O Font Awesome precisa de prefix="fa".

# Filtros de colunas com um valor por linha: (rótulo, coluna, placeholder).
FILTROS_SIMPLES = [
    ("Bairro", "bairro", "Selecione um ou mais bairros"),
    ("Unidade Proponente", "unidade_proponente", "Selecione uma ou mais unidades"),
    ("Área Principal", "area_principal", "Selecione uma ou mais áreas"),
]

# Campos exibidos no popup: (rótulo, coluna). Colunas com listas usam ';'.
CAMPOS_POPUP = [
    ("Código", "codigo"),
    ("Tipo", "tipo"),
    ("Situação", "situacao"),
    ("Unidade Proponente", "unidade_proponente"),
    ("Coordenador", "coordenador"),
    ("Equipe", "equipe"),
    ("Área Principal", "area_principal"),
    ("ODS Relacionados", "ods"),
    ("Período de Realização", "periodo_realizacao"),
]


def separar_lista(texto):
    """Separa uma coluna do tipo lista (itens separados por ';')."""
    if not isinstance(texto, str):
        return []
    return [item.strip() for item in texto.split(";") if item.strip()]


def ordem_ods(ods):
    """Ordena os ODS pelo número ('4 - Educação de Qualidade' -> 4)."""
    numero = ods.split(" - ")[0]
    return (0, int(numero), ods) if numero.isdigit() else (1, 0, ods)


# Colunas que o CSV do mapa precisa ter
COLUNAS_MAPA = [
    "codigo", "titulo", "tipo", "situacao", "unidade_proponente", "coordenador", "equipe",
    "area_principal", "ods", "periodo_realizacao", "endereco", "bairro", "latitude", "longitude",
]  # fmt: skip


@st.cache_data
def carregar_dados(caminho, modificado_em):
    """Lê e valida o CSV do mapa (cacheado entre reruns, relido se o arquivo mudar).

    Lança ErroDados se o arquivo estiver vazio, sem colunas ou com coordenadas
    inválidas.
    """
    invalido = f"O arquivo dados/{caminho.name} está inválido"
    refazer = f"Gere-o de novo: {COMANDO_MAPA}"
    try:
        df = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as erro:
        raise ErroDados(f"{invalido}. {refazer}") from erro

    faltando = [c for c in COLUNAS_MAPA if c not in df]
    if faltando:
        raise ErroDados(f"{invalido}: faltam as colunas {', '.join(faltando)}. {refazer}")
    if df.empty:
        raise ErroDados(f"{invalido}: não tem nenhuma ação. {refazer}")

    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    if not (df["latitude"].between(-90, 90).all() and df["longitude"].between(-180, 180).all()):
        raise ErroDados(f"{invalido}: há coordenadas vazias ou fora do intervalo válido. {refazer}")
    return df


def aplicar_filtros(df):
    """Desenha os filtros na sidebar e devolve o dataframe filtrado.

    Convenção: filtro vazio não filtra (mostra tudo). Filtros diferentes
    combinam com E (todas as condições ao mesmo tempo).
    """
    st.sidebar.header("Filtros")

    selecoes = {}
    for label, coluna, placeholder in FILTROS_SIMPLES:
        opcoes = sorted({v for v in df[coluna] if v}, key=str.lower)
        # Um filtro com uma opção só não ajuda e fica oculto
        if len(opcoes) > 1:
            selecoes[coluna] = st.sidebar.multiselect(label, options=opcoes, placeholder=placeholder)

    ods_disponiveis = sorted({ods for texto in df["ods"] for ods in separar_lista(texto)}, key=ordem_ods)
    ods_selecionados = st.sidebar.multiselect(
        "ODS",
        options=ods_disponiveis,
        placeholder="Selecione um ou mais ODS",
    )

    for coluna, escolhidos in selecoes.items():
        if escolhidos:
            df = df[df[coluna].isin(escolhidos)]

    if ods_selecionados:
        selecionados = set(ods_selecionados)
        df = df[df["ods"].map(lambda t: bool(selecionados & set(separar_lista(t))))]

    return df


def construir_popup(acao):
    """Monta o HTML do popup de uma ação (com os textos escapados)."""
    secoes = []
    for rotulo, coluna in CAMPOS_POPUP:
        itens = separar_lista(acao.get(coluna, ""))
        # Código provisório de ação ainda não numerada (ex.: 'PJxxx-2025')
        if coluna == "codigo" and any("xxx" in i.lower() for i in itens):
            continue
        if itens:
            secoes.append(f"<p><strong>{rotulo}:</strong><br>{'<br>'.join(escape(i) for i in itens)}</p>")

    locais = [formatar_local(local) for local in separar_locais(acao["endereco"])]
    if locais:
        secoes.append(f"<p><strong>Local de Realização:</strong><br>{'<br>'.join(escape(l) for l in locais)}</p>")

    return f"""
    <div style="font-family: Arial, sans-serif; font-size: 14px; max-height: 280px; overflow-y: auto;">
        <h2 style="color:#2c3e50; margin-bottom:5px;">{escape(acao["titulo"])}</h2>
        {"".join(secoes)}
    </div>
    """


class SpiderfierCentralizado(OverlappingMarkerSpiderfier):
    """OverlappingMarkerSpiderfier que aproxima e centraliza o mapa ao abrir uma "aranha".

    Ao clicar em marcadores sobrepostos, antes de espalhá-los, o mapa aproxima
    (com animação) até o zoom em que a aranha daquele ponto cabe sem encostar
    nos marcadores de outros pontos. O tamanho da aranha, em pixels, é
    calculado com as mesmas fórmulas do plugin (círculo até 8 marcadores,
    espiral a partir de 9). Depois de aberta, o mapa desliza para centralizá-la.
    """

    _template = Template(
        """
        {% macro script(this, kwargs) %}
        (function () {
            try {
                var mapa = {{ this._parent.get_name() }};
                var oms = new OverlappingMarkerSpiderfier(mapa, {{ this.options|tojson }});
                var ZOOM_MAXIMO = 18;
                var MARGEM = 40;  // pixels livres entre a aranha e o marcador vizinho

                // Raio, em pixels, da aranha com n marcadores
                function raioDaAranha(n) {
                    if (n < 2) return 0;
                    var centro = L.point(0, 0);
                    var pontos = n >= oms.circleSpiralSwitchover
                        ? oms.generatePtsSpiral(n, centro)
                        : oms.generatePtsCircle(n, centro);
                    return Math.max.apply(null, pontos.map(function (p) { return p.distanceTo(centro); }));
                }

                var abrirAranha = oms.spiderListener;
                oms.spiderListener = function (marcador) {
                    if (marcador._omsData == null) {
                        var zoom = mapa.getZoom();
                        var ponto = mapa.project(marcador._posicaoOriginal, zoom);
                        var noMesmoPonto = 0, vizinhoMaisProximo = Infinity;
                        oms.getMarkers().forEach(function (m) {
                            if (!mapa.hasLayer(m)) return;
                            var distancia = ponto.distanceTo(mapa.project(m._posicaoOriginal, zoom));
                            if (distancia < 0.5) noMesmoPonto++;
                            else vizinhoMaisProximo = Math.min(vizinhoMaisProximo, distancia);
                        });
                        var sobreposto = noMesmoPonto > 1 || vizinhoMaisProximo < oms.nearbyDistance;
                        var necessario = raioDaAranha(noMesmoPonto) + MARGEM;
                        if (sobreposto && isFinite(vizinhoMaisProximo) && vizinhoMaisProximo < necessario) {
                            // Cada nível de zoom dobra as distâncias na tela
                            var novoZoom = Math.min(ZOOM_MAXIMO,
                                Math.ceil(zoom + Math.log2(necessario / vizinhoMaisProximo)));
                            if (novoZoom > zoom) {
                                mapa.closePopup();
                                mapa.stop();  // encerra antes qualquer animação em andamento
                                mapa.setView(marcador._posicaoOriginal, novoZoom, {animate: true});
                                // Depois do zoom, abre a aranha (ou o popup, se o marcador
                                // ficou sozinho)
                                mapa.once('zoomend', function () {
                                    setTimeout(function () {
                                        oms.spiderListener(marcador);
                                        if (marcador._omsData == null) marcador.openPopup();
                                    }, 50);
                                });
                                return oms;
                            }
                        }
                    }
                    return abrirAranha.call(oms, marcador);
                };

                oms.addListener('spiderfy', function (marcadores) {
                    mapa.closePopup();
                    var limites = L.latLngBounds(marcadores.map(function (m) { return m.getLatLng(); }));
                    mapa.panTo(limites.getCenter(), {animate: true, duration: 0.5});
                });

                // Ao abrir o popup de uma ação, desliza o mapa até o popup ficar no
                // centro da tela. Interrompe o ajuste padrão do Leaflet (que só
                // empurra o popup para dentro da tela) e mede o popup já desenhado.
                mapa.on('popupopen', function (evento) {
                    var popup = evento.popup.getElement();
                    if (!popup) return;
                    mapa.stop();
                    var caixa = popup.getBoundingClientRect();
                    var caixaMapa = mapa.getContainer().getBoundingClientRect();
                    var centroPopup = L.point(caixa.left + caixa.width / 2 - caixaMapa.left,
                                              caixa.top + caixa.height / 2 - caixaMapa.top);
                    var deslocamento = centroPopup.subtract(mapa.getSize().divideBy(2));
                    mapa.panBy(deslocamento, {animate: true, duration: 0.5});
                });
                {%- for marker in this.markers %}
                    {{ marker.get_name() }}._posicaoOriginal = L.latLng({{ marker.get_name() }}.getLatLng());
                    oms.addMarker({{ marker.get_name() }});
                {%- endfor %}
            } catch (error) {
                console.error('Erro ao iniciar o OverlappingMarkerSpiderfier:', error);
            }
        })();
        {% endmacro %}
        """
    )


def limites_do_mapa(df):
    """Cantos sudoeste e nordeste que enquadram todos os marcadores."""
    return [
        [float(df["latitude"].min()), float(df["longitude"].min())],
        [float(df["latitude"].max()), float(df["longitude"].max())],
    ]


def construir_mapa(df, limites):
    """Cria o mapa Folium com um marcador por ação e lugar, enquadrado nos limites."""
    m = folium.Map(tiles="OpenStreetMap")
    # max_zoom evita aproximar demais quando há um lugar só
    m.fit_bounds(limites, padding=(30, 30), max_zoom=15)

    Fullscreen(position="topleft", force_separate_button=False).add_to(m)

    for _, acao in df.iterrows():
        iframe = branca.element.IFrame(html=construir_popup(acao), width="500", height="300")
        popup = folium.Popup(iframe, max_width=500)
        if acao["bairro"] == BAIRRO_OUTROS:
            # Local não identificado: marcador cinza no centro do município
            icone = folium.Icon(icon="question", prefix="fa", color="gray")
        else:
            icone = folium.Icon(icon="university", prefix="fa", color="blue")
        folium.Marker(
            location=(acao["latitude"], acao["longitude"]),
            popup=popup,
            tooltip=acao["bairro"],
            lazy=True,
            icon=icone,
        ).add_to(m)

    SpiderfierCentralizado().add_to(m)
    return m


def contar_acoes(df):
    """Quantidade de ações distintas (uma ação pode ter marcadores em vários bairros).

    O código sozinho não basta: o SIGAA mostra um código provisório repetido
    (ex.: 'PJxxx-2025') para as ações que ainda não foram numeradas.
    """
    return len(df.drop_duplicates(subset=["codigo", "titulo", "coordenador", "periodo_realizacao"]))


def data_da_coleta(coleta):
    """Data da coleta (gravada pelo web_scraper.py em dados/coleta.json) no formato dd/mm/aaaa."""
    try:
        return date.fromisoformat(coleta["coletado_em"]).strftime("%d/%m/%Y")
    except (KeyError, TypeError, ValueError):
        return None


def executar_app():
    """Monta a página: título, conferência dos dados, filtros, resumo, mapa e rodapé."""
    try:
        cfg = carregar_config()
    except ErroConfig as erro:
        st.error(f"Erro no obesc.toml: {erro}")
        st.stop()

    st.set_page_config(page_title=cfg.titulo, layout="wide")
    st.title(cfg.titulo, anchor=False)  # sem o ícone de link ao lado do título

    # O mapa só é montado com dados coletados para a configuração atual
    try:
        coleta = conferir_dados(cfg)
        df_completo = carregar_dados(CSV_MAPA, CSV_MAPA.stat().st_mtime)
    except ErroDados as erro:
        st.error(str(erro))
        st.stop()

    df = aplicar_filtros(df_completo)

    # Ordem da página: título, resumo, mapa e fontes.
    st.markdown(
        f"**Ano:** {cfg.ano} · **Município:** {cfg.municipio} ({cfg.estado}) · "
        f"**Ações exibidas:** {contar_acoes(df)} de {contar_acoes(df_completo)}"
    )
    st_folium(
        # Enquadra o mapa nas ações exibidas (em todas, se o filtro não deixar nenhuma)
        construir_mapa(df, limites_do_mapa(df if not df.empty else df_completo)),
        use_container_width=True,
        height=600,
        returned_objects=[],
    )
    # Rodapé: um crédito por coluna, com o título em cima (empilham em telas estreitas)
    dados, bairros, codigo = st.columns(3, gap="medium")
    coletados_em = data_da_coleta(coleta)
    coletados_em = f", coletados em {coletados_em}" if coletados_em else ""
    dados.caption(f":material/database: **Dados**  \nSIGAA da {cfg.nome} ({cfg.sigla}){coletados_em}")
    bairros.caption(
        f":material/location_on: **Localização dos bairros**  \n"
        f"[Nominatim]({URL_NOMINATIM_SITE}), com dados do [OpenStreetMap]({URL_OSM_DIREITOS})"
    )
    codigo.caption(f":material/code: **Código-fonte**  \n[GitHub]({URL_CODIGO_FONTE}), licença AGPL-3.0")


# O Streamlit executa este arquivo como __main__. Importá-lo (nos testes) não monta a página.
if __name__ == "__main__":
    executar_app()
