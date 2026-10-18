---
title: Sincronizar a documentação para o ramo de estudo
type: guide
status: implemented
tags:
  - template
  - operacao
  - documentacao
---

# Sincronizar a documentação para o ramo de estudo

> **Pergunta que este documento responde:** como se leva, com segurança, a
> documentação aprovada da `main` para o ramo privado `docs/chatgpt-study`
> (worktree irmã `MRA-chatgpt-study`) que o ChatGPT consulta — sem push, sem
> rede e sem relaxar as regras do guia manual desse ramo.

**Autoridade:** o código manda (`docs_sync.py`, `docs_sync_allowlist.txt`,
`test_docs_sync.py`). O guia manual `docs/chatgpt-study/README.md` só existe no
ramo de estudo; esta automatização cumpre-o: HEADs confirmados, cópia de
Markdown explícito, revisão de segredos e dados pessoais, commit documental e
publicação só com aprovação humana. Onde este documento divergir do código, o
erro é deste documento.

## Quando correr

Depois da integração aprovada: o `--anotar … --desfecho integrado` do Dev
Supervisor feito e o merge já em `main`. Corre-se **à mão**. O Dev Supervisor
não chama este módulo e nenhum código de produção o importa.

## Comandos

Na raiz do repositório (ou com `--repo <pasta>`):

```
python docs_sync.py                       # dry-run (omissão): mostra o plano, não escreve
python docs_sync.py --aplicar --head-esperado <HEAD>
python docs_sync.py --recuperar
```

- O dry-run mostra fonte, destino, HEAD do ramo documental, ficheiros
  novos/alterados/removidos/iguais, **todos** os bloqueios, o commit que faria,
  a comparação com `origin/main` local e os **candidatos** (`.md` da `main`
  fora da allowlist, nunca exportados). Gera e analisa em memória também o
  `ESTADO-DO-MRA.md` e o `sync-manifest.json` (assuntos de merge incluídos) e
  devolve o código de saída que o `--aplicar` devolveria (também corre as
  verificações do guia manual descritas abaixo). Não escreve no repositório nem
  na worktree; só usa uma pasta temporária fora deles para o `git diff --check`.
- O `<HEAD>` para `--head-esperado` tira-se do dry-run (linha «destino»).
- `--fonte <sha>` escolhe outro commit da `main` (omissão: a ponta). Um commit
  que não seja alcançável a partir de `main` é recusado.
- `--worktree <caminho>` tem de coincidir com a worktree que o Git associa ao
  ramo; só o caminho dado pelo Git é usado.
- `--silencioso` (para automatismos) devolve sempre 0; o resultado vai para o
  log e para uma linha no stderr, para uma falha nunca travar outro processo.
  Com argumentos inválidos também fica registo no log (código 3, erro `argumentos`).

No fim de `--aplicar` o módulo **imprime, sem executar,** o comando de
publicação (`git -C "<worktree>" push origin docs/chatgpt-study`). Exige
aprovação humana explícita. Nunca faz push, fetch, merge, rebase, deploy nem
rede; só usa refs `origin/...` que já existam localmente (ver «Verificações do
guia manual»).

## O que faz

1. Resolve o commit fonte para o SHA completo e lê tudo do objeto Git
   (`ls-tree`, `cat-file`), nunca da árvore de trabalho. A allowlist também se
   lê desse commit.
2. Só exporta ficheiros por caminho exato na allowlist, a acabar em `.md`, que
   existam na fonte como ficheiros normais (não symlink, não submódulo) e
   passem o filtro de conteúdo. A denylist em código tem prioridade.
3. Analisa **todos** os ficheiros antes de escrever. Se um só for bloqueado,
   nada é escrito nem commitado (falha fechada) e o relatório diz o ficheiro e
   a regra, nunca o excerto.
