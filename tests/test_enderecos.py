"""Testes da leitura do campo 'endereco' (locais das ações, como vêm do SIGAA)."""

from enderecos import Local, montar_endereco, separar_locais


def test_separar_locais_com_virgula_no_bairro():
    # O bairro é texto livre e pode ter vírgulas, mas o município e o estado não
    endereco = "Dom Bosco, Matozinhos, Centro,São João del-Rei,MG;,Lavras,MG"
    assert separar_locais(endereco) == [
        Local("Dom Bosco, Matozinhos, Centro", "São João del-Rei", "MG"),
        Local("", "Lavras", "MG"),
    ]


def test_montar_e_separar_preservam_os_locais():
    locais = [Local("A; B", "Cidade", "UF"), Local("", "Cidade", "UF")]
    # ';' no bairro vira ',' para não ser confundido com o separador de locais
    assert separar_locais(montar_endereco(locais)) == [Local("A, B", "Cidade", "UF"), Local("", "Cidade", "UF")]
