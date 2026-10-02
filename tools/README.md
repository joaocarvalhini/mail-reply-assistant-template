# MRA Dev Supervisor (V0)

Ferramenta interna de desenvolvimento: tira o transporte manual entre Claude
Code, testes, Git e Codex. Não é produto e nunca chega a um servidor (o
`deploy/enviar.sh` envia uma allowlist que não inclui `tools/`).

Uma passagem, sem loop:

```
preflight → testes de baseline → Claude Code (1×) → guardas → testes depois
          → Codex read-only (1×) → decisão APPROVE / REVISE / HUMAN → relatório
```

Nada é commitado, enviado, integrado ou publicado. As alterações do Claude
ficam na árvore de trabalho e a decisão de integrar é sempre humana.

## Uso

A partir da raiz de uma **worktree dedicada**, numa branch de trabalho e com a
árvore limpa:

```powershell
.\tools\dev-supervisor.ps1 "Descrição da tarefa"
.\tools\dev-supervisor.ps1 -FicheiroTarefa .\tarefa.md
.\tools\dev-supervisor.ps1 "Descrição da tarefa" -DryRun     # preflight e comandos, sem agentes nem testes
.\tools\dev-supervisor.ps1 "Descrição da tarefa" -Complexa   # Claude com Opus
.\tools\dev-supervisor.ps1 -Smoke                            # depois de atualizar um CLI
```

Opções: `-ModeloClaude`, `-EsforcoClaude`, `-ModeloCodex`, `-EsforcoCodex`,
`-TimeoutClaude` (segundos). Fora do Windows, ou para as restantes opções:
`python tools/dev_supervisor.py --help`.

Modelos por omissão: Claude **Sonnet**, esforço high; Opus só com `-Complexa`
(tarefa classificada explicitamente como complexa) ou `-ModeloClaude opus`.
Codex **gpt-6-sol**, esforço high.

| Saída | Significado |
|---|---|
| 0 | APPROVE: o reviewer aprovou e o supervisor não impôs nada |
| 10 | REVISE: findings corrigíveis, ou falhas novas nos testes |
| 20 | HUMAN: decisão humana necessária (ver o relatório) |
| 30 | ABORT: o preflight ou a baseline falharam; nenhum agente correu |
| 130 | Cancelado (Ctrl+C); as alterações ficam onde estão |

APPROVE é a opinião do reviewer mais as guardas, não uma autorização de merge.

## Guardas

O preflight falha fechado (saída 30) quando:

- é o checkout principal e não uma worktree ligada;
- a branch é `main`, `master` ou `deploy/*`, ou o HEAD está destacado;
- a árvore não está limpa, há um merge/rebase/cherry-pick a meio, ou outro run
  tem o trinco da worktree;
- a worktree tem `.env*` ou `env/` (os testes podiam usar chaves reais);
- o `claude` não está na subscrição claude.ai ou o `codex` não tem sessão ChatGPT;
- o supervisor é lançado de dentro de outro run.

Durante o run:

- **Claude** corre com `-p --restricted`, só com `Read, Grep, Glob, Edit,
  Write, Bash`, sem MCP, com `--permission-prompts none`: o Bash só aceita
  git de leitura, as suites da CI e o `eval.py --triagem`; commits, push,
  stash, rede, deploy e outros agentes são negados. `--restricted` ignora as
  definições e os hooks do utilizador e do projeto, e também não carrega o
  `CLAUDE.md`: o supervisor põe o `AGENTS.md` dentro da prompt.
- **Codex** corre com `exec --sandbox read-only --ignore-user-config`, sem
  plugins, apps, browser nem computer use. A árvore é fotografada antes e
  depois: se mudou, a decisão é HUMAN.
- **Testes**: só uma lista fechada (a da CI, mais suites ligadas aos caminhos
  alterados); falha nova é a que não existia na baseline.
- Decisão HUMAN forçada quando o Claude falha, expira, mexe no Git, não altera
  nada ou diz `BLOQUEADO:`; quando o diff toca em governação, CI, deploy,
  migrations, dependências, configuração de agentes ou no próprio `tools/`;
  quando uma linha nova parece um segredo (o diff não sai para o Codex); e
  quando a revisão é inválida ou incoerente.
- Timeouts: Claude 30 min, Codex 15 min, cada suite 15 min. Expirar ou Ctrl+C
  mata a árvore de processos.

## Custo

Só as subscrições já autenticadas, nunca API:

- `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`,
  `CLAUDE_CODE_USE_BEDROCK/VERTEX/FOUNDRY`, `OPENAI_API_KEY`, `CODEX_API_KEY` e
  `OPENAI_BASE_URL` saem do ambiente dos agentes (o relatório diz quais, pelo
  nome). Em `-p`, o Claude usaria a `ANTHROPIC_API_KEY` se ela lá estivesse.
- `claude auth status` tem de dizer `claude.ai`/`firstParty` e
  `codex login status` tem de dizer `ChatGPT`; senão, ABORT.
- `--ignore-user-config` impede que um fornecedor configurado no
  `config.toml` do Codex entre no run.
- Nunca `--bare` (obriga o Claude a usar chave de API).

O que a ferramenta não consegue ver: o «extra usage» da conta Claude e os
créditos da conta ChatGPT transformam excesso de quota em custo. Confirmar
nas definições das contas que estão desligados.

## Evidência

Cada run grava em `<git-dir da worktree>/dev-supervisor/runs/<id>/` (fora da
árvore de trabalho: não aparece no `git status` e desaparece com
`git worktree remove`): `report.md`, `run.json`, a tarefa e as prompts, o
stream do Claude, `diff.patch`, os logs dos testes, a revisão do Codex. Tudo
passa por redação de segredos antes de ir para disco.

## Testes da ferramenta

```bash
python -m unittest discover -s tools
```

Sem rede e sem quota: agentes falsos (`testdata/fake_agent.py`) e
repositórios git temporários. O `-Smoke` é o complemento com os CLIs reais.

## Limites da V0

- Uma passagem só; o ciclo REVISE → Claude → Codex fica para depois, com
  número máximo de ciclos e gate humano (o `session_id` do Claude já fica no
  `run.json` para o retomar com `--resume`).
- O Claude pode correr testes que ele próprio escreveu: é a mesma confiança do
  fluxo manual; a allowlist não é uma sandbox.
- Diffs acima de 150 000 caracteres vão truncados para o Codex.
- Os hooks do utilizador no Claude não foram auditados; o `--restricted`
  desliga-os nos runs.
