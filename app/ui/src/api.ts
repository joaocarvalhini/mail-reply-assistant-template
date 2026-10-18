// O cliente das rotas `/api/*` do Worker. A UI não decide nada: autorização,
// conclusão do passo, revisão atual e criação do provisioning job são todas
// respostas do control plane (BETA-ARCHITECTURE.md §6, §11.1).
//
// O JWT do Access viaja no cookie que o Cloudflare Access põe no browser — a
// UI nunca o lê nem o manipula. `credentials: 'same-origin'` é tudo o que é
// preciso; um 401 aqui significa sessão do Access expirada, e a recuperação é
// recarregar a página para o Access a renovar.

export class ErroApi extends Error {
  readonly estado: number;

  constructor(estado: number, mensagem: string) {
    super(mensagem);
    this.estado = estado;
  }
}

export type Papel = 'owner' | 'member';

export interface Loja {
  id: string;
  slug: string;
  nome: string;
  estado: string;
  papel?: Papel;
  desired_revision?: number;
  effective_revision?: number;
}

export interface Condicao {
  campo: string;
  igual: string | string[] | null;
  diferente: string | null;
}

export type EstadoCampo = 'desconhecido' | 'indicado' | 'confirmado' | 'nao_aplicavel';

export interface CampoDoPasso {
  chave: string;
  seccao: string;
  tipo: string;
  pergunta: string;
  fase: string;
  obrigatorio: boolean;
  condicao: Condicao | null;
  escolhas: string[];
  exemplo: string;
  ajuda: string;
  critico: boolean;
  sensivel: boolean;
  derivado: boolean;
  bloco: string;
  valor: unknown;
  estado: EstadoCampo;
  fonte: string | null;
}

export interface EstadoPasso {
  passo: number;
  versao_campos: string;
  completo: boolean;
  bloqueantes_em_falta: string[];
  criticos_por_confirmar: string[];
  campos: CampoDoPasso[];
}

export interface Job {
  id: string;
  estado: string;
  pool: string;
  desired_revision: number;
  created_at: string;
  expires_at: string;
}

export interface PorResponder {
  chave: string;
  motivo: string;
}

// O estado REAL que o servidor da loja reportou (store_runtime_state, M2-E).
// `null` quando ainda não houve relato nenhum — a UI nunca o preenche a
// partir da intenção (revisão desired, provisioning job ou comandos).
export interface Runtime {
  online: boolean;
  ultima_sincronizacao: string;
  situacao_em: string;
  ultima_passagem: string | null;
  estado: string;
  saude: 'parada' | 'degradada' | 'ok';
  regime: 'ensaio' | 'producao';
  dry_run: boolean;
  // A marca de pausa lida do disco do host (M2-F). `null`: o host não a
  // reporta (runtime anterior ao M2-F) — desconhecido, nunca «ativa».
  pausada: boolean | null;
}

export type TipoComando = 'pausar' | 'retomar';
export type EstadoComando = 'pending' | 'running' | 'succeeded' | 'failed' | 'expired';

// Um comando como o control plane o mostra: o estado do TRANSPORTE. Não
// diz se a loja está pausada — isso é o `runtime`.
export interface Comando {
  id: string;
  tipo: TipoComando;
  estado: EstadoComando;
  tentativas: number;
  erro: string | null;
  criado_em: string;
  iniciado_em: string | null;
  terminado_em: string | null;
  expira_em: string;
}

export interface VisaoComandos {
  runtime: Runtime | null;
  comandos: Comando[];
}

export interface Wizard {
  loja: Loja;
  revisao_atual: number;
  passo: EstadoPasso;
  por_responder: PorResponder[];
  provisionamento: Job | null;
  runtime: Runtime | null;
}

export interface Submissao {
  revisao_atual: number;
  passo: EstadoPasso;
  provisionamento: Job | null;
}

async function pedir<T>(caminho: string, opcoes: RequestInit = {}): Promise<T> {
  const resposta = await fetch(caminho, {
    ...opcoes,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(opcoes.headers ?? {}) },
  });
  const corpo = await resposta.json().catch(() => ({}));
  if (!resposta.ok) {
    const mensagem = (corpo as { erro?: string }).erro ?? 'Não foi possível concluir o pedido.';
    throw new ErroApi(resposta.status, mensagem);
  }
  return corpo as T;
}

export const listarLojas = () => pedir<{ lojas: Loja[] }>('/api/lojas');

export const trocarConvite = (token: string) =>
  pedir<{ estado: string; loja: Loja }>('/api/claim', {
    method: 'POST',
    body: JSON.stringify({ token }),
  });

// O estado da integração Shopify como o servidor o deriva (MRA-07): nunca traz
// tokens nem credenciais. `shop` só vem em `ligado` e `reconnect_required`.
export type EstadoShopify = 'nao_ligado' | 'ligado' | 'desligado' | 'reconnect_required';

export interface IntegracaoShopify {
  estado: EstadoShopify;
  shop?: string;
  ligada_em?: string;
}

export interface Integracoes {
  shopify: IntegracaoShopify;
}

export const lerIntegracoes = (storeId: string) =>
  pedir<Integracoes>(`/api/lojas/${encodeURIComponent(storeId)}/integracoes`);

export const lerWizardLoja = (storeId: string) =>
  pedir<Wizard>(`/api/lojas/${encodeURIComponent(storeId)}/wizard/loja`);

