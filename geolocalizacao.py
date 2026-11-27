"""Localização automática dos bairros com o Nominatim, o serviço de busca de
endereços do OpenStreetMap (https://nominatim.openstreetmap.org).

O bairro é um campo de texto livre no SIGAA, então o mesmo lugar aparece
escrito de várias formas ('Tejuco', 'Tijuco', 'Águas Férreas (Tejuco)',
'Dom Bosco, Matozinhos, Centro'...). Para cada local de uma ação:

1. O texto é dividido em nomes de lugares (vírgulas, " e ", parênteses).
   Expressões genéricas como "todos" ou "não se aplica" são descartadas.
2. Cada nome é buscado no Nominatim, restrito aos limites do município.
3. O resultado só é aceito se for um bairro, distrito ou vila do município,
   nunca o próprio município, uma rua ou um estabelecimento.
4. Nomes não encontrados (erros de digitação) são comparados com os lugares
   já encontrados no mesmo município e, se forem bem parecidos, agrupados.
5. Grafias que levam ao mesmo lugar do OpenStreetMap viram um bairro só,
   com o nome usado no OpenStreetMap.

O que não for localizado fica no grupo "Outros" do município.

Política de uso do Nominatim (https://operations.osmfoundation.org/policies/nominatim/):
no máximo uma consulta por segundo, identificação do programa no User-Agent
e nada de consultas repetidas. Por isso todas as respostas ficam guardadas em
um cache: rodar de novo não repete consultas e a coleta do ano seguinte só
consulta os nomes novos.
"""

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from difflib import SequenceMatcher

from enderecos import normalizar

URL_NOMINATIM = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "OBESC/0.1 (+https://github.com/MasterTJ123/OBESC)"
INTERVALO = 1.1  # segundos entre consultas (a política pede no máximo 1 por segundo)

# Semelhança mínima (0 a 1) para agrupar um nome não encontrado com um lugar
# já encontrado no mesmo município (ex.: 'Tijuco' e 'Tejuco' = 0,83).
SEMELHANCA_MINIMA = 0.8

BAIRRO_OUTROS = "Outros"

# Expressões que não indicam um lugar (o local fica em "Outros")
GENERICOS = re.compile(
    r"\b(todos|todas|varios|varias|diversos|diversas|nao se aplica|virtual|virtualmente|"
    r"online|remot[oa]|a definir|indefinido)\b"
)
# Trechos que acompanham nomes de lugares e devem ser removidos
COMPLEMENTOS = re.compile(r"\b(entre outros|e outros\b.*|outros\b.*|bairros?|regiao d[aoe]s?)\b")

# Tipos de resultado do Nominatim que representam um município
TIPOS_MUNICIPIO = {"city", "town", "municipality", "village", "county"}

# Tipos de lugar aceitos como "bairro" (divisões dentro do município). Outros
# resultados, como lojas, hotéis e escolas, são recusados, pois um nome como
# 'Itapuã' acharia a loja 'Itapuã Calçados'.
TIPOS_BAIRRO = {
    "suburb", "neighbourhood", "quarter", "city_district", "borough",
    "village", "hamlet", "isolated_dwelling", "locality",
}  # fmt: skip

# Palavras ignoradas ao comparar nomes ('Colônia do Marçal' e 'Colônia Marçal')
PALAVRAS_IGNORADAS = {"de", "da", "do", "das", "dos", "e"}


@dataclass(frozen=True)
class Municipio:
    nome: str
    estado: str
    latitude: float
    longitude: float
    caixa: tuple[float, float, float, float]  # sul, norte, oeste, leste
    osm: str


@dataclass(frozen=True)
class Lugar:
    nome: str
    latitude: float
    longitude: float
    osm: str


def _resumir(resultado):
    """Guarda no cache só os campos usados (o cache fica menor e legível)."""
    campos = ("osm_type", "osm_id", "lat", "lon", "name", "display_name", "category", "type",
              "addresstype", "boundingbox", "address")  # fmt: skip
    return {c: resultado[c] for c in campos if c in resultado}


class Nominatim:
    """Cliente do Nominatim com cache em arquivo e limite de uma consulta por segundo."""

    def __init__(self, arquivo_cache, consultar=None, intervalo=INTERVALO):
        self.arquivo_cache = arquivo_cache
        self.cache = {}
        if arquivo_cache.exists():
            try:
                self.cache = json.loads(arquivo_cache.read_text(encoding="utf-8"))
            except ValueError:
                # Cache corrompido (ex.: programa interrompido no meio da gravação).
                # Recomeça vazio e refaz as consultas aos poucos.
                self.cache = {}
        self._consultar = consultar or self._consultar_na_internet
        self.intervalo = intervalo
        self._ultima = 0.0
        self.consultas = 0

    def _consultar_na_internet(self, parametros):
        url = f"{URL_NOMINATIM}?{urllib.parse.urlencode(parametros)}"
        pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            return json.load(resposta)

    def buscar(self, **parametros):
        """Consulta o Nominatim, usando o cache quando a mesma consulta já foi feita."""
        parametros = {
            **parametros,
            "format": "jsonv2",
            "addressdetails": 1,
            "countrycodes": "br",
            "accept-language": "pt-BR",
        }
        chave = urllib.parse.urlencode(sorted(parametros.items()))
        if chave not in self.cache:
            espera = self._ultima + self.intervalo - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            resultados = self._consultar(parametros)
            self._ultima = time.monotonic()
            self.cache[chave] = [_resumir(r) for r in resultados]
            self.consultas += 1
            if self.consultas % 10 == 0:  # não perde o progresso se for interrompido
                self.salvar()
        return self.cache[chave]

    def salvar(self):
        """Grava o cache em arquivo."""
        self.arquivo_cache.parent.mkdir(parents=True, exist_ok=True)
        texto = json.dumps(self.cache, ensure_ascii=False, indent=1, sort_keys=True)
        self.arquivo_cache.write_text(texto + "\n", encoding="utf-8")


