# Skills do repositório

Duas famílias, na mesma pasta (`.agents/skills/`, a convenção do Codex e do
standard Agent Skills):

- **Direção visual do website** (`browser-visual-qa`, `motion-interaction-director`,
  `premium-r3f-3d`, `premium-web-art-director`): anteriores a esta camada, só
  `SKILL.md`, sem cópia para o Claude Code.
- **Camada MRA** (`mra-*`), descrita aqui: quatro skills pequenas com scripts
  determinísticos que tiram do raciocínio dos agentes o trabalho mecânico de
  classificar uma alteração, escolher testes e evals, provar propriedades de
  segurança e situar a beta.

| Skill | Pergunta a que responde | Script |
|---|---|---|
| `mra-change-impact` | Que domínio, risco, contexto, testes, eval e aprovação esta alteração pede? | `classificar.py` (+ `regras.json`) |
| `mra-email-evals` | Qual é a avaliação mínima suficiente, e quantas chamadas pagas custa? | `subconjunto.py` |
| `mra-control-plane-safety` | Que testes existentes provam as propriedades multi-loja em jogo, e o que falta? | `propriedades.py` (+ `propriedades.json`) |
| `mra-beta-readiness` | Qual é o próximo trabalho com mais impacto para a beta, e o que não é para agora? | `estado_beta.py` |

## Como funciona

```
tarefa ─► mra-change-impact (classificar.py, determinístico)
              ├─ contexto: rótulos do mapa do Nível 2 → ficheiros
              ├─ skills: mra-email-evals · mra-control-plane-safety · browser-visual-qa
              ├─ checks.alvo (dirigidos, do mais barato) · checks.porta (= Supervisor)
              └─ eval · propriedades · humano · risco
```

- **Permanente vs seletivo.** As regras universais (isolamento, fail-closed,
  nunca enviar, ações irreversíveis, identidade antes de dados de encomenda)
  continuam no `AGENTS.md`, sempre carregado. As skills só apontam para as fontes
  canónicas e nunca as copiam.
- **Progressive disclosure.** Nesta V1 as quatro skills são **explicit-only**
  (Claude `disable-model-invocation: true`; Codex `allow_implicit_invocation:
  false`). Custo fixo medido no Claude: zero (ver Medições). Um `SKILL.md` só
  entra quando é invocado (2,3–3,9 k caracteres). Os scripts devolvem resumos
  (`--texto`) em vez de documentos.
- **Router explícito.** O campo `skills` do `classificar.py` diz que skill
  invocar. Hoje quem invoca é uma pessoa (`/mra-…` no Claude, `$mra-…` no Codex)
  ou o agente orquestrador. A ativação implícita só se liga se uma medição
  mostrar ganho líquido de contexto e triggers certos.

## Uma fonte, duas cópias

- Editar só `.agents/skills/mra-*/SKILL.md` (portátil: `name`, `description`).
  O frontmatter do Claude fica em `agents/claude.json` e a política do Codex em
  `agents/openai.yaml`.
- `.claude/skills/mra-*/SKILL.md` é **gerado** (`python .agents/skills/gerar_copias_claude.py`)
  e diz que não se edita. Não há symlinks (`core.symlinks=false` no Windows).
  O Claude Code só lê `.claude/skills/`.
- Diferença entre agentes, assumida: a `mra-beta-readiness` corre no Claude como
  subagente Explore isolado (`context: fork`). No Codex corre na conversa. As
  instruções são as mesmas; nenhuma regra de segurança vive só numa extensão.

## Comandos

```
python .agents/skills/test_skills_mra.py                 # todos os testes da camada
python .agents/skills/gerar_copias_claude.py [--verificar]
python .agents/skills/mra-change-impact/scripts/medir_historico.py --ate main   # recall no histórico
```

Nem a CI nem o Supervisor correm os testes da camada (`.github/` e `tools/` ficam
fora desta branch). O `classificar.py` pede-os sempre que a alteração toca em
`.agents/skills/` ou `.claude/skills/`.

## Integração com o Dev Supervisor

- **Feito (contrato, sem tocar em `tools/`).** O `classificar.py` importa
  `tools/dev_supervisor.py` só para leitura: `suites_do_repositorio`,
  `selecionar_suites`, `caminhos_sensiveis`, `caminho_sensivel` e
  `testes_retirados`.
  - `checks.porta` é a seleção real do Supervisor.
  - Os caminhos sensíveis dão HUMAN.
  - Se o import falhar, o resultado sobe para high e HUMAN (`governanca_desconhecida`).
  - Os testes falham se o contrato mudar, e verificam que `checks.alvo` cobre as
    suites condicionais do Supervisor.
- **Isolamento verificado.** Num `--smoke` do Supervisor com `.claude/skills`
  presente: 15/15. O Claude restrito do Supervisor não lista nenhuma skill do
  projeto e mantém só `Edit, Glob, Grep, Read, Write`.
