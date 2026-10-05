---
# GERADO a partir de .agents/skills/mra-control-plane-safety/SKILL.md por .agents/skills/gerar_copias_claude.py.
# Não editar: editar a fonte e voltar a gerar.
name: mra-control-plane-safety
description: Prova as propriedades de segurança do control plane multi-loja do Mail Reply Assistant (isolamento entre lojas, membership fail-closed, loja derivada do token, AGENT_TOKEN/HOST_TOKEN, replay de comandos, retry após resposta perdida, revisões desired/effective, autorização além do Cloudflare Access) com os testes existentes que as exercitam, e deteta lacunas. Usar em alterações ou desenho que toquem utilizadores, lojas, memberships, tokens, comandos, provisionamento, D1 ou sincronização runtime/control plane.
disable-model-invocation: true
---

# MRA — segurança do control plane

Propriedades verificáveis em vez de «ter cuidado com multi-tenancy». O mapa
propriedade → testes vive em `propriedades.json`; o script confirma que os
testes citados existem e dá os comandos mínimos para os correr.

## Quando usar

- O `mra-change-impact` lista `propriedades` ou indica esta skill.
- Desenhar ou alterar rotas, tokens, escopos, comandos, provisionamento,
  memberships, migrations D1 ou a sincronização runtime ↔ control plane.

## Quando não usar

- Alterações só ao motor de email, ao website ou a docs sem impacto em
  autorização (o classificador não lista propriedades).

## Workflow

1. Ver as propriedades em jogo e os comandos:
   `python .agents/skills/mra-control-plane-safety/scripts/propriedades.py --propriedade <id…>`
   (os ids vêm do `mra-change-impact`; sem ids, `propriedades.py` lista todas).
2. Correr esses comandos. Têm de passar todos, além dos checks do classificador.
3. Rota, credencial, comando ou escopo novo: escrever primeiro o teste negativo
   (outra loja, sem membership, token inválido/revogado/de outro âmbito, campo
   de loja vindo do cliente, replay, retry depois de resposta perdida) e
   registá-lo em `propriedades.json` com o nome exato.
4. Teste renomeado ou movido: atualizar `propriedades.json` no mesmo diff;
   `propriedades.py --verificar` tem de dar ok.
5. Propriedade `nao_implementada` que a tarefa passa a tocar (revisões
   desired/effective): implementar com os testes que a provam e mudar o estado
   no mesmo diff. Nunca a declarar coberta por testes relacionados.

## Regras

- Dizer «os testes X provam a propriedade em memória», nunca «garantido».
  As notas de cada propriedade dizem o que fica de fora (gate R8 ao vivo, SEG-01).
- A autorização nunca depende só do Cloudflare Access, e um `store_id`/`loja_id`
  vindo do cliente nunca autoriza: a fonte é o contrato da API (`app/CONTRATO-API.md`).
- Lacunas reportam-se tal como estão (`--lacunas`); não se inventa cobertura.
- Mudar `propriedades.json` é caminho sensível (decisão humana), tal como as regras.
