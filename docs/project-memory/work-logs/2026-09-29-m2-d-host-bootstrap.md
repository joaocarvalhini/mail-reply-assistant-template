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
- C1: `8ca1760` aprovado por João Carvalho como freeze de referência do M2-E
  ([decisão](../../decisoes/2026-09-29-freeze-m2-e.md)); o host corre
  `7bdc652` = esse runtime + só alterações M2-D. PASS.
- C2: `d1_migrations` 0001–0005; `migrations list` sem pendentes.
- C3: Worker ativo `fb2ad138` (29/09, 01:18Z, deploy de `b3bb333`); o `app/`
  desse commit é igual ao de `7bdc652` fora do README.
- C4: `agente.*` resolve (proxied); rota path-qualified no `wrangler.toml`
  (`wrangler-agente.test.js` 29/29); G2 sem credencial → 401 JSON; raiz 522.
- C5: `beta-1`, pool `beta`, `visto_em` NULL, nenhum job a referenciá-lo.
- C6/C7: o único job do pool `beta` era o resíduo do smoke M1
  (`loja-aurora-teste`, `pending`, TTL vencido a 26/09, `provisionar/2`,
  nunca reclamado). O `varrerJobsExpirados` só corre em endpoints do agente
  autenticados (claim/passo/resultado); correr o provisionador seria o GO.
  Aplicada à mão a mesma transição do sweep — `pending` → `expired`, guardada
  por id, loja, pool, `host_id` NULL, `attempts` 0, sem nonce e TTL vencido —
  com o audit `provisionamento.job_expirado` (`ator=operador`) no mesmo
  pedido. Nada apagado; C6: 0 jobs vivos no pool.
- O AGENT_TOKEN M1 da loja de teste (nunca usado: sem relato de runtime nem
  comandos) não foi revogado à mão: pelo desenho, é revogado pelo claim
  vencedor do job novo da mesma loja. C7 vai pelo ciclo de recuperação da
  própria loja de teste (passo «Loja» → `provisionamento.job_recriado`,
  `provisionar/3`), sem convite nem loja nova.
- C7: o owner gravou o passo «Loja» (revisão 4) e o Worker criou o job de
  recuperação `e286f80e` (`provisionamento.job_recriado`, recupera o job M1):
  `provisionar/3` sem token (chaves `desired_revision, nome, slug, versao`),
  `pending`, pool `beta`, `host_id` NULL, `attempts` 0, expira a 06/10.
  C6: é o único job vivo do pool. C6 e C7 PASS.
- C8: NTP sincronizado (preflight).
- F.1: snapshot «antes» guardado no host, numa pasta de evidência root-only;
  units, helper e `provisionador.py` iguais à referência, `estado/.host`
  vazio, timer disabled/inactive, nenhuma unit do produto ativada.
- F.2: `pre --rede` PASS (DNS, TLS verificado, claim sem credencial → 401
  JSON); único WARN `seg01`, coberto pelo G0. A D1 não mudou (`beta-1` nunca
  visto, job `pending` sem host).
- Estado imediatamente antes do GO: C0–C8 PASS, F.1/F.2 feitos. O GO (F.3,
  `systemctl enable --now provisionador.timer`) não foi feito.

## GO e primeiro provisioning real (29/09/2026)

- GO (F.3, `systemctl enable --now provisionador.timer`) autorizado por João
  Carvalho em 2026-09-29, depois de reconfirmado o estado pré-GO.
- Primeira invocação, 12:17:37–40Z: `claim` do job de teste, os seis passos
  (`payload_validado`, `token_env`, `estado_dir`, `lojas_dir`, `bases`,
  `sincronizar_timer`, este pelo helper via `sudo`) e `concluida
  estado=succeeded`.
- D1: job `e286f80e` `succeeded`, `attempts` 1, `host_id` de `beta-1`, sem
  `last_error`; `beta-1` visto pela primeira vez; zero jobs vivos. O
  AGENT_TOKEN M1 da loja foi revogado pelo próprio claim (mesmo instante do
  `started_at`), e a loja ficou com um só token ativo; audits
  `job_atribuido` e `job_resultado` escritos.
- Runtime: `sincronizar@loja-aurora-teste` correu logo a seguir e a cada 2 min
  (`estado projecao=atualizada`, `sem_comandos`); `store_runtime_state` com
  `regime=ensaio`, `dry_run=1`.
- Gates do runbook: G3–G14 PASS (G4 só a loja de teste; G5 ledger íntegro,
  seis passos com ACK; G7/R1 as cinco chaves, 600; G8 tokens separados; G9
  bases `ok`; G10 os dois timers enabled/active, nenhuma unit falhada, nenhuma
  `assistente*@`; G11 `sem_trabalho` exit 0; G12/G13 snapshots idênticos;
  G14/R7 zero tokens no journal). G15: G6 + `app/tests` 336/336. R2–R6 PASS
  (R5: o ambiente do runtime só tem `LOJA_DIR` e `ENV_FILE`; R4: `comandos.db`
  íntegro). Nenhum critério I observado.
- Evidência L na pasta root-only do host (snapshot F.1, saídas dos gates,
  snapshots S, journal, cópia do ledger pela API de backup).
- Reboot (G13/R6), autorizado por João Carvalho em 2026-09-29: o host voltou
  em ~15 s; Snapshot S igual antes e depois; os dois timers voltaram
  enabled/active sozinhos, sem units falhadas nem ativações novas; as
  primeiras execuções naturais depois do boot (sem disparo manual) deram
  `sem_trabalho` e `estado`/`sem_comandos`, exit 0. Na D1 só avançaram o
  `visto_em` do `beta-1` e o `reportado_em` do runtime; jobs, tokens,
  audits, lojas e comandos iguais.
- **M2-D fechado a 2026-09-29:** C0–C8, G0–G15 e R1–R7 PASS, nenhum
  critério I, evidência L recolhida. Fica de fora a R8 (opcional para o M2-D,
  obrigatória antes de duas lojas no mesmo host).