4. Reconfirma, só por leitura, que o HEAD do ramo documental é o do plano, que
   a worktree está limpa e que os caminhos do plano continuam sem ligações;
   qualquer diferença recusa sem escrever (código 3). Depois escreve os
   ficheiros, o `ESTADO-DO-MRA.md` e o `sync-manifest.json` (ambos em
   `docs/chatgpt-study/`) e repete a reconfirmação imediatamente antes do
   commit: HEAD igual, só os caminhos do plano alterados e, no índice e na
   worktree, exatamente os bytes que foram analisados e registados no manifesto
   e, no índice, entradas de modo 100644 lidas com `git ls-files -s` (outro
   conteúdo ou outro modo, como symlink ou executável, recusa com o código 3).
   Um objeto em falta dá o código 4: todos os comandos Git correm com
   `GIT_NO_LAZY_FETCH=1`, `GIT_TERMINAL_PROMPT=0` e `GIT_ASKPASS` vazio, por isso
   nada é buscado ao remoto. Cria **um commit novo,
   filho do HEAD do ramo**, sem hooks, com a identidade já configurada e a
   mensagem fixa (SHA curto e completo da fonte e o trailer de atribuição
   `TRAILER` de `docs_sync.py`, igual ao dos commits recentes da `main`). O
   diff do commit só pode ter caminhos da allowlist, ficheiros que saíram da
   allowlist e constavam do manifesto anterior, e os dois ficheiros de estado.
5. Com a mesma fonte e a mesma allowlist, uma segunda execução não cria commit
   (`sem alterações`). Os ficheiros que saíram da allowlist e constam do
   manifesto anterior são removidos no commit seguinte; nada mais é apagado e o
   código herdado do ramo nunca é tocado.

O estado só afirma factos do Git e dos ficheiros: commit fonte completo, data
UTC, SHA-256 da allowlist e de cada ficheiro, removidos, o HEAD do ramo antes
(o pai do commit), os últimos merges da `main` («integrações recentes») e que o
conteúdo do ramo fora do manifesto é herdado. **Não verifica testes, deploy nem
estado de produção.**

O estado **não contém o SHA do próprio commit** (seria circular). O commit
resultante é o que contém esses ficheiros: para o identificar, na worktree do
ramo, `git log -1 -- docs/chatgpt-study/sync-manifest.json`. O SHA completo do
HEAD depois aparece na consola e no log JSONL (`head_depois`), nunca no ficheiro
versionado.

## Verificações do guia manual

Só com refs locais; nunca fetch:

- O HEAD de `origin/main` local é comparado com a fonte e, se divergirem, o
  relatório (dry-run e `--aplicar`) traz um aviso. Sem a ref local, diz que não
  comparou.
- Antes de escrever (no dry-run e no `--aplicar`) corre-se `git diff --check`
  sobre o conteúdo exato a commitar, numa cópia temporária fora do repositório
  (falha fechada: qualquer problema de espaços em branco dá o código 4, sem
  escrever nada). No `--aplicar` repete-se sobre o índice, já escrito; aí uma
  falha deixa o marcador, a repor com `--recuperar`.
- Se `origin/docs/chatgpt-study` existir localmente, o diff entre essa ref e o
  HEAD do ramo documental só pode tocar caminhos permitidos; caso contrário dá
  o código 4 antes de escrever, também no dry-run. Se a ref não existir, não há
  esta verificação.

**Modelo de ameaças:** a ferramenta protege contra conteúdo sensível nos
documentos e contra erros e corridas acidentais com outros processos locais; não
pretende resistir a um atacante com escrita simultânea no mesmo repositório, além
de detetar e recusar o que a reconfirmação já verifica.

## Saídas

| Código | Significado |
|--------|-------------|
| 0 | sincronizado, `sem alterações` ou dry-run concluído |
| 2 | bloqueado por conteúdo (nada foi escrito) |
| 3 | recusado por pré-condição (fonte, destino, allowlist, argumentos, trinco) |
| 4 | falhou |
| 5 | recuperação necessária (marcador `sync-pendente`) |

## O que bloqueia

Pré-condições do destino (código 3): worktree do ramo ausente ou igual à
principal, noutro ramo, suja, com merge/rebase/cherry-pick/revert a meio, HEAD
diferente do esperado ou do plano (também imediatamente antes do commit),
snapshot inicial que não é antecessor do HEAD, sem identidade Git configurada,
destino que passe por symlink ou junção, manifesto anterior malformado, trinco
ocupado.

