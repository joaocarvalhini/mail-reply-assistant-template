---
title: Alojamento híbrido — a instalação antiga fica, as novas partilham host
type: decision
status: accepted
tags:
  - template
  - deploy
---

# Alojamento híbrido

**Data:** 2026-09-10
**Estado:** aceite

## Decisão

A instalação que já corre em produção **fica no servidor dela** e não é
reestruturada. Os clientes seguintes coexistem num host novo, cada loja com o
seu processo, o seu `LOJA_DIR`, o seu estado e os seus segredos.

## Contexto

Até aqui era um servidor por loja, por omissão e não por decisão: o `.env` é
por pasta de instalação, e isso tornava impossível pôr duas lojas na mesma
máquina sem lhes dar o mesmo ficheiro de credenciais. Nada no repositório dizia
isso; descobria-se ao tentar.

Com dois ou três clientes a entrar, a pergunta teve de ser respondida de
propósito.

## Opções consideradas

| Opção | Porque não |
|---|---|
| **Um servidor por cliente, sempre** | O isolamento é real e é o mais forte que há. Mas N máquinas para manter, atualizar e vigiar, e o trabalho por cliente continuava a crescer onde mais custa: na operação |
| **Consolidar tudo, incluindo a instalação antiga** | Migrar uma loja em produção é mover estado, cursor e credenciais com o assistente parado. Risco real, benefício nenhum para essa loja |
| **Híbrido** (escolhida) | A loja antiga não corre risco nenhum, e as novas nascem já na forma que se quer |

## Consequências

- O `ENV_FILE` deixou de ser conveniência e passou a **pré-requisito**: sem ele,
  duas lojas no host novo partilhariam segredos. Está fechado em
  `nucleo/config.py`, com um teste que confirma que os dois ficheiros nunca são
  lidos ao mesmo tempo.
- As unidades passaram a ser modelo (`assistente@.service`). As antigas ficam no
  repositório enquanto houver uma instalação a usá-las.
- O `frota.toml` tem de suportar as duas formas ao mesmo tempo — lojas em hosts
  diferentes e várias lojas no mesmo host — e suporta, por construção: a
  topologia é uma lista, e o `situacao.py` não sabe onde corre.
- O blast radius do host novo é maior do que o de uma máquina por cliente: quem
  o comprometer alcança as caixas de todas as lojas que lá estiverem. É o preço
  aceite, e é o que a revisão a seguir tem de pesar.

## Revisitar quando

- Houver mais de ~6 lojas no mesmo host;
- Um cliente exigir isolamento físico por contrato;
- A instalação antiga precisar de ser migrada por outra razão (mudança de
  fornecedor, fim de vida da máquina) — é a altura de a trazer para o host novo,
  e não antes;
- A Fase C introduzir armazenamento central: nessa altura a pergunta muda de
  "que máquina" para "que credencial alcança o quê", e esta decisão deixa de ser
  a que manda.
