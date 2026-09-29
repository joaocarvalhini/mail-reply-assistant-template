# M2-D — bootstrap do host: fronteira de confiança — 29/09/2026

Nível 3. Registo factual das decisões de segurança do bootstrap do host
(branch `feat/m2-d-host-bootstrap`, fix passes 1 a 3 sobre a review
independente, e o fecho do scope da beta). Não é fonte de verdade: o comportamento está em
`deploy/preparar-host.sh`, `deploy/enviar-referencia.sh`,
`deploy/verificar_host.py` e nos testes `test_verificar_host.py`; o
procedimento no runbook `docs/template/como-preparar-um-host.md` (D.3). A
primeira execução num host real está no fim. Proveniência: pedidos humanos das
sessões de 28–29/09/2026; a aceitação final depende da re-review.

## A fronteira

- Tudo em `/opt/assistente` (árvore e `.venv`) é do `assistente`. Root nunca
  executa nem importa código de lá: o bootstrap e o preflight correm da
  referência root-owned `/root/mra-bootstrap`; o Python do venv só corre como
  `assistente` (`runuser`, `-I`); helper, sudoers e units instalam-se da
  referência, nunca da árvore.
- A referência é o payload inteiro do `enviar.sh` (a `COMUNS` dele, lida por
  uma só função, `ler_comuns`), e o bootstrap prova que a árvore é, byte a
  byte, esse payload.

## Bytecode Python (fix pass 2)

- Um `__pycache__/x.pyc` com o mtime e o tamanho do `x.py` no cabeçalho é
  carregado em vez do `x.py`, mesmo com `-B` (reproduzido). Uma prova que
  ignora `__pycache__` não prova o código que corre.
- Decisão: caches derivadas não se ignoram nem se comparam — o bootstrap
  apaga-as (como `assistente`, só nas pastas da `COMUNS` e na raiz, sem
  seguir symlinks, verificando tudo antes de apagar) e a prova recusa
  qualquer bytecode que a referência não tenha. `.pyc` soltos (importáveis
  sem fonte) não são cache: não se apagam, recusam-se.
- O `provisionador.service` corre com `PYTHONDONTWRITEBYTECODE=1`; o
  `sincronizar@.service` não foi tocado (o `Environment=` e o `ExecStart`
  estão fixos pelos testes do M2-E congelado).

## Garantias que se revelaram falsas (corrigidas)

- Pass 2: «uma cache surgida entre a limpeza e a prova faz a prova parar».
  Falso: um `.pyc` escrito numa pasta já percorrida acaba em PASS.
- Pass 3: «com o runtime quiescente antes e depois, e uma última procura de
  bytecode, a prova vale para toda a janela». Falso: um escritor transitório
  escreve depois da última procura numa parte já percorrida, acaba, e deixa
  todos os gates verdes. Duas leituras e um scan não provam estabilidade
  contínua de uma árvore gravável pelo `assistente`, e mais passagens também
  não provariam.

## Decisão: o bootstrap da beta é só pré-GO

- Para a beta, `preparar-host.sh instalar` (e `base`) só é suportado num host
  novo, antes do primeiro GO. Um host com evidência durável de ter passado o
  GO é recusado antes de qualquer mutação. A evidência é o estado que o
  runtime já deixa (sem marcador novo): `estado/.host/provisionador.{lock,db}`,
  `estado/<loja>/loja.txt`, `env/<loja>.env`, `lojas/<loja>` além do molde,
  units do produto ativadas em `*.wants/`.
- Não se promete estabilidade atómica de uma árvore gravável pelo
  `assistente`. A prova do payload vale no momento da instalação de um host
  novo — e depois o `assistente` pode mudar a árvore (código que corre como
  ele: não é escalada para root, mas deixa de ser «o mesmo commit»). O `.venv`
  está fora da prova.
