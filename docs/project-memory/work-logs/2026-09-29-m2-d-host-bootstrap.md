# M2-D — bootstrap do host: fronteira de confiança — 29/09/2026

Nível 3. Registo factual das decisões de segurança do bootstrap do host
(branch `feat/m2-d-host-bootstrap`, fix passes 1 e 2 sobre a review
independente). Não é fonte de verdade: o comportamento está em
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
- Rerun: as caches legítimas que voltam a aparecer são apagadas outra vez; uma
  que apareça entre a limpeza e a prova faz a prova parar (nunca um PASS
  falso). O `provisionador.service` corre com `PYTHONDONTWRITEBYTECODE=1`; o
  `sincronizar@.service` não foi tocado (o `Environment=` e o `ExecStart`
  estão fixos pelos testes do M2-E congelado).

## O que a prova não promete

Vale no momento da instalação. Depois, o `assistente` pode mudar a árvore
(código que corre como ele — não é escalada para root, mas deixa de se poder
afirmar «o mesmo commit»). O `.venv` (dependências do pip) está fora da prova.