export const lerComandos = (storeId: string) =>
  pedir<VisaoComandos>(`/api/lojas/${encodeURIComponent(storeId)}/comandos`);

// `chave`: idempotência do pedido. A mesma chave repetida (um retry depois
// de uma falha de rede) dá o mesmo comando, nunca um segundo.
// O id que o control plane dá ao comando de (loja, chave): a MESMA fórmula
// de `idDoComando()` em src/pausa.js (`cmd-` + os 32 primeiros hex de
// sha256(loja "\n" chave)). Pública e determinística — o browser só a usa para
// PROVAR que a resposta é da tentativa que enviou; a autoridade continua a ser
// o servidor. O teste tests/pausa.test.ts compara as duas implementações.
export async function idEsperadoDoComando(storeId: string, chave: string): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest(
    'SHA-256', new TextEncoder().encode(`${storeId}\n${chave}`),
  ));
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  return `cmd-${hex.slice(0, 32)}`;
}

const ESTADOS_DO_COMANDO = new Set(['pending', 'running', 'succeeded', 'failed', 'expired']);
const eObjeto = (v: unknown): v is Record<string, unknown> =>
  v !== null && typeof v === 'object' && !Array.isArray(v);
// Um instante ISO 8601 ESTRITO: data e hora completas, fração de segundo
// opcional e fuso explícito (Z ou ±HH:MM) — a forma do `toISOString()` que o
// Worker grava, mais os offsets. Não usa Date.parse(), que aceita «1», «2026»
// ou «2026-02-30» e normaliza o que devia recusar: a forma valida-se pela
// regex e a data real pelos componentes.
const INSTANTE = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,9})?(?:Z|[+-](\d{2}):(\d{2}))$/;

function diasDoMes(ano: number, mes: number): number {
  if (mes === 2) return ano % 4 === 0 && (ano % 100 !== 0 || ano % 400 === 0) ? 29 : 28;
  return [4, 6, 9, 11].includes(mes) ? 30 : 31;
}

export function eInstante(v: unknown): boolean {
  if (typeof v !== 'string') return false;
  const m = INSTANTE.exec(v);
  if (!m) return false;
  const [ano, mes, dia, hora, minuto, segundo] = m.slice(1, 7).map(Number) as [
    number, number, number, number, number, number,
  ];
  if (mes < 1 || mes > 12 || dia < 1 || dia > diasDoMes(ano, mes)) return false;
  if (hora > 23 || minuto > 59 || segundo > 59) return false;
  if (m[7] !== undefined && (Number(m[7]) > 23 || Number(m[8]) > 59)) return false;
  return true;
}
const eInstanteOuNulo = (v: unknown) => v === null || eInstante(v);

// Uma resposta 2xx só é um sucesso DEFINITIVO se o comando vier completo e for
// exatamente o da tentativa enviada (loja, chave, tipo). Qualquer falha é uma
// resposta ambígua: o servidor pode ter gravado o comando, e a mesma chave tem
// de poder repetir-se. Devolve o motivo, ou null se a resposta está provada.
export async function motivoDeRespostaAmbigua(
  resposta: unknown, storeId: string, tipo: TipoComando, chave: string,
): Promise<string | null> {
  if (!eObjeto(resposta)) return 'a resposta não é um objeto';
  if (typeof resposta.replay !== 'boolean') return 'replay em falta ou fora da forma';
  const c = resposta.comando;
  if (!eObjeto(c)) return 'comando em falta';
  if (c.id !== await idEsperadoDoComando(storeId, chave)) return 'id não corresponde ao pedido';
  if (c.tipo !== tipo) return 'tipo não corresponde ao pedido';
  if (typeof c.estado !== 'string' || !ESTADOS_DO_COMANDO.has(c.estado)) return 'estado fora do contrato';
  if (!Number.isInteger(c.tentativas) || (c.tentativas as number) < 0) return 'tentativas fora da forma';
  if (c.erro !== null && typeof c.erro !== 'string') return 'erro fora da forma';
  if (!eInstante(c.criado_em) || !eInstante(c.expira_em)) return 'datas fora da forma';
  if (!eInstanteOuNulo(c.iniciado_em) || !eInstanteOuNulo(c.terminado_em)) return 'datas fora da forma';
  return null;
}

export const pedirComando = async (storeId: string, tipo: TipoComando, chave: string) => {
  const resposta = await pedir<{ comando: Comando; replay: boolean }>(
    `/api/lojas/${encodeURIComponent(storeId)}/comandos`,
    { method: 'POST', body: JSON.stringify({ tipo, chave }) },
  );
  // Não é um ErroApi (o servidor não recusou nada): a UI trata-a como
  // ambígua e mantém a chave (ChaveDoPedido).
  const motivo = await motivoDeRespostaAmbigua(resposta, storeId, tipo, chave);
  if (motivo !== null) throw new Error('Resposta inesperada do servidor.');
  return resposta;
};

export const submeterWizardLoja = (
  storeId: string,
  baseRevision: number,
  campos: Record<string, { valor: unknown; estado: EstadoCampo }>,
) =>
  pedir<Submissao>(`/api/lojas/${encodeURIComponent(storeId)}/wizard/loja`, {
    method: 'POST',
    body: JSON.stringify({ base_revision: baseRevision, campos }),
  });
