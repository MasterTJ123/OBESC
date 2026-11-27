"""Testes da geração dos marcadores do mapa, com o Nominatim fictício do conftest.py."""

import pandas as pd

from coordenadas import gerar_mapa
from geolocalizacao import BAIRRO_OUTROS


def test_gerar_mapa(nominatim):
    acoes = pd.DataFrame(
        {
            "titulo": ["A", "B", "C", "D"],
            "endereco": [
                # Grafias diferentes do mesmo bairro viram um marcador só
                "Matozinhos,Cidade X,UF;Matosinhos,Cidade X,UF",
                # 'Tijuco' não existe no Nominatim fictício: é agrupado com 'Tejuco'
                "Tijuco,Cidade X,UF",
                # Local genérico vai para "Outros". Os de outro município, ou de um
                # município com o mesmo nome em outro estado, são ignorados
                "Todos,Cidade X,UF;Centro,Cidade Y,UF;Centro,Cidade X,Outra UF",
                "Tejuco,Cidade X,UF",
            ],
        }
    )
    df = gerar_mapa(acoes, nominatim, "Cidade X", "uf")
    assert list(zip(df["titulo"], df["bairro"])) == [
        ("A", "Matosinhos"),
        ("B", "Tejuco"),
        ("C", BAIRRO_OUTROS),
        ("D", "Tejuco"),
    ]
    # "Outros" fica no centro do município
    assert df.iloc[2][["latitude", "longitude"]].tolist() == [-21.0, -44.0]
