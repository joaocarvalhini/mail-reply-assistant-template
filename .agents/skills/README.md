# Skills do repositório

Duas famílias, na mesma pasta (`.agents/skills/`, a convenção do Codex e do
standard Agent Skills):

- **Direção visual do website** (`browser-visual-qa`, `motion-interaction-director`,
  `premium-r3f-3d`, `premium-web-art-director`): anteriores a esta camada, só
  `SKILL.md`, sem cópia para o Claude Code.
- **Camada MRA** (`mra-*`), descrita aqui: três skills pequenas com scripts
  determinísticos. Tiram do raciocínio dos agentes o trabalho mecânico de
  classificar uma alteração, escolher testes e evals e inventariar a evidência
  de segurança do control plane.

| Skill | Pergunta a que responde | Script |
|---|---|---|
| `mra-change-impact` | Que domínio, risco, contexto, testes, eval e aprovação esta alteração pede? | `classificar.py` (+ `regras.json`) |
| `mra-email-evals` | Qual é a avaliação mínima suficiente, e quantos casos chegam ao modelo? | `subconjunto.py` |
| `mra-control-plane-safety` | Que testes existentes exercitam as propriedades multi-loja em jogo, com que alcance, e o que falta? | `propriedades.py` (+ `propriedades.json`) |

## O que a V1 demonstrou, e o que não

**A V1 não demonstrou poupança de tokens.** Na única comparação feita (n=1), a
pergunta com a skill usou mais tokens de input do que sem ela. A ideia de que
reduz a reconstrução manual de contexto continua por medir.

O benefício medido até agora:

- melhor seleção de testes no recorte histórico medido (ver Medições);
- routing explícito: o classificador diz que skill e que contexto usar;
- um inventário de evidência de segurança com deriva verificada.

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
- **Explicit-only.** Na V1 as três skills só correm quando invocadas (Claude
  `disable-model-invocation: true`; Codex `allow_implicit_invocation: false`).
  - Custo fixo de contexto medido no Claude: zero.
  - Um `SKILL.md` só entra quando é invocado (3,4–4,7 k caracteres).
- **Router explícito.** O campo `skills` do `classificar.py` diz que skill
  invocar. Hoje quem invoca é uma pessoa (`/mra-…` no Claude, `$mra-…` no Codex)
  ou o agente orquestrador. A ativação implícita só se liga se uma medição
  mostrar ganho líquido de contexto e triggers certos.
- **Comandos estruturados.** Todo o comando que os scripts devolvem vem como
  `argv`, `cwd` e `env`, mais uma linha `humano` derivada com quoting POSIX
  (`shlex`). Executar sempre a partir da estrutura, nunca da linha.

## Uma fonte, cópias geradas

- Editar só `.agents/skills/mra-*/SKILL.md` (portátil: `name`, `description`).
  O frontmatter do Claude fica em `agents/claude.json` e a política do Codex em
  `agents/openai.yaml`.
- `.claude/skills/mra-*/SKILL.md` é **gerado** e traz um cabeçalho «GERADO …
  não editar». O Claude Code só lê `.claude/skills/` e não se usam symlinks
  (`core.symlinks=false` no Windows). O gerador (`gerar_copias_claude.py`):
  - antes de tudo, exige que o destino seja exatamente `<raiz>/.claude/skills`,
    sem symlink, junction ou reparse point em `.claude` nem em `.claude/skills`,
    e que resolva para lá; senão não escreve nem lista nada;
  - valida todas as fontes antes de escrever e, se alguma falhar, não escreve nada;
  - escreve cada cópia de forma atómica, em UTF-8 e LF. O conjunto não é
    atómico: guarda o conteúdo original dos alvos geridos e, se algo falhar a
    meio, repõe o que já mudou. Se a reposição também falhar, pára com
    «ERRO FATAL» e a lista exata do que ficou por repor; `--verificar` deteta
    o estado residual e uma nova execução repara-o;
  - nunca toca em skills de `.claude/skills` que não são `mra-*` geradas;
  - remove uma cópia órfã só se for inequivocamente gerada (pasta `mra-*` com
    apenas o SKILL.md com o cabeçalho); uma cópia manual ou com ficheiros extra
    dá erro e fica intacta;
  - com `--verificar`, deteta diferenças e órfãos sem escrever.
