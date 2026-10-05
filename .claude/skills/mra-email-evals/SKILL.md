---
# GERADO a partir de .agents/skills/mra-email-evals/SKILL.md por .agents/skills/gerar_copias_claude.py.
# Não editar: editar a fonte e voltar a gerar.
name: mra-email-evals
description: Escolhe e corre a avaliação mínima suficiente para uma alteração ao comportamento do modelo no Mail Reply Assistant (prompt núcleo, KB ou voz de uma loja, esquema, taxonomia, modelo/fornecedor, triagem, texto ou imagens enviados ao modelo), subindo a escada testes → eval.py --triagem → eval paga dirigida → eval completa, e prevê quantos casos chegam ao modelo antes de gastar. Usar quando o mra-change-impact indicar eval triagem ou paga.
disable-model-invocation: true
---

# MRA — evals de email

Escolhe a avaliação mais barata que prova o suficiente. A decisão de partida
vem do campo `eval` do `mra-change-impact`; esta skill diz como a executar.
Nunca «sem eval» por a alteração parecer pequena; nunca «completa» por omissão.

## Quando usar

- `eval.nivel` é `triagem`, `pago_condicional` ou `pago_obrigatorio`.
- Antes de um deploy que leve alterações ao prompt ou à KB.

## Quando não usar

- `nenhuma`: a prova são os testes.
- `nao_informativo`: o `eval.py` chama `decidir()`, não `processar()`. A
  identidade, os compromissos e os fios provam-se pelos testes indicados.
- Replay (`reprocessar.py`, `medir_deriva.py`) nunca é gate neste repositório:
  precisa de credenciais e da base real, não passa identidade, compromissos nem
  imagens, e não é determinístico. Serve para procurar padrões numa instalação.

## Escada

1. **Testes** dirigidos do `mra-change-impact`. Verdes antes de subir.
2. **Triagem grátis** em cada loja de `eval.lojas`:
   `LOJA_DIR=lojas/<loja> python eval.py --triagem`. Exige 0 FALHA e 0
   clientes perdidos. Se o nível é `triagem`, termina aqui.
3. **`pago_condicional`**: responder por escrito à pergunta, com base no diff.
   «Não», com justificação verificável: termina na triagem. «Sim» ou dúvida:
   passa a obrigatório.
4. **Eval paga dirigida**: montar o subconjunto e ver quantos casos chegam ao modelo:
   `python .agents/skills/mra-email-evals/scripts/subconjunto.py --loja <loja> [filtros]`

   | Alteração | Filtro |
   |---|---|
   | KB, voz ou exemplos da loja X | só a loja X; filtros abaixo se o tema for identificável |
   | Secção do prompt sobre fios | `--com-campo historico` |
   | Dados de encomenda, identidade, sem número | `--com-campo dados_encomenda aviso_identidade` |
   | Fotografias ou anexos | `--com-campo imagens nota_anexos` |
   | Compromissos | `--com-campo compromissos expect_compromisso expect_sem_data_de_compromisso` |
   | Categoria ou motivo | `--categoria <valores>` ou `--com-campo expect_categoria` |
   | Corpo, resposta vazia, parcial | `--com-campo expect_corpo expect_sem_corpo expect_parcial expect_sem_parcial` |
   | Esquema, taxonomia, modelo, fornecedor, regras gerais do prompt | o banco inteiro de cada loja (sem filtro) |

   Um filtro que não apanha nenhum caso é uma lacuna de cobertura: reportá-la
   e usar o banco inteiro da loja, nunca concluir que não é precisa eval.
   O script imprime as **chamadas lógicas previstas** (casos que passam a
   triagem) e o comando, em `argv` estruturado. Não é um limite de pedidos HTTP
   nem de custo faturado: os retries do fornecedor podem aumentar os pedidos
   reais. Só correr com orçamento autorizado pela tarefa; senão, parar e pedir
   com esse número e essa ressalva.
   Saída: 0 triagem verde; 1 triagem reprovada (FALHA ou clientes perdidos);
   2 entrada recusada, erro a correr ou a ler o `eval.py`, ou qualquer caso
   `ERRO` (sem veredito técnico: o conjunto não tem veredito, e um ERRO nunca
   conta como pior qualidade). Nunca tratar 2 como verde.
5. **Variância**: uma falha isolada repete-se 2–3 vezes antes de se chamar
   instabilidade. Comparar caso a caso: um agregado igual não prova ausência de
   regressão.
6. **Eval completa**: uma vez no fim, antes de deploy de prompt ou KB (o gate do
   `deploy/enviar.sh` só corre a triagem).

## Dados

- No repositório só há bancos fictícios: `lojas/exemplo` (molde congelado) e
  `lojas/prova`. Têm poucos metadados, por isso hoje o recorte robusto é por
  loja.
- A loja é a pasta `--loja-dir` (relativa, em `lojas/`, sem unidade nem `..`)
  ou, sem ela, `lojas/<--loja>`. Um id diferente do nome da pasta exige
  `--loja-dir`; `--loja` só verifica que coincide com o `[loja] id` ou com o nome
  da pasta. A identidade no relatório é o `[loja] id` ou, sem ele, o nome da
  pasta, como no runtime.
- `casos_da_loja` só para lojas fisicamente em `<repo>/lojas`: `lojas/`, a loja,
  o `loja.toml` e o banco não podem ser symlinks, junctions nem reparse points.
  Dados fora disso entram só como banco externo.
- Os casos reais vivem na instalação (`eval/`, ignorado pelo Git). A eval paga
  com casos reais corre lá: `--casos <ficheiro> --banco-externo --loja-dir <LOJA_DIR relativo>`.
  Um banco fora da pasta da loja só é aceite com `--banco-externo`, e sai marcado
  como `casos_externos`; o banco de outra loja do repositório é recusado.
- O subconjunto vai para uma pasta nova (temporária, ou `--saida` que ainda não
  exista) fora do repositório; nada é escrito por cima. Fixtures só com nomes
  relativos simples, sem `..` nem symlinks. Apagar a pasta no fim.
- Nunca copiar casos, corpos de email ou `.env` para o relatório, a skill ou o Git.

## Relatório

Degraus corridos, lojas, origem do banco, chamadas lógicas previstas e feitas, ids que falharam,
e a justificação de cada degrau não corrido.
