# Hagrid

**Quem poderia cuidar melhor dos meus repositórios locais?**  
*Who could take better care of my local repositories?*

Hagrid é uma CLI para manter um registro dos seus repositórios Git locais, consultar o estado de cada um e enviar commits existentes para os remotos.

## Requisitos

- Python 3.12 ou mais recente
- Git
- [uv](https://docs.astral.sh/uv/)

## Instalação

Dentro do clone do Hagrid, instale a ferramenta no ambiente do usuário:

```console
uv tool install .
```

Para desenvolver no clone:

```console
uv sync --locked
uv run hagrid --help
```

## Uso

Confira a versão instalada:

```console
hagrid --version
```

Cadastre um repositório. O caminho pode apontar para uma subpasta; Hagrid identifica e registra a raiz Git.

```console
hagrid add ~/src/meu-projeto
hagrid list
```

Consulte arquivos staged, unstaged, não rastreados e a distância em relação ao upstream:

```console
hagrid status
```

Remova um caminho do registro:

```console
hagrid remove ~/src/meu-projeto
```

Veja o que a sincronização faria sem contactar o remoto:

```console
hagrid sync --dry-run
```

Sincronize commits existentes:

```console
hagrid sync
```

`sync` faz `fetch` e envia commits locais quando o remoto não tem commits mais novos. Se o branch local estiver atrás ou divergente, Hagrid interrompe esse repositório e informa que é preciso reconciliar os branches. O comando não cria commits, não faz pull, merge ou rebase e não altera arquivos locais não commitados. A opção `--dry-run` não contacta remotos; ela se baseia no último estado conhecido pelo Git.

## Registro

O registro fica no diretório de configuração do usuário, escolhido pela biblioteca `platformdirs`, em `repositories.json`. Ele contém caminhos absolutos e uma versão de formato. Hagrid cria o arquivo no primeiro cadastro.

Instalações antigas guardavam caminhos num `repositories.txt` no diretório atual. Hagrid não importa esse arquivo automaticamente; cadastre os caminhos novamente com `hagrid add`.

## Desenvolvimento

O código da CLI fica em `src/hagrid/cli.py`. O registro persiste caminhos; a inspeção e a sincronização Git ficam em módulos separados.

```console
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv build
```

Os testes usam repositórios temporários para estados Git controlados e incluem um teste de integração com o checkout do Hagrid. O GitHub Actions executa lint, formatação e testes em Python 3.12, 3.13 e 3.14.

