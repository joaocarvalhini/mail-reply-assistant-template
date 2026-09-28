-- APP D1 — M2-E: projeção da realidade reportada pelo host.
--
-- BETA-ARCHITECTURE §4: «Existência real da loja no disco» e «Automation
-- status (regime)» têm a SOURCE OF TRUTH no host; aqui fica só a PROJEÇÃO,
-- escrita exclusivamente por `POST /v1/estado` (src/estado.js) a partir do
-- documento `situacao/1` que o `situacao.py --json` já produz. Nada do
-- dashboard escreve nesta tabela: intenção (desired config, comandos) vive
-- noutras tabelas e nunca é copiada para aqui (§3.2 «o dashboard exprime
-- intenção; o runtime confirma realidade»).
--
-- Uma linha por loja: a existência da linha É o facto «o host já reportou
-- esta loja». Sem linha, o dashboard mostra «sem relato» — nunca um estado
-- inferido da intenção.
--
-- Guarda só o que o dashboard mostra do runtime (§11.4 `runtime`): saúde,
-- estado da passagem, regime, dry_run, última passagem e os dois relógios.
-- Fica DE FORA, de propósito, o resto do situacao/1: `caixa` (endereço de
-- email), `ultimo_erro` (texto livre do host), custos, contagens — sem
-- segredos, sem PII, sem campos especulativos.
--
-- Nome: o plano previa `0002_store_runtime_state.sql`, mas 0002 e 0003 já
-- estão ocupadas pelo hardening M2-A/B; a numeração segue a sequência real.
--
-- Idempotente sob execução SQL estrita (IF NOT EXISTS): a re-aplicação não
-- falha nem altera dados.
CREATE TABLE IF NOT EXISTS store_runtime_state (
  store_id TEXT PRIMARY KEY REFERENCES stores(id),
  contrato TEXT NOT NULL CHECK (contrato = 'situacao/1'),
  -- `em` do documento: o instante em que o HOST o produziu (relógio do host).
  -- É a chave de ordem — um relato mais antigo nunca sobrepõe um mais novo.
  situacao_em TEXT NOT NULL,
  -- Relógio do control plane na receção: «última sincronização». É dele que
  -- se deriva `online`, imune a relógios de host errados.
  reportado_em TEXT NOT NULL,
  estado TEXT NOT NULL,             -- estado da última passagem (código curto)
  saude TEXT NOT NULL CHECK (saude IN ('parada', 'degradada', 'ok')),
  regime TEXT NOT NULL CHECK (regime IN ('ensaio', 'producao')),
  dry_run INTEGER NOT NULL CHECK (dry_run IN (0, 1)),
  ultima_passagem TEXT              -- NULL: a loja nunca correu uma passagem
);
