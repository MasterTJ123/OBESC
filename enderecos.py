"""Funções para ler o campo 'endereco' das ações e comparar nomes de lugares."""

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Local:
    bairro: str
    municipio: str
    estado: str


def normalizar(texto):
    """Deixa um nome comparável: sem acentos, sem diferença de maiúsculas e
    com os espaços padronizados (ex.: '  Fábricas ' e 'fabricas' ficam iguais)."""
    sem_acentos = unicodedata.normalize("NFKD", str(texto))
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acentos).strip().casefold()


def esta_em(local, municipio, estado):
    """Confere se o local fica no município e no estado informados (sem diferença de maiúsculas e acentos)."""
    return normalizar(local.municipio) == normalizar(municipio) and normalizar(local.estado) == normalizar(estado)


def montar_endereco(locais):
    """Junta os locais no formato do CSV: 'bairro,municipio,estado' separados por ';'."""
    return ";".join(
        f"{local.bairro.replace(';', ',')},{local.municipio},{local.estado}" for local in locais
    )


def separar_locais(endereco):
    """Separa o campo 'endereco' em uma lista de Local.

    O bairro é texto livre no SIGAA e pode conter vírgulas (ex.: 'Dom Bosco,
    Matozinhos, Centro'). Por isso cada local é lido da direita para a
    esquerda, já que município e estado não têm vírgula.
    """
    if not isinstance(endereco, str):
        return []
    locais = []
    for parte in endereco.split(";"):
        if not parte.strip():
            continue
        pedacos = [p.strip() for p in parte.rsplit(",", 2)]
        pedacos = [""] * (3 - len(pedacos)) + pedacos
        locais.append(Local(bairro=pedacos[0], municipio=pedacos[1], estado=pedacos[2]))
    return locais


def formatar_local(local):
    """Texto do local para exibição, omitindo partes vazias."""
    return ", ".join(p for p in (local.bairro, local.municipio, local.estado) if p)
