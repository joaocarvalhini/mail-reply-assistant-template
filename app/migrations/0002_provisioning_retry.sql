-- APP D1 — M2-B hardening: unicidade operacional de hosts e recuo entre
-- tentativas de provisioning.
--
-- A ORDEM DAS STATEMENTS É A GARANTIA (hardening pós-review): corre PRIMEIRO a
-- única statement que pode falhar por dados existentes — o índice único de
-- hosts.nome falha se já houver nomes duplicados. Se falhar, a migration não
-- fica registada e a base fica EXATAMENTE como estava: corrigidos os
-- duplicados, a reexecução completa sem SQL manual. Com a ordem inversa, um
-- falhanço do índice deixava available_at criado sem migration registada e a
-- reexecução morria em «duplicate column name» — estado a exigir SQL manual.
--
-- Idempotência: o CREATE UNIQUE INDEX usa IF NOT EXISTS. O ALTER TABLE não
-- tem forma IF NOT EXISTS em SQLite; em re-aplicação manual (recuperação) a
-- statement falha com «duplicate column name» e o runner de migrations dos
-- testes (tests/d1-memoria.js) ignora exactamente esse erro — é o sinal de
-- que a coluna já lá está. O wrangler não re-aplica migrations registadas.

-- Um host operacional tem um nome único: correr o registo duas vezes para o
-- mesmo nome falha no INSERT em vez de deixar dois hosts «beta-1» com
-- tokens diferentes na base (scripts/registar-host.mjs só imprime o token
-- quando o INSERT é confirmado, por isso um falhado nunca deixa token
-- órfão a funcionar). Esta migration tem de estar aplicada antes do primeiro
-- uso de scripts/registar-host.mjs (o recusa-a por preflight).
CREATE UNIQUE INDEX IF NOT EXISTS idx_hosts_nome ON hosts(nome);

-- Recuo crescente entre tentativas (BETA-ARCHITECTURE §5 «Retry»): num job
-- `pending`, NULL = reclamável já; um instante no futuro = o claim só o vê
-- depois de passar. Distinto de `expires_at`, que em `pending` é o TTL do
-- job — as duas noções não se podem partilhar sem uma falsamente expirar a
-- outra.
ALTER TABLE provisioning_jobs ADD COLUMN available_at TEXT;
