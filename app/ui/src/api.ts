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

export const lerWizardLoja = (storeId: string) =>
  pedir<Wizard>(`/api/lojas/${encodeURIComponent(storeId)}/wizard/loja`);

export const lerComandos = (storeId: string) =>
  pedir<VisaoComandos>(`/api/lojas/${encodeURIComponent(storeId)}/comandos`);

// `chave`: idempotência do pedido. A mesma chave repetida (um retry depois
// de uma falha de rede) dá o mesmo comando, nunca um segundo.
export const pedirComando = async (storeId: string, tipo: TipoComando, chave: string) => {
  const resposta = await pedir<{ comando: Comando; replay: boolean }>(
    `/api/lojas/${encodeURIComponent(storeId)}/comandos`,
    { method: 'POST', body: JSON.stringify({ tipo, chave }) },
  );
  // 2xx sem o comando (uma página do Access, um proxy…) não prova que o
  // pedido foi aceite: fica ambíguo, com a mesma chave.
  if (typeof resposta?.comando?.id !== 'string') throw new Error('Resposta inesperada do servidor.');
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
