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
--   queue_seq   = a ORDEM DA FILA, persistida e explícita. Atribuída quando
--                 o comando entra na fila (src/comandos.js, enfileirarComando:
--                 MAX + 1 dentro da própria statement do INSERT, atómica) e
--                 única em toda a tabela. É a única ordem que define a cabeça
--                 — o rowid implícito NÃO é identidade contratual (a tabela
--                 tem PRIMARY KEY TEXT, e um VACUUM pode renumerá-lo). Um
--                 comando não terminal sem queue_seq não tem posição
--                 conhecida: nunca é entregue e BLOQUEIA a fila da sua loja
--                 (fail-closed) até o sweep o fechar pelo TTL.
--
-- Fix pass 1 (pré-deploy; esta migration ainda não foi aplicada a nenhuma
-- APP D1 real, por isso corrige-se aqui em vez de numa 0006):
--   - queue_seq substitui o desempate por rowid em runtime;
--   - linhas `running` anteriores à 0005 chegavam com lease NULL e ficavam
--     presas para sempre (o sweep exige lease vencida, o GET só reentrega
--     lease futura). A lease dessas linhas passa a ter terminado no instante
--     em que a tentativa começou: o sweep seguinte trata-as pela máquina de
--     estados normal (esgotado → failed; TTL → expired; senão → pending com
--     recuo). O sweep também trata `running` com lease NULL como lease
--     perdida, como rede de segurança.
--
-- Ordem: as ALTER primeiro (não falham por dados), depois as UPDATE de
-- normalização, e só depois o índice único — que nunca falha, porque o
-- backfill atribui uma ordem total (created_at, e o rowid só como desempate
-- DESTA migração, uma única vez, para as linhas que já existiam).
--
-- Idempotência: como a 0003, NÃO é idempotente sob execução SQL estrita (o
-- ALTER TABLE não tem IF NOT EXISTS em SQLite). O wrangler não re-aplica
-- migrations registadas; só o runner dos testes tolera «duplicate column
-- name» (as UPDATE só tocam linhas por normalizar). Ordem de deploy:
-- migration primeiro, código depois.
ALTER TABLE commands ADD COLUMN claim_nonce TEXT;
ALTER TABLE commands ADD COLUMN lease_expires_at TEXT;
ALTER TABLE commands ADD COLUMN available_at TEXT;
ALTER TABLE commands ADD COLUMN queue_seq INTEGER;

UPDATE commands
SET queue_seq = (
  SELECT COUNT(*) FROM commands AS anterior
  WHERE anterior.created_at < commands.created_at
     OR (anterior.created_at = commands.created_at AND anterior.rowid <= commands.rowid))
WHERE queue_seq IS NULL;

UPDATE commands
SET lease_expires_at = COALESCE(started_at, created_at)
WHERE state = 'running' AND lease_expires_at IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_commands_queue_seq ON commands(queue_seq);
CREATE INDEX IF NOT EXISTS idx_commands_fila ON commands(store_id, state, queue_seq);
