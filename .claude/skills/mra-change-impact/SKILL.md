---
# GERADO a partir de .agents/skills/mra-change-impact/SKILL.md por .agents/skills/gerar_copias_claude.py.
# Não editar: editar a fonte e voltar a gerar.
name: mra-change-impact
description: Classifica o impacto de uma alteração no Mail Reply Assistant — domínios, risco, aprovação humana, contexto do Nível 2, testes dirigidos, porta do Dev Supervisor, nível de eval, skills e propriedades de segurança — com um script determinístico sobre o diff ou caminhos prováveis. Usar antes de decidir que contexto ler, que testes correr ou se é precisa eval paga.
disable-model-invocation: true
---

# MRA — impacto de uma alteração

Retira do raciocínio a classificação mecânica de uma alteração. O script decide;
o agente lê o resultado e age. Não substitui o `AGENTS.md` (sempre carregado)
nem a revisão.

## Quando usar

- Antes de editar: com os caminhos prováveis, para saber que contexto ler.
- Antes de testar ou de passar a vez: com o diff, para saber o que correr.
- Quando o Supervisor ou o orquestrador indicar esta skill.

## Quando não usar

- Perguntas sem ficheiros do repositório em jogo.
- Prioridades da beta: ler as fontes canónicas (`ROADMAP.md`,
  `docs/architecture/BETA-ARCHITECTURE.md`); não há skill para isso nesta V1.
- Dentro de um run do Supervisor: ele já corre a porta.

## Workflow

1. Classificar, a partir da raiz do repositório:
   - antes de editar: `python .agents/skills/mra-change-impact/scripts/classificar.py --texto --caminhos <caminhos prováveis>`
   - com alterações: `python .agents/skills/mra-change-impact/scripts/classificar.py --texto --base main`
   - sem `--texto` sai JSON (`mra-impacto/1`), para outra ferramenta consumir.
2. Ler só o contexto listado (rótulos do mapa do Nível 2, já resolvidos em
   ficheiros). Nível 3 só se faltar algo concreto.
3. `HUMAN`: a alteração exige aprovação humana antes de integrar. Não contornar.
4. `NÃO CLASSIFICADOS`: rever esses caminhos à mão; nunca os tratar como low.
5. Correr os checks dirigidos por ordem (do mais barato) enquanto itera. Antes
   de passar a vez, correr também a porta do Supervisor (o que ele correria).
   - Executar a partir de `argv`, `cwd` e `env` do JSON; a linha `humano` (e a do
     `--texto`) só serve para ler.
   - `escreve_estado` cria `estado/<loja>/`; `subprocessos` lança scripts locais;
     `requer` é uma pasta que tem de existir; `pago` nunca sem confirmar o custo.
6. Eval `pago_*`: invocar `mra-email-evals`. `pago_condicional` traz uma
   pergunta: responder com base no diff, por escrito, antes de decidir.
   `nao_informativo`: a prova são os testes indicados, não o `eval.py`.
7. Propriedades listadas: invocar `mra-control-plane-safety`.
8. `ORÁCULO ALTERADO`: o diff muda `expect*` ou tira/desativa testes; justificar
   cada um no relatório.
9. No relatório: o resumo `--texto`, os checks corridos e o resultado de cada um.

## Limites

- As regras (`regras.json`) são mantidas à mão; o grafo de testes vê imports
  estáticos (Python e JS) e nomes de ficheiro citados em testes, não imports
  dinâmicos nem subprocessos.
- A tabela é um pré-manifesto do V4 do Supervisor, não o manifesto aprovado.
  Mudá-la é caminho sensível: decisão humana.
- O Supervisor ainda não tem uma fronteira pública para isto: o script usa
  funções internas e valida o contrato (nomes, parâmetros, forma das suites,
  sondas) antes de confiar nelas. Import falhado, contrato quebrado ou falha em
  uso → high e HUMAN (`governanca_desconhecida`, com o motivo); não contornar.
- A medição histórica é de recall retrospetivo, não de precisão: pode pedir
  checks que não eram precisos.