- **Para o V4 (Context Packs), não feito aqui.** O Supervisor monta o pacote a
  partir de `mra-impacto/1`: `contexto` → fontes e `skills` → instruções a anexar,
  e grava «contexto usado» no ledger. `regras.json` é um pré-manifesto. Adotá-lo
  como o manifesto do V4 é decisão humana, e mudá-lo já é caminho sensível
  (`.agents/`).
- **Para o V5 (routing).** `risco` e `humano` como sinais determinísticos da
  tabela de routing.

## Medições (2026-10-05, Windows, reais)

| O quê | Resultado |
|---|---|
| Recall da seleção de testes no histórico até `ae2c995`: 186 commits que mudam código e testes, testes do mesmo commit | `checks.alvo` **196/198**; porta do Supervisor 167/198 |
| O mesmo, sem as suites sempre ligadas (`test_assistente`, `test_shopify`, `test_descoberta`, `npm test` do app) | `checks.alvo` **64/65**; porta 34/65 |
| Falhas restantes do alvo | `test_shopify` num commit só de `.github/`; `test_onboarding` num commit só de `.gitignore` |
| Risco por ficheiro versionado (436) | low 105 · medium 137 · high 176 · critical 18 |
| Risco por commit (337) | low 22 · medium 68 · high 221 · critical 26. 104 dos 247 high/critical vêm só de caminhos que o Supervisor já marca como sensíveis (governança, `tools/`) |
| Tempo estimado dos checks, mediana por commit | alvo 52,9 s; porta 44,5 s |
| Custo fixo de contexto no Claude (prompt trivial, sonnet) | 24 311 tokens sem as skills, 24 300 com as quatro: **0** |
| Saída do `estado_beta.py` vs fontes que resume | 4,4 k vs 213 k caracteres |
| Saída do `classificar.py --texto` (um ficheiro de código) | 0,8–1,0 k caracteres |
| Baseline vs skill, n=1, a mesma pergunta («testes para `nucleo/agente_http.py`»), sonnet | sem skill: 5 turnos, 82,6 k tokens de input, $0,088, falhou `test_verificar_host`. Com `/mra-change-impact`: 4 turnos, 107,2 k, $0,083, os 3 checks dirigidos, a porta e o risco |

Leitura honesta:

- O ganho medido do `mra-change-impact` é de **recall e completude**, não de tempo
  de testes nem de tokens. Os checks dirigidos custam tanto como a porta, porque
  `test_assistente` importa quase tudo. A pergunta com a skill gastou mais tokens
  de input (o corpo da skill e a saída do script) e menos turnos.
- n=1 é indicativo, não prova. Uma primeira tentativa do par tinha um defeito de
  desenho (o prompt proibia correr o script) e foi descartada.
- As regras foram escritas por quem conhece este histórico, por isso o recall é
  um limite superior otimista.
- Não medido: triggers no Codex; a poupança da `mra-email-evals` em chamadas
  reais (não se fez nenhuma eval paga). O que se mediu foi que o número de
  chamadas pagas previsto bate com o `eval.py --triagem`.

## Skills externas (recomendação; nada instalado nem vendorizado)

| Skill | Origem | Para quê | Recomendação |
|---|---|---|---|
| `wrangler`, `workers-best-practices` | [cloudflare/skills](https://github.com/cloudflare/skills), Apache-2.0 | Como funciona a plataforma (Wrangler, D1, Workers) | Âmbito de utilizador, quando se mexe em `app/` ou `website/functions/`. Recusar o plugin completo por omissão: traz um servidor MCP remoto |
| `shopify` (Shopify AI Toolkit) / Dev MCP local | [shopify.dev/docs/apps/build/ai-toolkit](https://shopify.dev/docs/apps/build/ai-toolkit) | Schema Admin GraphQL, versões de API, validação de queries | Âmbito de utilizador, quando se mexe em `comercio/shopify.py`. Recusar a gestão de loja autenticada (ações sobre lojas reais) |

As invariantes do MRA (isolamento, leitura apenas, identidade antes de dados de
encomenda, contrato `Comercio`) continuam nas fontes do repositório; as skills
externas só dizem como as plataformas funcionam. Antes de instalar, rever o
conteúdo, os scripts, os hooks e a rede: é uma decisão humana (MCP e plugins são
caminho de revisão de segurança no roadmap do Supervisor).

## Manutenção

- Uma regra, propriedade ou skill nova muda ficheiros em `.agents/`, que é
  caminho sensível: a decisão é humana.
- Teste renomeado: `propriedades.py --verificar` falha até o `propriedades.json`
  ser atualizado.
- Depois de mudar regras, voltar a correr `medir_historico.py` e comparar com a
  tabela acima.
- Os tempos em `classificar.py` (`TEMPO_S`) foram medidos uma vez nesta máquina.
  Servem só para ordenar os checks.