def _id_osm(resultado):
    """Identificador do lugar no OpenStreetMap (ex.: 'relation/315356')."""
    return f"{resultado.get('osm_type', '')}/{resultado.get('osm_id', '')}"


def localizar_municipio(nominatim, nome, estado):
    """Busca o município. Devolve um Municipio, ou None se não for encontrado."""
    resultados = nominatim.buscar(city=nome, state=estado, country="Brasil", limit=5)
    candidatos = [r for r in resultados if r.get("addresstype") in TIPOS_MUNICIPIO]
    if not candidatos:
        return None
    # Prefere o resultado com o mesmo nome (evita, por exemplo, um distrito homônimo)
    r = min(candidatos, key=lambda r: normalizar(r.get("name", "")) != normalizar(nome))
    sul, norte, oeste, leste = (float(v) for v in r["boundingbox"])
    return Municipio(nome, estado, float(r["lat"]), float(r["lon"]), (sul, norte, oeste, leste), _id_osm(r))


def _no_municipio(resultado, municipio):
    """Confere se o resultado fica no município (pelo endereço devolvido pelo Nominatim)."""
    endereco = resultado.get("address", {})
    return any(normalizar(v) == normalizar(municipio.nome) for v in endereco.values())


def _palavras(texto):
    """Palavras de um nome, sem acentos e sem as palavras ignoradas."""
    return set(re.findall(r"\w+", normalizar(texto))) - PALAVRAS_IGNORADAS


def _contem_palavras(nome, termo):
    """Cada palavra do termo tem uma palavra igual ou bem parecida no nome."""
    palavras_nome = _palavras(nome)
    return all(
        any(semelhanca(p, q) >= SEMELHANCA_MINIMA for q in palavras_nome) for p in _palavras(termo)
    )


def buscar_lugar(nominatim, termo, municipio):
    """Busca um bairro (ou distrito, vila...) dentro do município. Devolve um Lugar, ou None."""
    palavras = _palavras(termo)
    # O próprio nome do município no campo do bairro não indica um bairro
    if not palavras or palavras <= _palavras(municipio.nome):
        return None
    sul, norte, oeste, leste = municipio.caixa
    resultados = nominatim.buscar(
        q=f"{termo}, {municipio.nome}, {municipio.estado}",
        viewbox=f"{oeste},{norte},{leste},{sul}",
        bounded=1,
        limit=5,
    )
    for r in resultados:
        if (
            r.get("category") in ("place", "boundary")
            and r.get("addresstype") in TIPOS_BAIRRO
            and _id_osm(r) != municipio.osm
            and _no_municipio(r, municipio)
            # Todas as palavras buscadas estão no nome do lugar, com tolerância
            # a pequenas diferenças ('Matozinhos' e 'Matosinhos'). Sem isso,
            # aceitaria resultados que só casam com o endereço (ex.: 'de
            # Divinópolis' acharia 'Vila Minas Gerais', em Divinópolis).
            and _contem_palavras(r.get("name", ""), termo)
        ):
            return Lugar(r["name"], float(r["lat"]), float(r["lon"]), _id_osm(r))
    return None


def extrair_termos(texto):
    """Divide o texto livre do bairro em grupos de nomes a buscar.

    Cada grupo é uma lista de alternativas, tentadas em ordem. Em
    'São Pedro (Colônia do Marçal)', o nome entre parênteses só é usado se o
    de fora não for encontrado. Nomes separados por vírgula ou " e " são
    lugares diferentes. Devolve [] se o texto não indicar um lugar.
    """
    texto = str(texto).strip()
    if not texto or GENERICOS.search(normalizar(texto)):
        return []
    grupos = []
    for parte in re.split(r"[,;/]|\s+e\s+", texto):
        externo, _, interno = parte.partition("(")
        alternativas = []
        for nome in (externo, interno.rstrip(") ")):
            nome = COMPLEMENTOS.sub(" ", normalizar(nome))
            nome = re.sub(r"[^\w\s'-]", " ", nome)
            nome = re.sub(r"\s+", " ", nome).strip(" -'")
            if len(nome) >= 3 and nome not in alternativas:
                alternativas.append(nome)
        if alternativas:
            grupos.append(alternativas)
    return grupos


def semelhanca(a, b):
    """Semelhança entre dois nomes, de 0 (nada em comum) a 1 (iguais)."""
    return SequenceMatcher(None, normalizar(a), normalizar(b)).ratio()


def mais_parecido(termo, lugares):
    """O lugar com o nome mais parecido com o termo, se a semelhança for alta."""
    pontuados = [(semelhanca(termo, lugar.nome), lugar) for lugar in lugares]
    nota, melhor = max(pontuados, key=lambda par: par[0], default=(0, None))
    return melhor if nota >= SEMELHANCA_MINIMA else None
