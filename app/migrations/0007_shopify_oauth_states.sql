-- APP D1 — MRA-02: o state do OAuth Shopify, de uso único e consumo atómico.
--
-- Aprovação humana explícita (owner do projeto MRA, 2026-10-07, resposta 3 do
-- Dev Supervisor à MRA-02; registo e excerto fiel em
-- docs/decisoes/2026-10-07-mra-02-shopify-oauth-state-d1.md): persistência D1
-- mínima do state, porque um cookie assinado sozinho não impede a reapresentação
-- de uma cópia nem callbacks concorrentes. O single-use é garantido AQUI, por
-- consumo atómico.
--
-- Nome do ficheiro: a aprovação cita «007_shopify_oauth_states.sql»; o repo
-- exige NNNN_nome.sql com quatro dígitos e numeração contígua
-- (tests/migracoes.test.js), por isso é a 0007 — o mesmo conteúdo aprovado.
--
-- Guarda só o mínimo para validar o consumo (src/shopify-oauth.js):
--   state_hash  SHA-256 (hex) do state, com domínio próprio. O state em claro
--               (256 bits de CSPRNG) NUNCA é escrito em D1: só viaja no redirect
--               para a Shopify e no cookie do browser que iniciou o fluxo.
--   shop        a shop canónica (*.myshopify.com) a que o state foi emitido.
--   store_id    a loja da MRA a que a instalação se destina.
--   user_id     o utilizador que a iniciou (a membership é revalidada no
--               callback, não é copiada para aqui).
--   criado_em / expira_em   instantes ISO; o TTL máximo é de 5 minutos, imposto
--               pelo código que emite (o SQL só recusa uma janela vazia).
--
-- Consumo = DELETE condicional da linha (state_hash + shop + store_id + user_id
-- + expira_em > agora), numa única statement: o SQLite/D1 serializa-a, por isso
-- de dois callbacks concorrentes com o mesmo state no máximo um apaga a linha
-- (meta.changes = 1). State usado, desconhecido, expirado ou com binding errado
-- apagam zero linhas e falham fechado. Uma linha expirada nunca é consumível; é
-- removida na emissão seguinte (purgarStatesExpirados).
--
-- Sem tokens Shopify, sem scopes: esta tabela só liga um pedido de instalação
-- ao browser, à loja e ao utilizador que o iniciaram.
--
-- Idempotente sob execução SQL estrita (IF NOT EXISTS). Ordem de deploy:
-- migration primeiro, código que a referencia depois — mas nenhuma rota usa
-- esta tabela ainda (as rotas de instalação/callback são a MRA-03/MRA-04).
CREATE TABLE IF NOT EXISTS shopify_oauth_states (
  state_hash TEXT PRIMARY KEY CHECK (length(state_hash) = 64),
  shop TEXT NOT NULL,
  store_id TEXT NOT NULL REFERENCES stores(id),
  user_id TEXT NOT NULL REFERENCES users(id),
  criado_em TEXT NOT NULL,
  expira_em TEXT NOT NULL CHECK (expira_em > criado_em)
);
