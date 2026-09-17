-- APP D1 — esquema M0 (Self-Service Foundation).
-- Fonte de verdade arquitetural: docs/architecture/BETA-ARCHITECTURE.md
-- (§3.8, §4, §5, §7.1). Os nomes seguem a tabela de sources of truth.
--
-- Idempotente por construção (IF NOT EXISTS): re-aplicar sobre uma base já
-- migrada não altera nem corrompe estado. O wrangler regista as migrations
-- aplicadas, por isso a re-aplicação só acontece em recuperação manual.
--
-- Nada neste esquema guarda um segredo em claro: tokens guardam só o hash,
-- credenciais guardam só ciphertext + DEK envelopada.

-- Espelho de perfil do Cloudflare Access (§4: Identity). O Access é a fonte
-- de verdade; esta tabela é um espelho escrito por identity() a cada pedido.
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,            -- `sub` do JWT do Access
  email TEXT NOT NULL UNIQUE,
  nome TEXT,
  criado_em TEXT NOT NULL,
  visto_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stores (
  id TEXT PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,      -- validado por nucleo.config.confirmar_slug()
  nome TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'configurada',
  -- desired vs effective (§3.10): a revisão desejada vive nas revisões; a
  -- efetiva é reportada pelo runtime e nunca escrita pelo dashboard.
  desired_revision INTEGER NOT NULL DEFAULT 0,
  effective_revision INTEGER NOT NULL DEFAULT 0,
  effective_config TEXT,          -- cópia para a UI; o runtime nunca a lê
  wizard_ultimo_passo_visto INTEGER,  -- só UX, sem autoridade (§11.1)
  criado_em TEXT NOT NULL
);

-- A autorização do dashboard passa TODA por aqui (§6). Um store_id vindo do
-- browser nunca autoriza por si só. Beta: owner e member chegam.
CREATE TABLE IF NOT EXISTS memberships (
  user_id TEXT NOT NULL REFERENCES users(id),
  store_id TEXT NOT NULL REFERENCES stores(id),
  papel TEXT NOT NULL CHECK (papel IN ('owner', 'member')),
  criado_em TEXT NOT NULL,
  PRIMARY KEY (user_id, store_id)
);
CREATE INDEX IF NOT EXISTS idx_memberships_store ON memberships(store_id);

-- Claim de onboarding (§7.1): a ponte entre a INTAKE D1 e a conta.
-- Só o hash do token é persistido; o valor em claro existe no email e mais
-- lado nenhum. One-time, com expiração (14 dias). `store_id` fica NULL até à
-- troca claim → store + membership (M1).
CREATE TABLE IF NOT EXISTS claims (
  id TEXT PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  email_convidado TEXT NOT NULL,
  onboarding_id TEXT,             -- referência à INTAKE D1; não é FK (bases separadas)
  store_id TEXT REFERENCES stores(id),
  estado TEXT NOT NULL DEFAULT 'pendente' CHECK (estado IN ('pendente', 'consumido')),
  criado_em TEXT NOT NULL,
  expira_em TEXT NOT NULL,
  consumido_em TEXT,
  consumido_por TEXT REFERENCES users(id)
);

-- Hosts de provisionamento (§3.3, §7.2). O HOST_TOKEN existe em claro só no
-- host; aqui fica o hash. Rotável: rodar é substituir o hash.
CREATE TABLE IF NOT EXISTS hosts (
  id TEXT PRIMARY KEY,
  nome TEXT NOT NULL,
  pool TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  criado_em TEXT NOT NULL,
  visto_em TEXT,
  versao TEXT
);

-- Agent tokens, um por loja (§3.3). Em claro só em env/<loja>.env no host;
-- aqui fica o hash. A loja de um pedido de agente deriva-se deste token,
-- nunca do corpo do pedido.
CREATE TABLE IF NOT EXISTS agent_tokens (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id),
  token_hash TEXT NOT NULL UNIQUE,
  criado_em TEXT NOT NULL,
  revogado_em TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_tokens_store ON agent_tokens(store_id);