- A `mra-beta-readiness` saiu da V1 por decisão da review independente:
  comprimia fontes normativas e podia perder informação ou frescura decisiva.
  As prioridades leem-se nas fontes canónicas (`ROADMAP.md`, `BETA-ARCHITECTURE.md`).

## Comandos

```
python .agents/skills/test_skills_mra.py                 # todos os testes da camada
python .agents/skills/gerar_copias_claude.py [--verificar]
python .agents/skills/mra-change-impact/scripts/medir_historico.py --ate main   # recall retrospetivo
```

Nem a CI nem o Supervisor correm os testes da camada (`.github/` e `tools/` ficam
fora desta branch). O `classificar.py` pede-os sempre que a alteração toca em
`.agents/skills/` ou `.claude/skills/`.

## Segurança dos scripts

- **`subconjunto.py`:**
  - Fixtures: só nomes relativos simples, sem `..`, caminhos absolutos ou
    symlinks, e resolvidos dentro da pasta de fixtures do banco.
  - Saída: uma pasta **nova** fora do repositório; ficheiros criados em modo
    exclusivo, nunca substituídos.
  - Loja: `--loja-dir` só aceita segmentos relativos simples (qualquer
    unidade, `C:foo` incluído, UNC, `\`, `:` e `..` são recusados), tem de
    estar fisicamente em `<repo>/lojas`, sem symlink, junction ou reparse point
    em `lojas/`, na loja, no `loja.toml` ou no banco, e ter `loja.toml`. A
    identidade é o `[loja] id` ou o nome lexical da pasta (como o runtime); um
    `--loja` que não coincida é recusado.
  - Banco: um banco fora da pasta da loja exige `--banco-externo` e sai como
    `casos_externos`; o banco de outra loja do repositório é recusado.
  - Triagem: a saída do `eval.py` é lida de forma estrita, com exatamente um
    resultado por caso e resumos coerentes. Qualquer código de saída
    inesperado, saída incompleta ou caso `ERRO` (sem veredito técnico) dá
    código 2, nunca verde nem «reprovada»: um ERRO não é evidência de pior
    qualidade.
  - Nunca imprime corpos de email.
- **`classificar.py`:**
  - O contrato com o Supervisor é verificado antes de se confiar nele (ver
    abaixo). Qualquer desvio dá high e HUMAN, com o motivo.
  - Nomes de módulo e de loja que entram em `argv` são validados.
- **`propriedades.py`:** só lê ficheiros e verifica o esquema; nomes de teste e
  headings em falta dão erro.

## Integração com o Dev Supervisor

- **Feito (contrato, sem tocar em `tools/`).** O `classificar.py` importa
  `tools/dev_supervisor.py` só para leitura. Usa `suites_do_repositorio`,
  `selecionar_suites`, `caminhos_sensiveis`, `caminho_sensivel`, `testes_retirados`
  e as constantes `CI_PYTHON`, `CAMINHOS_SENSIVEIS` e `PASTAS_SENSIVEIS`.
  - **São internals.** Por isso cada carregamento verifica nomes, parâmetros, a
    forma das suites e sondas semânticas (AGENTS.md é sensível, `.env` nunca se
    versiona).
  - **Fail-closed.** Import falhado, contrato quebrado, ou exceção ou valor
    fora do contrato em uso dão `governanca_desconhecida`, high e HUMAN, e
    nenhuma porta. Os retornos são verificados pelo tipo, não pela
    «verdade» do valor: `caminho_sensivel` só aceita `True` ou `False` reais;
    `caminhos_sensiveis` e `testes_retirados`, listas de textos; as suites
    escolhidas, a forma esperada.
  - `checks.porta` é a seleção real do Supervisor.
  - Uma fronteira pública e pura no Supervisor é trabalho futuro e não é desta
    branch.
- **Isolamento verificado.** Num `--smoke` do Supervisor com `.claude/skills`
  presente, o Claude restrito do Supervisor não lista nenhuma skill do projeto e
  mantém só `Edit, Glob, Grep, Read, Write`.
- **Para o V4 (Context Packs), não feito aqui.** O Supervisor monta o pacote a
  partir de `mra-impacto/1`: `contexto` → fontes, `skills` → instruções a anexar,
  e grava «contexto usado» no ledger. `regras.json` é um pré-manifesto. Adotá-lo
  como o manifesto do V4 é decisão humana, e mudá-lo já é caminho sensível
  (`.agents/`).
- **Para o V5 (routing).** `risco` e `humano` como sinais determinísticos da
  tabela de routing.

## Medições (2026-10-05, Windows, reais)

**Recall retrospetivo.** No recorte histórico definido, com as regras e o grafo
de hoje, contei os commits sem merge até `ae2c995` que alteram código e testes
que ainda existem (186 de 337). Para cada um, verifiquei se os testes alterados
nesse commit estão nos checks escolhidos:

| | `checks.alvo` | porta do Supervisor |
|---|---|---|
| Testes alterados no mesmo commit | 196/198 | 167/198 |
| O mesmo, sem as suites sempre ligadas (`test_assistente`, `test_shopify`, `test_descoberta`, `npm test` do app) | 64/65 | 34/65 |

**Isto não é previsão de recall futuro.**

- As regras foram escritas por quem conhece este histórico: pode haver overfitting.
- Não mede falsos negativos que historicamente ninguém testou.
- Não mede precisão, e o alvo pode pedir checks desnecessários.
- Proxy de coincidência com testes alterados no mesmo commit: 196 das 895
  unidades de teste escolhidas pelo alvo (mediana de 4 por commit). Não é
  precisão nem um limite dela, porque erra nos dois sentidos: um teste
  escolhido e não alterado pode ter sido necessário; um teste alterado pode ter
  sido irrelevante para a mudança medida. Só diz que o alvo escolhe com folga.
- As 2 falhas do alvo: `test_shopify` num commit só de `.github/`, e
  `test_onboarding` num commit só de `.gitignore`.

**Outras medições:**

| O quê | Resultado |
|---|---|
| Tempo estimado dos checks, mediana por commit | alvo 52,9 s; porta 44,5 s. O alvo não é mais barato, porque `test_assistente` importa quase tudo |
| Risco por ficheiro versionado (432) | low 105 · medium 137 · high 172 · critical 18 |
| Risco por commit (337) | low 22 · medium 68 · high 221 · critical 26. 104 dos 247 high/critical vêm só de caminhos que o Supervisor já marca como sensíveis |
| Custo fixo de contexto no Claude (prompt trivial, sonnet, medido com as quatro skills da primeira ronda) | 24 311 tokens sem as skills, 24 300 com elas: 0 |
| Baseline vs skill, n=1, «testes para `nucleo/agente_http.py`», sonnet | sem skill: 5 turnos, 82,6 k tokens de input, $0,088, falhou `test_verificar_host`. Com `/mra-change-impact`: 4 turnos, 107,2 k, $0,083, os 3 checks dirigidos, a porta e o risco. Indicativo: n=1 |

**Não medido:**

- os triggers no Codex;
- qualquer custo real de eval, porque não se fez nenhuma eval paga.

O `subconjunto.py` prevê **chamadas lógicas** (casos que chegam ao modelo), que
coincidem com o `eval.py --triagem`. Não são um limite de pedidos HTTP nem de
custo faturado: os retries do fornecedor podem aumentar os pedidos reais.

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
