-- Intake da beta pública: leads do formulário comercial e onboardings
-- pós-venda, em tabelas separadas. Só o essencial: id, momento, estado e o
-- payload validado em JSON. Sem IP, sem user-agent, sem dados de sessão.

CREATE TABLE leads (
  id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'novo',
  payload TEXT NOT NULL
);

CREATE TABLE onboardings (
  id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'recebido',
  payload TEXT NOT NULL
);
