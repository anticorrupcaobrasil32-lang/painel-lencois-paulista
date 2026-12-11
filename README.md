# Painel Lençóis Paulista 2026

Análise independente das contas e compras da Prefeitura de Lençóis Paulista (SP) em 2026, feita com dados abertos. Não é uma publicação oficial da Prefeitura.

O site mostra receita, despesa, compras por modalidade, dispensas de licitação, maiores fornecedores e contratos. Uma seção de **pontos de atenção** cruza os empenhos com o PNCP, com o cadastro de CNPJ da Receita Federal e com as listas de sanções da CGU. Um ponto de atenção não é prova de irregularidade: mostra onde vale pedir explicação ou abrir o processo.

## Fontes

| Fonte | O que vem dela |
|---|---|
| [Portal da Transparência de Lençóis Paulista](https://transparencia.lencoispaulista.sp.gov.br/), API de dados abertos | Receitas, empenhos, licitações e contratos do ano |
| [PNCP](https://pncp.gov.br/), API de consulta | Inciso do art. 75 (amparo legal) de cada dispensa |
| [BrasilAPI](https://brasilapi.com.br/) (dados públicos da Receita Federal) | Situação cadastral, data de abertura, opção pelo MEI e quadro de sócios dos fornecedores |
| [Portal da Transparência da CGU](https://portaldatransparencia.gov.br/download-de-dados) | Listas de sanções CEIS e CNEP |

## Como funciona

```
scripts/atualizar.py         roda tudo em ordem
  baixar_portal.py           portal municipal -> trabalho/portal
  baixar_sancoes.py          CEIS e CNEP      -> trabalho/sancoes
  baixar_cnpj.py             BrasilAPI        -> trabalho/cnpj   (cache de 30 dias)
  baixar_pncp.py             PNCP             -> trabalho/pncp   (cache por quinzena)
  gerar_painel.py            números, gráficos e tabelas  -> site/dados
  gerar_alertas.py           pontos de atenção            -> site/dados
scripts/checar_cpf.py        para a publicação se algum arquivo do site tiver algo com cara de CPF
site/                        página estática (index.html, painel.js, dash.js, estilo.css, dados/)
```

O GitHub Actions (`.github/workflows/atualizar.yml`) roda toda segunda-feira e pelo botão **Run workflow**: baixa as fontes, gera os dados, grava `site/dados` no repositório e publica `site/` no GitHub Pages. A primeira execução demora mais, porque o PNCP responde devagar; as seguintes usam o cache.

Para rodar no computador (Python 3.12, sem bibliotecas extras):

```
python scripts/atualizar.py trabalho site/dados
python -m http.server 8000 --directory site
```

## Privacidade

Os empenhos do portal trazem o CPF de pessoas físicas que receberam da Prefeitura, e o cadastro CNPJ traz nomes de sócios. Essas fontes ficam na pasta `trabalho/`, que não entra no repositório nem no site. O site publica só totais e:

- não lista pessoas físicas, só a quantidade e o valor somado;
- mostra empresário individual e MEI sem o nome e com o CNPJ parcial, porque os dois levam à pessoa;
- não mostra nomes de sócios.

## Ano seguinte

Os scripts leem o ano da variável `ANO` (padrão 2026). Para outro ano, acrescente em `scripts/gerar_alertas.py` os limites de dispensa do decreto vigente e o teto do MEI, e revise os textos de `site/index.html`, que citam 2026.