-- Provisioning jobs (§7.2). Mesmo vocabulário de estados dos comandos (§5):
-- não se inventa uma máquina de estados por processo. O payload carrega o
-- material de arranque da loja (incluindo o agent token, entregue uma vez);
-- nunca contém host. O claim pelo provisionador é atómico e server-side:
-- o host nunca escolhe a loja.
CREATE TABLE IF NOT EXISTS provisioning_jobs (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id),
  host_id TEXT REFERENCES hosts(id),  -- NULL até ao claim
  pool TEXT NOT NULL,
  tipo TEXT NOT NULL DEFAULT 'provisionar',
  estado TEXT NOT NULL DEFAULT 'pending'
    CHECK (estado IN ('pending', 'running', 'succeeded', 'failed', 'expired')),
  passo TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  payload TEXT NOT NULL DEFAULT '{}',
  last_error TEXT,                  -- mensagem curta, sem segredos nem PII
  desired_revision INTEGER,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_provisioning_pool ON provisioning_jobs(pool, estado);

-- Comandos (§5). O id é a chave de idempotência. A loja na entrega deriva-se
-- do token do agente; o payload referencia credential_id, nunca valores.
CREATE TABLE IF NOT EXISTS commands (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id),
  type TEXT NOT NULL,
  payload TEXT NOT NULL DEFAULT '{}',
  state TEXT NOT NULL DEFAULT 'pending'
    CHECK (state IN ('pending', 'running', 'succeeded', 'failed', 'expired')),
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,                  -- mensagem curta, sem segredos nem PII
  result TEXT,                      -- resultado persistido para reentrega
  desired_revision INTEGER,         -- quando aplicável (§3.10)
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_commands_store ON commands(store_id, state);

-- Credenciais OAuth dos lojistas, com envelope encryption (§3.13):
--   ciphertext  = AES-GCM(DEK da loja, credencial, iv,  aad = store_id)
--   wrapped_dek = AES-GCM(KEK_v,      DEK,        iv2,  aad = store_id)
-- Uma linha copiada da loja A para a loja B não desencripta. Rotação de KEK
-- é re-wrap dos DEKs, sem tocar na credencial. Reconnect substitui o
-- ciphertext e incrementa credential_revision (um único escritor).
CREATE TABLE IF NOT EXISTS store_credentials (
  id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL REFERENCES stores(id),
  provider TEXT NOT NULL CHECK (provider IN ('microsoft', 'shopify')),
  ciphertext TEXT NOT NULL,         -- base64
  iv TEXT NOT NULL,                 -- base64
  wrapped_dek TEXT NOT NULL,        -- base64
  wrapped_dek_iv TEXT NOT NULL,     -- base64
  kek_version INTEGER NOT NULL,
  credential_revision INTEGER NOT NULL DEFAULT 1,
  criado_em TEXT NOT NULL,
  atualizado_em TEXT NOT NULL,
  UNIQUE (store_id, provider)
);

-- Estado visível das integrações (metadata: conta, caixa, scopes, expires_at
-- — nunca valores de tokens). O estado real vem do runtime (verificar.py).
CREATE TABLE IF NOT EXISTS integrations (
  store_id TEXT NOT NULL REFERENCES stores(id),
  provider TEXT NOT NULL,
  estado TEXT NOT NULL,
  metadata TEXT NOT NULL DEFAULT '{}',
  atualizado_em TEXT NOT NULL,
  PRIMARY KEY (store_id, provider)
);

-- Desired configuration, em revisões monotónicas por loja (§3.10). O lojista
-- escreve pelo dashboard; a aplicação real é sempre pelo pipeline do runtime.
CREATE TABLE IF NOT EXISTS desired_config_revisions (
  store_id TEXT NOT NULL REFERENCES stores(id),
  revision INTEGER NOT NULL,
  payload TEXT NOT NULL,
  criado_por TEXT NOT NULL,
  criado_em TEXT NOT NULL,
  PRIMARY KEY (store_id, revision)
);

