# M2-D — bootstrap do host: fronteira de confiança — 29/09/2026

Nível 3. Registo factual das decisões de segurança do bootstrap do host
(branch `feat/m2-d-host-bootstrap`, fix passes 1 a 3 sobre a review
independente, e o fecho do scope da beta). Não é fonte de verdade: o comportamento está em
`deploy/preparar-host.sh`, `deploy/enviar-referencia.sh`,
`deploy/verificar_host.py` e nos testes `test_verificar_host.py`; o
procedimento no runbook `docs/template/como-preparar-um-host.md` (D.3). Nada
disto correu ainda num host real. Proveniência: pedidos humanos das sessões de
28–29/09/2026; a aceitação final depende da re-review.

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
