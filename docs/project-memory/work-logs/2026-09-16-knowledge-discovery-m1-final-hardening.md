# Knowledge Discovery V1 — hardening final da M1 — 16/09/2026

Nível 3. Registo factual de uma correção focada; não é fonte de verdade,
changelog nem backlog. O estado atual está no código, nos testes e no
[decision record](../../decisoes/2026-09-16-knowledge-discovery-v1.md).
Continuação de `2026-09-16-knowledge-discovery-m1-hardening.md`, após a
re-revisão independente do commit `19ff656` (13 findings confirmados
RESOLVED, 2 regressos novos + 1 nota de boundary).

## O que mudou (por finding novo)

- **DB existente mas vazia (regresso):** `_inspecionar_existente()` deixou
  de depender de «tem tabela meta?». Sem tabelas nenhumas (ficheiro de 0
  bytes ou SQLite válido sem schema) → base nova, cria-se o schema atual, sem
  o falso erro «migração 0 → 1 em falta». Estrutura que não é exatamente
  {meta, candidatos}, meta sem versão, ou ficheiro que nem SQLite é →
  `ErroEsquema`, sem lhe tocar (podia cobrir dados de alguém).
- **Schema mudou sem version bump (regresso):** `SCHEMA_VERSAO` = 2, com
  migração explícita 1 → 2. O SQLite não admite os CHECKs novos por ALTER:
  a migração valida cada linha v1 (domínio + invariante de autoria), recria
  a tabela a partir do mesmo texto da criação (`_TABELA_CANDIDATOS`), copia
  coluna a coluna, reconstrói o índice, e o `meta.esquema`/`meta.loja` só
  avançam no fim, na mesma transação do `abrir_db` — falha → rollback
  integral, base v1 byte a byte intacta. ids, dedupe_keys, estados e autoria
  preservados; nada ressuscita nem é reescrito.
- **Boundary de inserção (nota H2):** `inserir()` recusa candidato que não
  seja novo — estado ≠ `a_rever`, ou `revisto_por`/`revisto_em`/
  `nota_revisao`/`materializado_em` pré-preenchidos, ou
  `afirmacao_original` divergente (edição já aplicada). A regra vive em
  `inserir()`, não no `validar()`: a leitura continua a reconstruir linhas
  já revistas.

## Gates

`test_descoberta` 99 OK · `test_assistente` 783 OK · `test_onboarding` +
`test_ativacao` 157 OK · `eval.py --triagem` 7/7 (exemplo) e 5/5 (prova),
0 clientes perdidos · `git diff --check` limpo. Zero rede/LLM/provider/
crawling/materialização/KB ativa — SemRedeSemModelo e SqlNumSitioSo verdes.

## Pendência

- Verificação independente deste hardening final antes de M2.
  `conflito_com` continua sem validação de existência do alvo (L4 adiado de
  propósito).
