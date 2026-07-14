# Agente determinístico de tratamento de vendas Porsche

Este pacote transforma arquivos XLSX compatíveis com o schema fornecido sem usar IA. As regras foram convertidas para funções Python e para o arquivo configurável `schema_rules.json`.

## O que o agente faz

- valida se todas as 12 colunas obrigatórias estão presentes;
- mantém todas as colunas originais;
- insere cada coluna sanitizada imediatamente após sua coluna de origem;
- processa as linhas em fluxo (`read_only`/`write_only`), reduzindo o uso de memória em bases grandes;
- trata datas, modelos, ano, preço, quilometragem, pagamento, cidade, estado e entrega;
- cria a aba `Controle_Qualidade` e marca a quantidade de valores `INVALID` por campo;
- não chama APIs, modelos de linguagem ou serviços externos.

## Instalação

Requer Python 3.10 ou superior.

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

## Execução

```bash
python agente_tratamento_xlsx.py "Base de Dados.xlsx" "Base de Dados_tratada.xlsx"
```

Para selecionar uma aba e gerar também um relatório JSON:

```bash
python agente_tratamento_xlsx.py entrada.xlsx saida.xlsx --sheet Dados --report-json qualidade.json
```

As abas que não contêm o conjunto completo de colunas obrigatórias são copiadas sem tratamento. O conteúdo e as fórmulas são preservados, mas o modo de alto volume recria a formatação com um padrão simples e profissional; ele não replica integralmente estilos, imagens, gráficos ou macros do arquivo de origem.

## Regra adotada para datas

`SaleDateSanitized` é gerada como texto em `DD/MM/YYYY` somente quando a combinação existe no calendário gregoriano. Datas impossíveis, como `30/02/2024` e `31/04/2024`, fontes vazias e valores irreconhecíveis recebem `INVALID`. Valores com ordem alternativa reconhecível, como `2024/15/07`, são reorganizados e validados, resultando em `15/07/2024`.

## Alteração de regras

Os limites, nomes canônicos, aliases de pagamento e entrega, estados e fator de conversão estão em `schema_rules.json`. Alterações estruturais mais complexas devem ser acompanhadas por novos testes em `tests/test_sanitizers.py`.

## Testes

```bash
python -m unittest discover -s tests -v
```

## Escalabilidade

O processamento não carrega todas as linhas na memória. Ainda assim, XLSX é um formato ZIP/XML e costuma ser mais lento que CSV ou Parquet. Para milhões de linhas ou cargas frequentes, recomenda-se usar o mesmo módulo `sanitizers.py` em um pipeline CSV/Parquet e gerar XLSX apenas como camada final de entrega.