- As verificações de runtime (processos, units, cron, antes e depois) e a
  última procura de bytecode ficam como defesa adicional fail-closed contra
  runtime conhecido ativo — não como prova de atomicidade.
- Atualizar o runtime de um host depois do GO fica fora do M2-D (runbook,
  lacuna L13). Desenho futuro recomendado, não aprovado: releases imutáveis
  root-owned, só leitura para o `assistente`, com publicação e troca
  controladas.

## Primeiro bootstrap real (29/09/2026, pré-GO)

- VPS Ubuntu 26.04.1 LTS limpa (systemd 259, Python 3.14), commit `7bdc652`
  de `feat/m2-d-linux-real`; o Codex reviu esse commit e respondeu READY TO
  USE para o primeiro bootstrap pré-GO (relatado pelo operador).
- O `enviar.sh` falhava no primeiro envio: a confirmação pós-envio exigia o
  `.venv`, que só o `instalar` cria. Corrigido em `7bdc652` — só num host
  por instalar (sem `.venv`/`env/`/`estado/`, referência presente,
  `LOJA_DIR=lojas/exemplo`) a confirmação passa para o `comparar_payload`.
- D.3.0–D.3.3 verdes: o `instalar` provou 102 ficheiros do payload byte a
  byte contra a referência e deixou o `provisionador.timer` disabled.
- E.2: o `cat` com Ctrl-D por `ssh -t` a partir do PowerShell não terminou
  e deixou um `.host.env` inválido (removido). O E.2 que funcionou manda só
  o token por stdin de `ssh -T` (sem pseudo-TTY), validado nos dois lados, e
  cria o ficheiro como `assistente` com `set -C` (104 bytes, 600).
- C5: um primeiro HOST_TOKEN foi revogado antes de uso (linha `hosts` apagada
  com `visto_em` NULL e nenhum job a referenciá-la); o host `beta-1` foi
  registado de novo no pool `beta`.
- Preflight `pre`: PASS; único WARN `seg01` (esperado).
- Runbook E.2 passou a ser esse método; L4 e o cabeçalho deixaram de dizer
  que o bootstrap nunca correu num host real.

## Gates pré-GO (29/09/2026, leitura)

- C0/G0: SEG-01 opção (a) aprovada por João Carvalho, só para a beta —
  [decisão](../../decisoes/2026-09-29-seg-01-mesmo-uid-na-beta.md).
- C1: não há commit de freeze do M2-E registado. O código Python de runtime
  no host é igual ao da ponta de `feat/m2-e-runtime-sync` (`8ca1760`,
  antecessor de `7bdc652`); só mudaram ferramentas de deploy do M2-D e o
  `PYTHONDONTWRITEBYTECODE=1` do `provisionador.service`. Falta confirmação
  humana de que `8ca1760` é o freeze.
- C2: `d1_migrations` 0001–0005; `migrations list` sem pendentes.
- C3: Worker ativo `fb2ad138` (29/09, 01:18Z, deploy de `b3bb333`); o `app/`
  desse commit é igual ao de `7bdc652` fora do README.
- C4: `agente.*` resolve (proxied); rota path-qualified no `wrangler.toml`
  (`wrangler-agente.test.js` 29/29); G2 sem credencial → 401 JSON; raiz 522.
- C5: `beta-1`, pool `beta`, `visto_em` NULL, nenhum job a referenciá-lo.
- C6/C7: **bloqueado.** O único job do pool `beta` é o resíduo do smoke M1
  (`loja-aurora-teste`, `pending`, TTL vencido a 26/09, payload
  `provisionar/2`): o sweep fecha-o como `expired` no primeiro pedido
  autenticado e o claim nunca o entrega. Não há job de teste válido; falta
  o fluxo canónico C7 (onboarding, convite, claim, passo «Loja»).
- C8: NTP sincronizado (preflight).
- F.1/F.2 não executados (condicionados a todos os gates verdes). O GO não foi
  feito; o `provisionador.timer` continua disabled/inactive.
