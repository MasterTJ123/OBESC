"""Coleta as ações de extensão do SIGAA e gera dados/acoes_extensao.csv.

Faz login com o usuário e a senha do SIGAA informados no .env, abre a tela
"Consultar Ações", busca as ações do ano configurado no obesc.toml e visita
cada uma delas. Só são salvas as ações realizadas no município (e estado) do
obesc.toml. Como o formulário de busca do SIGAA não tem filtro por município,
o local de cada ação é conferido na tela "Visualizar". As de outros
municípios são descartadas antes da tela "Imprimir". No fim, chama o
coordenadas.py, que localiza os bairros e gera o arquivo lido pelo mapa.

Uso:
    uv run python web_scraper.py
"""

import csv
import re
import sys

from dotenv import dotenv_values
from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import sync_playwright

from config import CSV_ACOES, RAIZ, ErroConfig, carregar_config, salvar_coleta
from coordenadas import gerar_csv_mapa
from enderecos import Local, esta_em, montar_endereco

# Captura de tela salva quando algo dá errado, para ajudar a entender o erro.
CAPTURA_ERRO = RAIZ / "erro_sigaa.png"

# Caminho no menu do portal até a tela de consulta das ações
MENU = ("Extensão", "Consultar Ações")

# Tempo máximo de espera por cada elemento da página, em milissegundos
TEMPO_LIMITE = 30_000

# Quantas vezes tentar coletar uma ação antes de desistir dela
TENTATIVAS = 3

# Ordem das colunas no CSV
HEADER = [
    "codigo",
    "titulo",
    "tipo",
    "situacao",
    "unidade_proponente",
    "coordenador",
    "equipe",
    "area_principal",
    "ods",
    "periodo_realizacao",
    "endereco",
]

# Campos coletados na tela "Imprimir": texto do <th> -> chave no dicionário
CAMPOS_IMPRIMIR = {
    "Título:": "titulo",
    "Tipo:": "tipo",
    "Unidade Proponente:": "unidade_proponente",
    "Coordenação:": "coordenador",
    "Área Principal:": "area_principal",
}


class ErroSigaa(Exception):
    """Erro de navegação no SIGAA, com uma mensagem para o usuário."""


def texto_exato(texto: str) -> re.Pattern[str]:
    """Expressão regular que casa só com o texto exato (ignorando espaços nas pontas)."""
    return re.compile(rf"^\s*{re.escape(texto)}\s*$")


def ler_credenciais(arquivo=RAIZ / ".env"):
    """Lê o usuário e a senha do SIGAA do .env.

    Usa dotenv_values, que devolve um dicionário em vez de copiar a senha
    para as variáveis de ambiente do processo (que o Firefox aberto pelo
    Playwright herdaria).
    """
    valores = dotenv_values(arquivo)
    usuario = (valores.get("SIGAA_USUARIO") or "").strip()
    senha = valores.get("SIGAA_SENHA") or ""
    if not usuario or not senha:
        raise ErroSigaa(
            "Usuário ou senha do SIGAA não informados. Copie o arquivo .env.example "
            "para .env e preencha SIGAA_USUARIO e SIGAA_SENHA com o seu login do SIGAA."
        )
    return usuario, senha


def fazer_login(page, cfg, usuario, senha):
    """Faz login no SIGAA e confere se deu certo."""
    page.goto(cfg.url_login)
    page.fill("input[name='user.login']", usuario)
    page.fill("input[name='user.senha']", senha)
    page.click("input[type=submit]")
    page.wait_for_load_state("domcontentloaded")

    # Se o campo de senha continua na tela, o SIGAA recusou o login
    if page.locator("input[name='user.senha']").count() > 0:
        raise ErroSigaa("O SIGAA recusou o login. Confira SIGAA_USUARIO e SIGAA_SENHA no .env.")