Conteúdo (código 2), por nome de regra: `utf8` (não é UTF-8 válido), `nulo`,
`tamanho` (acima de 1 MiB), `chave-privada` (cabeçalho, corpo ou rodapé de
qualquer tipo de chave privada PEM), `token` (prefixos de fornecedores
comuns), `jwt`, `bearer`, `url-credenciais`, `atribuicao-segredo` (chave,
segredo, token ou palavra-passe seguidos de `:` ou `=` e de um valor com 16 ou
mais caracteres não brancos (as aspas de abertura e de fecho não contam; uma
aspa escapada dentro do valor conta como um carácter), em
qualquer alfabeto e com nomes de qualquer tamanho; a
procura é de custo linear: 1 MB de «a» analisa-se em bem menos de 1 segundo), `email` e
`telefone` (exceto placeholders e domínios `example.*`), `ip` (exceto
loopback e blocos de documentação), `caminho-utilizador` (caminhos absolutos
de utilizador da máquina) e `marcador-cliente` (marcadores explícitos de dados
de cliente). Na dúvida, bloqueia. Também os dois ficheiros de estado gerados
passam pelo filtro (um assunto de merge com um email, por exemplo, bloqueia).

A regra de chave privada é construída por componentes no código (hífenes,
palavras de início/fim e o nome da chave) e é equivalente ao padrão literal; os
testes montam as amostras da mesma maneira.

Exceções por ficheiro e regra só existem em `EXCECOES` (em `docs_sync.py`),
com motivo, numa alteração versionada e revista — nunca por linha de comando.
`utf8`, `nulo`, `tamanho` e `chave-privada` não se excecionam.

## Recuperação

Antes de tocar nos ficheiros, `--aplicar` escreve o marcador `sync-pendente`
no git-dir da worktree documental e remove-o no fim. Se o processo morrer a
meio, a execução seguinte recusa com o código 5. Para repor:

```
python docs_sync.py --recuperar
```

Repõe exatamente os caminhos que o marcador regista (`git restore` dos que
existem no HEAD; `git rm --cached` e remoção dos novos). Nunca usa `reset` nem
`clean`: ficheiros do utilizador fora desses caminhos ficam como estavam. O
marcador guarda o HEAD de antes e `--recuperar` **recusa (código 3)** se o HEAD
atual for outro, sem repor nada: nesse caso o marcador mantém-se para inspeção
manual. Um marcador ilegível dá 5 e também se mantém.

O trinco é do kernel (um processo de cada vez; não fica trinco órfão). O log
JSONL só cresce, em `<git-dir comum>/docs-sync/log.jsonl`, com data, modo, fonte,
resultado e códigos — sem conteúdo de documentos. O dry-run não escreve no log.

## Ampliar a allowlist

Acrescentar uma linha a `docs_sync_allowlist.txt` (caminho exato, `.md`,
relativo à raiz) numa alteração versionada e revista. O módulo nunca a altera.
Um glob, um diretório, um caminho fora do repositório ou uma entrada da
denylist faz o carregamento falhar (código 3). Um candidato listado no dry-run
só entra por decisão humana.

## Testes

```
python -m unittest test_docs_sync
```

Os testes criam repositórios Git temporários (um por classe, reposto em cada
teste); não usam rede, não leem o repositório real nem a worktree real do ramo
de estudo, e a suite termina em bem menos de 60 segundos.

## Decisões pendentes

Nada disto foi decidido pela implementação:

- **`docs/case-study/`** (caso de cliente real) fica excluído por omissão;
  incluí-lo, total ou parcialmente, é decisão humana.
- **Menções ao cliente do case study** em documentos da allowlist (uma decisão
  e um runbook): não há regra que as bloqueie; a revisão humana da allowlist é
  quem as aceita.
- **Quatro documentos fora da allowlist** porque o filtro os bloqueia hoje: o
  modelo de ameaças do Dev Supervisor (regra `chave-privada`), `admissao-de-uma-loja.md`
  (`ip`), `como-acrescentar-uma-loja.md` (`email`, `ip`) e
  `como-preparar-um-host.md` (`atribuicao-segredo`, por um exemplo de variável
  de ambiente com valor longo). Entram se forem redigidos ou se houver decisão
  sobre exceções.
- **Ligação automática** ao `--anotar … --desfecho integrado`, CI, GitHub
  Actions ou hooks: fora de âmbito; hoje é sempre manual.
- **Publicação:** o `push` é sempre humano, depois de rever o commit local.
- **Outros documentos** (`tools/`, `app/`, `website/`, `README.md` da raiz,
  `docs/README.md`, `docs/website-v3/`): não estão na allowlist inicial.
- Cada nova ponta da `main` gera um commit documental (a fonte mudou), mesmo
  que nenhum documento exportado tenha mudado.
