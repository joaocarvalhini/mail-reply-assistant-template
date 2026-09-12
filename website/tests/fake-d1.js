// D1 falso para os testes das Functions: implementa só o que os handlers usam
// (prepare/bind/run/first/all) sobre arrays em memória. Não é um SQL — os
// handlers têm queries fixas e parametrizadas, por isso basta conhecer a
// forma de cada uma.
export function fakeD1() {
  const tabelas = { leads: [], onboardings: [] };
  return {
    tabelas,
    prepare(sql) {
      const tabela = /\bleads\b/.test(sql) ? 'leads' : 'onboardings';
      return {
        args: [],
        bind(...args) { this.args = args; return this; },
        async run() {
          const [id, created_at, estado, payload] = this.args;
          tabelas[tabela].push({ id, created_at, estado, payload });
          return { success: true };
        },
        async first() {
          const linha = tabelas[tabela].find(r => r.id === this.args[0]) ?? null;
          if (linha && /^SELECT payload/.test(sql)) return { payload: linha.payload };
          return linha;
        },
        async all() {
          const results = [...tabelas[tabela]]
            .sort((a, b) => b.created_at.localeCompare(a.created_at))
            .slice(0, 200);
          return { results };
        },
      };
    },
  };
}

// Pedidos de submissão com a forma que o browser produz: mesma origem, JSON.
export function postJson(url, body, headers = {}) {
  return new Request(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Origin: new URL(url).origin, ...headers },
    body: typeof body === 'string' ? body : JSON.stringify(body),
  });
}

// Um onboarding v2 completo e válido, tal como o formulário o entrega (os
// números chegam como texto, porque vêm de FormData).
export const RESPOSTAS_COMPLETAS = {
  'onb.nome_loja': 'Loja Prova',
  'onb.website': 'https://loja-prova.example',
  'onb.mercado': 'Portugal',
  'onb.idiomas': ['PT', 'EN', 'Outro'],
  'onb.idiomas_outro': 'Alemão',
  'onb.contacto_nome': 'Ana Ramos',
  'onb.contacto_email': 'Ana@Loja-Prova.example',
  'onb.caixa_apoio': 'apoio@loja-prova.example',
  'onb.fornecedor_email': 'Microsoft 365 / Outlook',
  'onb.plataforma': 'Shopify',
  'onb.shopify_dominio': 'loja-prova.myshopify.com',
  'onb.voz_saudacao': 'Olá',
  'onb.voz_assinatura': 'Equipa Loja Prova',
  'onb.voz_tratamento': 'Você',
  'onb.voz_tom': 'Equilibrado',
  'onb.voz_evitar': 'Atenciosamente; Caro cliente',
  'onb.esc_limiar_eur': '200',
  'onb.esc_temas_extra': 'suspeita de fraude\nchargebacks',
  'onb.esc_email': 'escalamento@loja-prova.example',
  'onb.esc_nunca_prometer': 'datas concretas de reembolso; descontos fora de campanha',
  'onb.pol_entrega': '2 a 4 dias úteis, Portugal continental',
  'onb.pol_portes': '3,90 €; grátis acima de 50 €',
  'onb.pol_devolucao_dias': '30',
  'onb.pol_devolucao_portes': 'A loja paga',
  'onb.pol_reembolso': '5 dias úteis, pelo mesmo método de pagamento',
  'onb.pol_garantia': '3 anos; acionada por email com fatura',
  'onb.font_url_politicas': 'https://loja-prova.example/pages/politicas',
  'onb.font_url_faq': 'https://loja-prova.example/pages/faq',
  'onb.font_materiais': 'Guias de tom e exemplos de respostas.',
};