def abrir_consulta(page):
    """Abre a tela de consulta de ações pelo menu do portal."""
    menu, item = MENU
    erro = ErroSigaa(
        f"Menu '{menu} > {item}' não encontrado no SIGAA após o login. O texto do menu pode "
        "ter mudado ou ser diferente nesta instituição (veja MENU no web_scraper.py)."
    )
    item_principal = page.locator("td.ThemeOfficeMainItem", has_text=texto_exato(menu))
    if item_principal.count() == 0:
        raise erro
    item_principal.first.hover()
    subitem = page.get_by_text(texto_exato(item))
    if subitem.count() == 0:
        raise erro
    subitem.first.click()
    page.wait_for_selector("input[id='formBuscaAtividade:buscaAno']")


def buscar_acoes_do_ano(page, cfg):
    """Busca as ações do ano configurado e devolve as linhas da listagem."""
    page.check("input[id='formBuscaAtividade:selectBuscaAno']")
    page.fill("input[id='formBuscaAtividade:buscaAno']", str(cfg.ano))
    page.click("input[id='formBuscaAtividade:btBuscar']")
    page.wait_for_load_state("domcontentloaded")
    linhas = page.locator("table#listagem > tbody > tr")
    try:
        linhas.first.wait_for(timeout=TEMPO_LIMITE)
    except ErroPlaywright:
        raise ErroSigaa(f"Nenhuma ação de extensão encontrada para o ano {cfg.ano}.") from None
    return linhas


def coletar_locais(page):
    """Coleta os locais de realização da tela 'Visualizar'."""
    locais = []
    linhas = page.locator("table[id='tbLocaisRealizacao'] tbody tr:nth-child(n+2)")
    for linha in linhas.all():
        celulas = [texto.strip() for texto in linha.locator("td").all_inner_texts()]
        if len(celulas) >= 3:
            locais.append(Local(estado=celulas[0], municipio=celulas[1], bairro=celulas[2]))
    return locais


def coletar_linhas_tabela(page, sufixo_id, minimo_celulas):
    """Textos das células de cada linha de um tbody cujo id termina em `sufixo_id`.

    Linhas com menos de `minimo_celulas` células (vazias ou incompletas) são ignoradas.
    """
    linhas = page.locator(f"tbody[id$='{sufixo_id}'] tr")
    celulas_por_linha = [[t.strip() for t in linha.locator("td").all_inner_texts()] for linha in linhas.all()]
    return [celulas for celulas in celulas_por_linha if len(celulas) >= minimo_celulas]


def coletar_acao(page, linha_tabela, cfg):
    """Coleta todos os dados de uma ação a partir da sua linha na listagem.

    Devolve None se a ação não for realizada no município e estado do obesc.toml.
    """
    celulas = [texto.strip() for texto in linha_tabela.locator("td").all_inner_texts()]
    acao = {"codigo": celulas[0], "situacao": celulas[3] if len(celulas) > 3 else ""}

    # Tela "Visualizar": período de realização e locais
    linha_tabela.locator("img[src$='/img/view.gif']").click()
    tr_periodo = page.locator("tr:has(th:has-text('Período de Realização:'))")
    acao["periodo_realizacao"] = tr_periodo.locator("td").nth(1).inner_text().strip()
    # Só os locais no município e estado configurados (sem diferença de maiúsculas e acentos)
    locais = [local for local in coletar_locais(page) if esta_em(local, cfg.municipio, cfg.estado)]
    acao["endereco"] = montar_endereco(locais)
    page.click("input[value='<< Voltar']")
    if not locais:
        page.locator("table#listagem").wait_for()
        return None

    # Tela "Imprimir": campos simples, equipe e ODS
    linha_tabela.locator("img[src$='/img/extensao/printer.png']").click()
    for th_texto, chave in CAMPOS_IMPRIMIR.items():
        tr = page.locator(f"tr:has(th:has-text('{th_texto}'))")
        acao[chave] = tr.locator("td").first.inner_text().strip()
    acao["unidade_proponente"] = acao["unidade_proponente"].removesuffix("/").strip()
    # Listas guardadas no CSV com os itens separados por ';'
    equipe = coletar_linhas_tabela(page, ":tbEquipe:tbody_element", minimo_celulas=1)
    acao["equipe"] = ";".join(nome for nome, *_ in equipe)
    ods = coletar_linhas_tabela(page, ":tbOds:tbody_element", minimo_celulas=2)
    acao["ods"] = ";".join(f"{numero} - {descricao}" for numero, descricao, *_ in ods)
    page.click("a[href='javascript:history.back();']")
    page.locator("table#listagem").wait_for()

    return acao


