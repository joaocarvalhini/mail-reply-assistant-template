---
# GERADO a partir de .agents/skills/mra-control-plane-safety/SKILL.md por .agents/skills/gerar_copias_claude.py.
# Não editar: editar a fonte e voltar a gerar.
name: mra-control-plane-safety
description: Inventário de evidência das propriedades de segurança do control plane multi-loja do Mail Reply Assistant (isolamento entre lojas, membership fail-closed, loja derivada do token, AGENT_TOKEN e HOST_TOKEN, replay de comandos, retry após resposta perdida, revisões desired/effective, autorização além do Cloudflare Access). Diz que testes existentes exercitam cada uma, a que camada e com que alcance, o que fica de fora e que gates ao vivo estão abertos. Usar em alterações ou desenho que toquem utilizadores, lojas, memberships, tokens, comandos, provisionamento, D1 ou sincronização runtime/control plane.
disable-model-invocation: true
---

# MRA — segurança do control plane

Propriedades verificáveis em vez de «ter cuidado com multi-tenancy». O
`propriedades.json` é um **inventário de evidência, não uma garantia**. Por
propriedade diz:

- os testes que a exercitam, pelo nome exato e pelo tipo (`unitario`, `rota`,
  `cliente`, `config`, `processo`);
- o alcance demonstrado e o que fica de fora;
- os gates ao vivo por fechar.

Estados possíveis:

- `evidencia_local`: os testes cobrem o alcance declarado.
- `evidencia_parcial`: há superfícies, exceções ou gates em falta.
- `nao_implementada`: a funcionalidade ainda não existe.

## Quando usar

- O `mra-change-impact` lista `propriedades` ou indica esta skill.
- Desenhar ou alterar rotas, tokens, escopos, comandos, provisionamento,
  memberships, migrations D1 ou a sincronização runtime ↔ control plane.

## Quando não usar

- Alterações só ao motor de email, ao website ou a docs sem impacto em
  autorização (o classificador não lista propriedades).

## Workflow

1. Ver o alcance, as lacunas e os comandos:
   `python .agents/skills/mra-control-plane-safety/scripts/propriedades.py --propriedade <id…>`
   (os ids vêm do `mra-change-impact`; sem opções, um resumo de todas).
2. Correr os comandos (executar a partir de `argv`/`cwd`; a linha `humano` é
   só para ler). Têm de passar todos, além dos checks do classificador.
3. A alteração toca uma superfície que está em `fora_do_alcance` ou que não
   é citada (rota, credencial, comando ou escopo novo)? Escrever o teste
   negativo nessa superfície: outra loja, sem membership,
   token inválido/revogado/de outro âmbito, loja vinda do cliente, replay,
   retry depois de resposta perdida. Registá-lo em `propriedades.json` com
   nome exato, tipo e alcance.
4. Teste renomeado ou movido: atualizar `propriedades.json` no mesmo diff;
   `propriedades.py --verificar` tem de dar ok.
5. Propriedade `nao_implementada` que a tarefa passa a tocar (revisões
   desired/effective): implementar com os testes que a exercitam e mudar o
   estado no mesmo diff. Nunca contar testes `relacionados` como evidência.

## Regras

- Reportar como «os testes X exercitam o alcance Y, na camada Z», nunca
  «garantido» nem «em todas as rotas» sem um teste que as percorra.
- Um gate ao vivo aberto (R8) mantém a propriedade em `evidencia_parcial`.
- A autorização nunca depende só do Cloudflare Access, e um `store_id`/`loja_id`
  vindo do cliente nunca autoriza: a fonte é o contrato da API (`app/CONTRATO-API.md`).
- Lacunas reportam-se tal como estão (`--lacunas`); não se inventa cobertura.
- Mudar `propriedades.json` é caminho sensível (decisão humana), tal como as regras.
