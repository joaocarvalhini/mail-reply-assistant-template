-- APP D1 — M2-E: entrega de comandos de loja por tentativa.
--
-- Decisão «M2-E command delivery semantics» (2026-09-28, João Carvalho;
-- BETA-ARCHITECTURE §5, CONTRATO-API §«Comandos de loja»):
--
--   command_id  = identidade permanente do efeito lógico (commands.id);
--   claim_nonce = identidade da TENTATIVA de entrega — UUID, o mesmo formato
--                 do claim_nonce do provisioning (crypto.randomUUID()). Nasce
--                 SÓ na transição pending -> running; durante a lease o GET
--                 reentrega a MESMA tentativa. Fica gravado no terminal
--                 fechado pelo resultado (é contra ele que a reentrega é
--                 idempotente); é limpo quando a tentativa morre sem
--                 resultado aceite (sweep).
--   lease_expires_at = fim da lease da tentativa viva (15 min, não
--                 prolongada pelo polling). Coluna PRÓPRIA: `expires_at`
--                 continua a ser exclusivamente o TTL do comando — o TTL varia
--                 por tipo e não se recalcula, por isso não pode ser
--                 sobrescrito pela lease como no provisioning.
--   available_at = recuo entre tentativas num comando `pending` (NULL =
--                 disponível já). Uma cabeça de fila em recuo bloqueia os
--                 comandos seguintes da loja (FIFO, um em voo).
--
-- O índice serve a fila por loja: cabeça = o mais antigo em pending/running.
-- Corre primeiro; nenhuma statement desta migration pode falhar por dados.
--
-- Idempotência: como a 0003, NÃO é idempotente sob execução SQL estrita (o
-- ALTER TABLE não tem IF NOT EXISTS em SQLite). O wrangler não re-aplica
-- migrations registadas; só o runner dos testes tolera «duplicate column
-- name». Ordem de deploy: migration primeiro, código depois.
CREATE INDEX IF NOT EXISTS idx_commands_fila ON commands(store_id, state, created_at);
ALTER TABLE commands ADD COLUMN claim_nonce TEXT;
ALTER TABLE commands ADD COLUMN lease_expires_at TEXT;
ALTER TABLE commands ADD COLUMN available_at TEXT;