-- Arquivo append-only do histórico de publicações da KB e fonte do rollback
-- (§3.12). O snapshot é texto de políticas da loja — não é segredo, mas fica
-- sujeito a membership e entra no audit_log.
CREATE TABLE IF NOT EXISTS knowledge_versions (
  store_id TEXT NOT NULL REFERENCES stores(id),
  versao INTEGER NOT NULL,
  manifesto TEXT NOT NULL,          -- JSON: sha256 por ficheiro, versao_anterior
  candidatos TEXT NOT NULL DEFAULT '[]',
  snapshot TEXT NOT NULL,           -- JSON: conteúdo completo da versão
  publicado_por TEXT NOT NULL,
  publicado_em TEXT NOT NULL,
  PRIMARY KEY (store_id, versao)
);

-- Auditoria append-only (§3.16): ação e alvo, nunca o valor de uma
-- credencial. `antes`/`depois` passam por redação de segredos antes de
-- gravar (src/segredos.js).
CREATE TABLE IF NOT EXISTS audit_log (
  id TEXT PRIMARY KEY,
  store_id TEXT,                    -- NULL em eventos ao nível do host
  ator TEXT NOT NULL,
  acao TEXT NOT NULL,
  alvo TEXT,
  antes TEXT,
  depois TEXT,
  em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_store ON audit_log(store_id, em);

-- Crédito comercial de IA, append-only (§3.19). Nada de `saldo = 10`: o
-- saldo reconstrói-se por soma sobre os eventos. `seq` é monotónico por loja.
--
-- Dinheiro é SEMPRE inteiro escalado (1 micro = 10^-6 da unidade monetária):
-- 10.00 EUR → 10000000 micros. Nada de REAL — ponto flutuante acumula erro e
-- recusava leases válidas (0.30 − 0.10 ≠ 0.20 em binário).
--
-- CUSTO DO FORNECEDOR ≠ CRÉDITO COMERCIAL, e as moedas podem divergir (o
-- cliente paga em EUR, o provider cobra em USD). `montante_micros` e
-- `custo_comercial_micros` são na moeda comercial da loja — é só sobre eles
-- que o saldo opera; `custo_fornecedor_micros` é informativo, na moeda do
-- fornecedor, e nunca entra na soma. Uma loja tem uma só moeda comercial:
-- o lancar() recusa um evento noutra moeda (EUR + USD nunca são somados).
-- Conversão/tarifa comercial é domínio futuro; na beta a tarifa é ~1:1 sem
-- estar embutida na estrutura.
--
-- `lease_seq` liga RESERVE/SETTLE/RELEASE da mesma lease; `expira_em` nas
-- RESERVE é a validade da lease (horas, não dias).
CREATE TABLE IF NOT EXISTS usage_ledger (
  store_id TEXT NOT NULL REFERENCES stores(id),
  seq INTEGER NOT NULL,
  tipo TEXT NOT NULL
    CHECK (tipo IN ('CREDIT', 'RESERVE', 'SETTLE', 'RELEASE', 'ADJUSTMENT')),
  montante_micros INTEGER NOT NULL, -- moeda comercial da loja
  moeda_comercial TEXT NOT NULL,
  lease_seq INTEGER,
  expira_em TEXT,
  custo_fornecedor_micros INTEGER,  -- moeda do fornecedor; nunca entra no saldo
  moeda_fornecedor TEXT,
  custo_comercial_micros INTEGER,   -- moeda comercial da loja
  tarifa_id TEXT,                   -- beta: "beta-1-para-1"
  motivo TEXT,                      -- obrigatório em ADJUSTMENT
  ator TEXT NOT NULL,
  em TEXT NOT NULL,
  PRIMARY KEY (store_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_ledger_lease ON usage_ledger(store_id, lease_seq);

-- Backstops de concorrência: uma lease tem UMA reserva, UMA liquidação e UM
-- release. Se duas emissões ou liquidações correrem em paralelo, a que perde
-- falha por constraint em vez de duplicar lease_seq ou gravar dois SETTLE.
CREATE UNIQUE INDEX IF NOT EXISTS idx_ledger_lease_reserva
  ON usage_ledger(store_id, lease_seq) WHERE tipo = 'RESERVE';
CREATE UNIQUE INDEX IF NOT EXISTS idx_ledger_lease_settle
  ON usage_ledger(store_id, lease_seq) WHERE tipo = 'SETTLE';
CREATE UNIQUE INDEX IF NOT EXISTS idx_ledger_lease_release
  ON usage_ledger(store_id, lease_seq) WHERE tipo = 'RELEASE';
