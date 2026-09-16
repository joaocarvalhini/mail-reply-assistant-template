# Knowledge Discovery V1 — hardening da M1 — 16/09/2026

Nível 3. Registo factual de uma correção focada; não é fonte de verdade,
changelog nem backlog. O estado atual está no código, nos testes e no
[decision record](../../decisoes/2026-09-16-knowledge-discovery-v1.md).

## Objetivo

Corrigir os findings BLOCKER/HIGH/MEDIUM (e LOW indicados) da revisão
independente read-only da M1 (commit `882df47`), sem redesenhar arquitetura,
sem iniciar M2, sem rede/LLM/crawling/materialização.

## O que mudou (por finding)

- **Isolamento entre lojas (BLOCKER):** a base regista a dona em `meta.loja`;
  `inserir()` recusa candidato de outra loja; a leitura recusa linha de outra
  loja; base copiada para a pasta errada falha na abertura.
- **Campos derivados (HIGH):** `validar()` recalcula `forca_evidencia` e
  `dedupe_key` dos campos canónicos e recusa divergência (editados revalidam
  contra `afirmacao_original`).
- **Decisão na persistência (HIGH):** CHECKs SQLite (estado no vocabulário;
  estado revisto exige autoria/timestamp) + validação em `gravar_decisao`/
  `gravar_edicao`.
- **Revisão humana (HIGH):** `--rever <id>` sem `--acao` mostra o candidato
  inteiro, read-only.
- **Dedupe (MEDIUM):** `condicoes` e `excecoes` normalizadas entram na chave;
  `orientacao_cliente` fica de fora (decisão documentada em teste).
- **Schema safety (MEDIUM):** pré-exame `mode=ro` antes de qualquer CREATE —
  base futura sai intacta; degrau de migração ausente → `ErroEsquema`.
- **TOCTOU (MEDIUM):** UPDATEs condicionais `AND estado = 'a_rever'` com
  verificação de `rowcount`.
- **Leitura defensiva (MEDIUM):** `_de_linha()` passa por `validar()`.
- **Erros de domínio (MEDIUM):** colisão de `id` → `ErroCandidato`.
- **LOW:** `fonte_alterada` limita a força a moderada; `caminho_da_loja()`
  valida o nome pelo `confirmar_nome_utilizavel()`; guardas
  `SemRedeSemModelo` e `SqlNumSitioSo` passam a scan recursivo.
- **Decisão normativa:** refinamento «uma base = um módulo dono do seu SQL»
  registado no decision record; guarda `SqlNumSitioSo` com lista fechada de
  dois donos.

## Gates

`test_descoberta` 85 OK · `test_assistente` 783 OK · `test_onboarding` +
`test_ativacao` 157 OK · `eval.py --triagem` 7/7, 0 clientes perdidos.

## Pendência

- Re-revisão independente antes de M2. `conflito_com` continua sem validação
  de existência do alvo (L4 adiado de propósito).
