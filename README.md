# OBESC

Mapa interativo das ações de extensão de uma instituição de ensino que usa o
**SIGAA**. O projeto nasceu na UFSJ, para as ações realizadas em São João
del-Rei. Ele foi pensado para ser reproduzido por **qualquer instituição que
use o SIGAA**: basta configurar um arquivo, informar um login do SIGAA da própria
instituição e rodar a coleta.

O repositório traz só o código, sem dados. O mapa é sempre montado com as ações
que você coletar do SIGAA da sua instituição. Por isso, a coleta é obrigatória
antes de abrir o mapa. O app se recusa a abrir com dados que não correspondam
ao `obesc.toml`.

O mapa mostra, por bairro, as ações realizadas em um município escolhido.
Ele tem filtros por bairro, unidade proponente, área principal e Objetivos de
Desenvolvimento Sustentável (ODS) e mostra os detalhes de cada ação (equipe,
coordenação, período, etc.).

## Como funciona

```
 SIGAA da instituição
        │  1. web_scraper.py  (login do .env + obesc.toml)
        ▼
 dados/acoes_extensao.csv
        │  2. coordenadas.py  (chamado no fim do web_scraper.py)
        │     bairros localizados no OpenStreetMap (Nominatim)
        ▼
 dados/acoes_extensao_mapa.csv
        │  3. streamlit run main.py
        ▼
 Mapa interativo no navegador
```

1. O **scraper** entra no SIGAA com o seu login, abre *Extensão > Consultar
   Ações*, busca as ações do ano e visita cada uma, salvando título, tipo,
   situação, unidade, coordenação, equipe, área, ODS, período e locais de
   realização.