def coletar_todas_acoes(page, cfg):
    """Coleta os dados de todas as ações listadas, tentando de novo as que falharem."""
    url_portal = page.url
    abrir_consulta(page)
    linhas = buscar_acoes_do_ano(page, cfg)
    total = linhas.count()
    print(f"{total} ações encontradas para {cfg.ano}. Conferindo o município de cada uma.")

    dados, falhas, ignoradas = [], [], 0
    for i in range(total):
        for tentativa in range(1, TENTATIVAS + 1):
            try:
                acao = coletar_acao(page, linhas.nth(i), cfg)
                if acao is None:
                    ignoradas += 1
                    print(f"Ação {i + 1}/{total} é de outro município (ignorada).")
                else:
                    dados.append(acao)
                    print(f"Ação {i + 1}/{total} coletada!")
                break
            except ErroPlaywright as erro:
                print(f"Ação {i + 1}/{total} falhou (tentativa {tentativa}): {erro.message.splitlines()[0]}")
                # Volta ao portal e refaz a busca para recomeçar da listagem
                page.goto(url_portal)
                abrir_consulta(page)
                linhas = buscar_acoes_do_ano(page, cfg)
        else:
            falhas.append(i + 1)
        page.wait_for_timeout(cfg.pausa * 1000)

    print(f"{len(dados)} ações em {cfg.municipio} ({cfg.estado}). {ignoradas} de outros municípios ignoradas.")
    if falhas:
        print(f"Atenção: {len(falhas)} ações não coletadas: posições {falhas} da listagem.")
    return dados


def salvar_csv(dados, arquivo):
    """Grava os dados coletados em um CSV."""
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with open(arquivo, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(dados)


def main():
    """Coleta as ações, salva o CSV e o registro da coleta e gera o mapa."""
    try:
        cfg = carregar_config()
        usuario, senha = ler_credenciais()
    except (ErroConfig, ErroSigaa) as erro:
        sys.exit(f"Erro: {erro}")

    print(
        f"Coletando as ações de extensão de {cfg.ano} em {cfg.municipio} ({cfg.estado}) "
        f"do SIGAA da {cfg.sigla} ({cfg.url_login})."
    )
    with sync_playwright() as p:
        browser = p.firefox.launch(headless=not cfg.navegador_visivel)
        # Alguns SIGAA usam certificados HTTPS que o navegador não reconhece
        context = browser.new_context(ignore_https_errors=True)
        context.set_default_timeout(TEMPO_LIMITE)
        page = context.new_page()
        try:
            fazer_login(page, cfg, usuario, senha)
            dados = coletar_todas_acoes(page, cfg)
        except (ErroSigaa, ErroPlaywright) as erro:
            page.screenshot(path=CAPTURA_ERRO, full_page=True)
            mensagem = erro.message if isinstance(erro, ErroPlaywright) else str(erro)
            sys.exit(f"Erro: {mensagem}\nA tela do SIGAA no momento do erro foi salva em {CAPTURA_ERRO.name}.")
        finally:
            browser.close()

    if not dados:
        sys.exit(
            f"Erro: nenhuma ação de {cfg.ano} foi realizada em '{cfg.municipio}' ({cfg.estado}). Confira a "
            "grafia de 'municipio' e 'estado' em [coleta] no obesc.toml, comparando com os locais das ações no SIGAA."
        )
    salvar_csv(dados, CSV_ACOES)
    # Anota com qual configuração os dados foram coletados (conferido pelo app)
    salvar_coleta(cfg, len(dados))
    print(f"{len(dados)} ações salvas em {CSV_ACOES.relative_to(RAIZ)}.")

    # Localiza os bairros e gera o CSV do mapa
    gerar_csv_mapa()
    print("Próximo passo: uv run streamlit run main.py")


if __name__ == "__main__":
    main()