2. O campo *bairro* do SIGAA é texto livre, então o mesmo lugar aparece escrito
   de vários jeitos (`Tejuco`, `Tijuco`, `Águas Férreas (Tejuco)`,
   `Dom Bosco, Matozinhos, Centro`...). O `coordenadas.py` **localiza os
   bairros automaticamente** com o [Nominatim](https://nominatim.org), o
   serviço de busca de endereços do OpenStreetMap:
   - Divide o texto em nomes de lugares e descarta expressões como "todos" ou
     "não se aplica".
   - Busca cada nome dentro dos limites do município e só aceita bairros,
     distritos e vilas (não ruas, lojas ou escolas com o mesmo nome).
   - Agrupa grafias diferentes do mesmo lugar e corrige pequenos erros de
     digitação comparando com os bairros já encontrados (`Tijuco` → `Tejuco`).
   - Coloca as ações cujo local não é identificado no grupo **Outros**, com um
     marcador cinza no centro do município.
3. O **app** Streamlit confere se os dados correspondem ao `obesc.toml`,
   desenha o mapa com Folium e o enquadra sozinho nos marcadores exibidos.

## Requisitos

- [Git](https://git-scm.com/), para baixar o repositório.
- [uv](https://docs.astral.sh/uv/), que gerencia o Python e as dependências.
  Ele baixa sozinho o Python 3.14 ou mais recente, se não houver um instalado.
- Um login no SIGAA da instituição (o mesmo usado no navegador, em geral CPF e
  senha).

## Instalação e uso

Os passos abaixo valem para qualquer instituição que utilize o SIGAA. Siga-os
em ordem.

### 1. Instale o Git e o uv

**Windows** (PowerShell):

```powershell
winget install --id Git.Git -e
winget install --id astral-sh.uv -e
```

**Linux** (Debian/Ubuntu):

```bash
sudo apt install git
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**macOS**:

```bash
xcode-select --install
curl -LsSf https://astral.sh/uv/install.sh | sh
```

O `xcode-select --install` instala as ferramentas de linha de comando da
Apple, que incluem o Git.

Feche e abra o terminal depois de instalar, para que os comandos `git` e `uv`
sejam reconhecidos. Confira com `git --version` e `uv --version`.

### 2. Baixe o repositório

```bash
git clone https://github.com/MasterTJ123/OBESC.git
cd OBESC
```

(Ou extraia o `.zip` do código-fonte e abra um terminal dentro da pasta. Os
próximos comandos são todos rodados dentro dela.)

### 3. Instale as dependências

```bash
uv sync
uv run playwright install firefox
```

O primeiro comando instala as dependências do projeto, listadas no
`pyproject.toml`, e também baixa o Python, se for preciso. As ferramentas de
teste (`pytest`) ficam no grupo `dev`, que o `uv sync` instala junto.

O segundo comando baixa o Firefox usado pelo scraper para navegar no SIGAA.
No Linux, se ele reclamar de bibliotecas faltando, rode
`uv run playwright install --with-deps firefox` (pede a senha de
administrador).

### 4. Configure o `obesc.toml`

Tudo o que muda de uma instituição para outra fica no `obesc.toml`. O arquivo
do repositório está preenchido com os dados da UFSJ e serve de exemplo. Troque
os valores pelos da sua instituição, ou mantenha-os para gerar o mapa da UFSJ:

```toml
[instituicao]
sigla = "UFSJ"
nome = "Universidade Federal de São João del-Rei"

[coleta]
url_login = "https://www.sig.ufsj.edu.br/sigaa/"
municipio = "São João del-Rei"
estado = "Minas Gerais"
ano = 2025
pausa = 0.5
navegador_visivel = false

[mapa]
titulo = "Ações de extensão da UFSJ"
```

Todas as chaves são obrigatórias. Se faltar alguma, o scraper e o app param
com uma mensagem dizendo qual.

| Chave | Descrição |
| --- | --- |
| `instituicao.sigla` | Sigla da instituição, usada nos textos do app. |
| `instituicao.nome` | Nome completo da instituição, exibido na fonte dos dados, abaixo do mapa. |
| `coleta.url_login` | Endereço da tela de login do SIGAA da instituição, exatamente como aparece no navegador na página em que se digita o usuário e a senha. |
| `coleta.municipio` | Município das ações coletadas e exibidas no mapa, escrito como aparece no SIGAA (maiúsculas e acentos não importam). Só um município por mapa. |
| `coleta.estado` | Estado do município, escrito como aparece no SIGAA (ex.: `Minas Gerais`). Evita confundir municípios com o mesmo nome em estados diferentes. |
| `coleta.ano` | Ano das ações coletadas, exibido no topo do mapa. |
| `coleta.pausa` | Pausa em segundos entre uma ação e outra, para não sobrecarregar o SIGAA (ex.: `0.5`). |
| `coleta.navegador_visivel` | `true` mostra o navegador durante a coleta, para acompanhar o scraper ou investigar um erro. Com `false`, a coleta roda sem abrir janela. |
| `mapa.titulo` | Título exibido no topo do app. |

O centro e o zoom do mapa não são configurados: o mapa se enquadra sozinho
nos marcadores exibidos (e de novo a cada filtro aplicado).

### 5. Informe o login do SIGAA no `.env`

Crie o `.env` a partir do modelo:

**Windows** (PowerShell):

```powershell
Copy-Item .env.example .env
```

**Linux** e **macOS**:

```bash
cp .env.example .env
```

e preencha com o seu login do SIGAA:

```env
SIGAA_USUARIO=12345678900
SIGAA_SENHA=sua_senha
```

O `.env` está no `.gitignore` e **nunca deve ser enviado para o GitHub**.
O login é usado só para entrar no SIGAA pelo scraper, como você faria no
navegador.

### 6. Colete as ações

Este passo é obrigatório, pois sem ele não há dados para o mapa. Rode:

```bash
uv run python web_scraper.py
```

O scraper salva em `dados/acoes_extensao.csv` só as ações realizadas no
município e estado do `obesc.toml` e, no fim, chama o `coordenadas.py`, que
localiza os bairros e gera `dados/acoes_extensao_mapa.csv`. Como o formulário
de busca do SIGAA não tem filtro por município, o scraper abre cada ação do
ano, confere o local e descarta as de outros municípios antes de coletar o
resto dos dados. Para ver o navegador trabalhando, use
`navegador_visivel = true` no `obesc.toml`.

A coleta visita cada ação uma a uma e pode levar alguns minutos. Se a coleta de uma ação falhar, o scraper tenta de novo, até três
vezes. No fim, ele informa quais não foram coletadas. A localização dos bairros
faz no máximo uma consulta por segundo ao Nominatim e termina com um resumo, por exemplo:

```text
135 marcadores salvos em dados/acoes_extensao_mapa.csv: 77 em 19 lugares
identificados e 58 em "Outros" (local não identificado). Consultas novas ao
Nominatim: 32.
```

Uma ação realizada em vários bairros ganha um marcador em cada um deles.

A coleta também grava `dados/coleta.json`, que registra com qual configuração
as ações foram coletadas (SIGAA, ano, município, estado, data e quantidade).
O `coordenadas.py` e o app conferem esse registro. Se o `obesc.toml` mudar
depois da coleta (outra instituição, outro ano, outro município ou estado),
eles recusam os dados antigos e pedem uma nova coleta.

A pasta `dados/` inteira fica fora do Git (está no `.gitignore`), porque os
dados são de cada instituição e são recriados pela coleta. Para só gerar o
mapa outra vez a partir das ações já coletadas, rode
`uv run python coordenadas.py`.

**Uso do Nominatim.** O serviço público do Nominatim é gratuito, mas tem uma
[política de uso](https://operations.osmfoundation.org/policies/nominatim/):
no máximo uma consulta por segundo, identificação do programa e nada de
consultas repetidas em massa. O OBESC segue essas regras e guarda todas as
respostas em `dados/cache_nominatim.json`. Assim, rodar de novo não repete
consultas e a coleta de um novo ano só consulta os nomes novos. Os dados de
localização vêm do OpenStreetMap. Os direitos sobre eles pertencem aos
colaboradores do projeto. O uso desses dados segue a licença
[ODbL](https://www.openstreetmap.org/copyright).

### 7. Abra o mapa

```bash
uv run streamlit run main.py
```

O navegador abre em <http://localhost:8501>. Para encerrar, use `Ctrl+C` no
terminal.

Antes de montar o mapa, o app confere se os dados correspondem ao
`obesc.toml` e se o CSV do mapa é válido (colunas, ao menos uma ação e
coordenadas). Se algo não bate, ele mostra o comando a rodar em vez do mapa.

Abaixo do título, o app mostra o ano, o município e quantas ações estão
exibidas com os filtros atuais. Os marcadores azuis são os bairros
identificados. Os cinza (**Outros**) reúnem as ações cujo local não foi
identificado, no centro do município. Abaixo do mapa ficam as fontes dos
dados e o link para o código-fonte.

## Atualizando os dados

Para um novo ano, ajuste `coleta.ano` no `obesc.toml` e repita o passo 6. Só
os nomes de bairro novos são consultados no Nominatim.

## Estrutura

| Arquivo | Responsabilidade |
| --- | --- |
| `obesc.toml` | Configuração da instituição. |
| `.env.example` | Modelo do `.env` com o login do SIGAA. |
| `config.py` | Lê e valida o `obesc.toml`, guarda os caminhos dos arquivos de dados e confere o registro da coleta. |
| `enderecos.py` | Lê o campo `endereco` e compara nomes de lugares. |
| `web_scraper.py` | Coleta as ações do SIGAA e gera `dados/acoes_extensao.csv`. |
| `geolocalizacao.py` | Busca os bairros no Nominatim (com cache), separa e agrupa os nomes. |
| `coordenadas.py` | Associa as ações aos bairros e gera `dados/acoes_extensao_mapa.csv`. |
| `main.py` | App Streamlit com o mapa e os filtros. |
| `dados/` | Criada pela coleta: CSVs, registro da coleta (`coleta.json`) e cache das consultas ao Nominatim. |
| `tests/` | Testes automatizados (`uv run pytest`). |

## Formato dos dados

`dados/acoes_extensao.csv` tem uma linha por ação, com as colunas `codigo`,
`titulo`, `tipo`, `situacao`, `unidade_proponente`, `coordenador`, `equipe`,
`area_principal`, `ods`, `periodo_realizacao` e `endereco`.

- Colunas do tipo lista (`equipe`, `ods`) separam os itens com `;`.
- `endereco` separa os locais com `;`. Cada local tem o formato
  `bairro,municipio,estado`. O bairro pode conter vírgulas, mas o município e
  o estado não.

`dados/acoes_extensao_mapa.csv` tem as mesmas colunas e mais `bairro`,
`latitude` e `longitude`, com uma linha por ação e bairro. O bairro `Outros`
indica local não identificado, com a coordenada do centro do município.

`dados/coleta.json` registra a configuração da coleta (`sigla`, `url_login`,
`ano`, `municipio`, `estado`), a data (`coletado_em`) e a quantidade de ações
(`acoes`). O `coordenadas.py` acrescenta `marcadores` ao gerar o mapa. Sem
essa chave, o app considera que o mapa não foi gerado.

## Testes

```bash
uv run pytest
```

São poucos testes, que conferem as partes em que um erro passaria
despercebido. Cada arquivo de teste confere um módulo:

- `test_config.py` (`config.py`): todas as chaves do `obesc.toml` são lidas e
  exigidas. Erros comuns de preenchimento geram uma mensagem clara.
- `test_enderecos.py` (`enderecos.py`): os locais das ações são lidos
  corretamente, mesmo com vírgulas no nome do bairro.
- `test_geolocalizacao.py` (`geolocalizacao.py`): os nomes de bairro são
  separados corretamente, resultados do Nominatim que não são bairros do
  município (lojas, ruas, bairros de outra cidade) são recusados e o cache
  evita consultas repetidas.
- `test_coordenadas.py` (`coordenadas.py`): grafias diferentes do mesmo bairro
  viram um marcador só, locais não identificados vão para **Outros** e locais
  de outro município ou estado são ignorados.
- `test_main.py` (`main.py`): o app abre o mapa com dados válidos, conta uma
  vez só a ação que aparece em mais de um bairro, se recusa a abrir com dados
  ausentes ou de outra configuração e não executa HTML vindo do SIGAA.

Os testes conferem o código, não a configuração de cada instituição. Eles não
acessam a internet nem leem o `obesc.toml`, o `.env` ou a pasta `dados/`. Em
vez disso, usam uma configuração fictícia, ações fictícias e respostas
simuladas do Nominatim, definidas no `tests/conftest.py`. Erros no
`obesc.toml` ou no `.env` são apontados pelo próprio programa, ao rodar a
coleta, o mapa ou o app.

O `web_scraper.py` não tem testes automatizados, pois só pode ser conferido de
verdade no SIGAA, rodando a coleta.

## Problemas comuns

| Mensagem | O que fazer |
| --- | --- |
| `Usuário ou senha do SIGAA não informados` | Crie o `.env` a partir do `.env.example`. |
| `O SIGAA recusou o login` | Confira o usuário e a senha entrando no SIGAA pelo navegador. |
| `Menu 'Extensão > Consultar Ações' não encontrado` | O texto do menu mudou ou é diferente no SIGAA da sua instituição. Ajuste `MENU` no `web_scraper.py`. Veja também o `erro_sigaa.png`, pois depois do login o SIGAA pode ter aberto outra tela (escolha de vínculo, aviso), que se resolve entrando pelo navegador. |
| `Nenhuma ação de extensão encontrada para o ano` | Confira `coleta.ano`. |
| `nenhuma ação de <ano> foi realizada em '<município>'` | Confira a grafia de `coleta.municipio` e `coleta.estado`, comparando com os locais das ações no SIGAA. |
| `O município ... não foi encontrado no OpenStreetMap` | Confira o nome do município e do estado em [openstreetmap.org](https://www.openstreetmap.org). |
| `Erro ao consultar o Nominatim` | Confira a conexão com a internet e rode `uv run python coordenadas.py`. As respostas já obtidas ficam no cache. |
| `Ainda não há ações coletadas na pasta dados/` | Rode a coleta (passo 6). |
| `Os dados da pasta dados/ foram coletados com outra configuração` | O `obesc.toml` mudou depois da coleta. Rode a coleta de novo. |
| `O mapa ainda não foi gerado a partir da última coleta` | Rode `uv run python coordenadas.py`. |
| `O arquivo dados/acoes_extensao_mapa.csv está inválido` | O CSV foi editado ou corrompido. Rode `uv run python coordenadas.py`. |
| Muitas ações em **Outros** | O bairro não está cadastrado no OpenStreetMap ou foi escrito de forma muito diferente. Qualquer pessoa pode cadastrar bairros em [openstreetmap.org](https://www.openstreetmap.org). Depois, apague `dados/cache_nominatim.json` e rode `uv run python coordenadas.py`. |

Em caso de erro, o scraper salva a tela do SIGAA naquele momento em
`erro_sigaa.png` (ignorado pelo Git, pois pode conter dados pessoais). Para
ver o que acontece durante a coleta, use `navegador_visivel = true`.

## Limitações e cuidados

- O scraper depende da estrutura das telas do SIGAA. Ele foi testado na UFSJ.
  Os formulários de consulta de ações são os mesmos em outras instituições
  que usam o SIGAA (UFRN, UnB, UFPB, entre outras), porém versões ou
  personalizações diferentes podem exigir ajustes nos seletores do
  `web_scraper.py`.
- Use o scraper com moderação. Ele acessa o SIGAA como um usuário comum, uma
  página por vez e com uma pausa entre as ações. Respeite as normas de uso dos
  sistemas da sua instituição.
- São coletados apenas dados institucionais das ações (títulos, unidades,
  nomes da coordenação e da equipe, locais), que também aparecem na consulta
  pública de extensão do SIGAA. E-mails e telefones não são coletados.
- A localização automática depende do que está cadastrado no OpenStreetMap.
  Bairros não cadastrados e locais que não são bairros (como um *campus* ou um
  centro comunitário) ficam em **Outros**.
- O mapa e a localização dos bairros usam dados do
  [OpenStreetMap](https://www.openstreetmap.org/copyright), cujos direitos
  pertencem aos colaboradores do projeto.

## Licença

Copyright (C) 2026 Thiago Rocha de Moraes

O OBESC é software livre, distribuído sob a
[GNU Affero General Public License, versão 3](LICENSE) ou qualquer versão
posterior (AGPL-3.0-or-later). Quem usar o OBESC pode seguir a versão 3 da
licença ou uma versão mais nova, se a Free Software Foundation publicar uma.

Em resumo, você pode usar, estudar, modificar e redistribuir o OBESC, inclusive
para fins comerciais, desde que mantenha os créditos e esta licença e que
qualquer versão modificada também seja distribuída sob a AGPL, com o
código-fonte. Isso vale também para quem apenas **publica** uma versão
modificada como site, pois os usuários do mapa devem ter acesso ao
código-fonte dessa versão. Por isso o app mostra um link para o código-fonte.
Se você publicar uma versão modificada, aponte `URL_CODIGO_FONTE`, no
`main.py`, para o repositório da sua versão.

O OBESC é distribuído sem nenhuma garantia. Veja o texto completo da licença
no arquivo `LICENSE`.
