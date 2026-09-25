/* Brand lab · Ronda 3 — textos. Avaliação do designer, não decisão. A copy de header e hero é a do C1 (aprovada
   para teste, P2): nenhuma claim nova. */

export const hero = {
  category: 'Atendimento por email para lojas online',
  title: 'Cada email de cliente, preparado como a sua loja o trataria.',
  lead: 'Encontra a encomenda, confirma que é de quem escreve e aplica as regras que a sua loja confirmou. Quem envia é a sua equipa.',
  cta: 'Avaliar a minha loja',
};

export const intro = {
  eyebrow: 'Mail Reply Assistant · laboratório de símbolo · ronda 3 · «Até ao marco» · exploração, não aprovada',
  title: 'Só forma: a lente, o intervalo e o marco.',
  lead: 'A ronda 3 não mexe no conceito. Fica a física da variante 2 da ronda 2: a lente percorre o rail e pára a um intervalo exato de um marco levantado; só a luz atravessa o intervalo. Muda a forma: a silhueta da lente, a relação com o rail, a proporção do marco e o próprio intervalo.',
  fixed: 'Duas correções valem para os três refinamentos. O rail passa a ser do sistema, a tinta: na ronda 2 era magenta, e a lente estava pousada na decisão. E o intervalo passa a ser uma proporção da marca, medida em módulos de 4/64 (a espessura do rail), não uma distância qualquer.',
  chain: ['informação', 'foco', 'preparação', 'aproximação ao limite', 'paragem', 'intervalo'],
};

export const criteria = [
  ['propriedade', 'Propriedade', 'Parece criada para o Mail Reply Assistant?'],
  ['distincao', 'Distinção', 'Reconhece-se sem o nome?'],
  ['premium', 'Premium', 'Parece produto sério, não engenho?'],
  ['simplicidade', '16 · 32 px', 'Sobrevive como favicon?'],
  ['silhueta', 'Silhueta', 'Reconhece-se sem vidro, cor ou efeitos?'],
  ['significado', 'Significado', 'Diz sistema | intervalo | humano?'],
  ['materialidade', 'Materialidade', 'Funciona como objeto físico?'],
  ['motion', 'Motion', 'Tem comportamento distintivo?'],
  ['longevidade', 'Longevidade', 'Imagina-se daqui a vários anos?'],
  ['escalabilidade', 'Escalabilidade', 'Favicon, app icon, header, hero, produto?'],
];

export const refinements = {
  plantado: {
    n: '3·1', name: 'Marco plantado', relation: 'Lente simétrica · rail até ao vértice · marco plantado',
    thesis: 'A correção mais direta da ronda 2. A lente de vidro cortado assenta no fim do rail; o rail acaba no vértice traseiro da lente, e o intervalo começa nessa mesma vertical. O marco é um poste esguio, fora do rail e plantado abaixo dele: pertence ao chão da equipa, não ao caminho do sistema.',
    parts: [
      ['Lente', 'Simétrica: faces de 7,5/64 e bordo plano de 3/64 — cortada, não folha. O contorno tem peso ótico: a face de trás, virada para a decisão, é mais grossa.'],
      ['Lente ↔ rail', 'Pousada no rail. O rail acaba no vértice traseiro: nada do sistema passa dali.'],
      ['Marco', '8 × 24 acima do chão e 4 abaixo do fundo do rail. Mais alto do que largo (nem prateleira nem «■»). O topo fica acima do eixo ótico, para o foco lhe cair na face.'],
      ['Intervalo', '1,5 módulos no eixo (6/64), em cunha: face convexa contra face plana. A 16 px, 2 px limpos.'],
    ],
    object: 'Vidro, rail de grafite, poste magenta plantado. Parada a lente, os raios convergem num ponto da face do marco.',
    gapKind: 'Cunha: convexo contra plano',
    motion: {
      claro: 'Os raios entram com a lente, desfocada; ela ganha foco, desliza no rail e assenta à beira do intervalo, sem ressalto; a luz atravessa-o e pousa num ponto da face do marco. Silêncio.',
      incerteza: 'A lente entra em névoa, avança, hesita uma vez e pára mais cedo; os raios divergem e não chegam ao marco. Silêncio.',
      confirmacao: 'A lente fica onde está; o marco responde uma vez e a face fica marcada. Silêncio.',
    },
  },
  imagem: {
    n: '3·2', name: 'Superfície de imagem', relation: 'Lente best-form · chão cortado pelo arco · marco de face côncava',
    thesis: 'A proposta mais própria. A lente é orientada: a frente, que recebe a informação, é mais curva; a traseira, virada para a decisão, é mais calma. O arco da face traseira continua e corta o chão. A face do marco é côncava e concêntrica: a folga é igual em todos os pontos. É a superfície onde a imagem da lente se forma — o foco não chega a um ponto, chega à face toda.',
    parts: [
      ['Lente', 'Best-form: frente 9/64, traseira 4/64, bordo 2,5/64. Tem direção sem virar vela.'],
      ['Lente ↔ rail', 'O fim do rail continua a curva da face traseira: lente e rail são uma só forma de tinta, com uma só aresta virada para a decisão.'],
      ['Marco', '12 × 23, face côncava concêntrica com a face traseira da lente, assente no mesmo chão que o rail.'],
      ['Intervalo', '1 módulo (4/64), constante do topo do marco até ao fundo do chão. Não é uma cunha: é uma fenda desenhada.'],
    ],
    object: 'O vidro, o chão de grafite cortado pelo arco e o bloco magenta de face côncava. Parada a lente, a luz atravessa a fenda em todos os pontos e a face do marco acende inteira.',
    gapKind: 'Fenda: folga constante',
    motion: {
      claro: 'Os raios entram; a lente ganha foco, desliza e pára com a face traseira à mesma distância de toda a face do marco; a luz atravessa a fenda e a face côncava acende de uma ponta à outra. Silêncio.',
      incerteza: 'A lente entra em névoa, hesita uma vez e pára mais cedo: a curva já não acerta na curva, e os raios divergem. Silêncio.',
      confirmacao: 'A lente fica; o marco responde uma vez e a face fica acesa. Silêncio.',
    },
  },
  territorio: {
    n: '3·3', name: 'Território', relation: 'Lente estreita · rail fino desde o bordo · a decisão como território',
    thesis: 'A proporção mais ousada. A decisão deixa de ser um objeto e passa a território da equipa: uma massa magenta que continua para lá do quadro. O rail entra por um lado e o magenta sai pelo outro — o sinal é uma janela sobre a linha da página. A lente é pequena diante dele.',
    parts: [
      ['Lente', 'Estreita e alta: faces de 6,5/64, 40/64 de altura. Mais instrumento, menos «0».'],
      ['Lente ↔ rail', 'Rail fino (3/64), que entra pelo bordo esquerdo e acaba no vértice traseiro.'],
      ['Marco', 'Uma massa: do intervalo até ao bordo direito, 25/64 acima do chão. Só funciona enquadrada; sem quadro, é um bloco quase quadrado.'],
      ['Intervalo', '2 módulos (8/64): uma zona, não um corte.'],
    ],
    object: 'O vidro diante de uma massa magenta que sai do quadro. Parada a lente, os raios convergem na face do território.',
    gapKind: 'Zona: dois módulos',
    motion: {
      claro: 'Os raios entram; a lente ganha foco, desliza e pára à beira da zona; a luz atravessa-a e pousa na face do território. Silêncio.',
      incerteza: 'A lente entra em névoa, hesita uma vez e pára ainda mais longe; os raios divergem. Silêncio.',
      confirmacao: 'A lente fica; o território responde uma vez. Silêncio.',
    },
  },
};

// Autocrítica: as nove perguntas do brief, respondidas depois dos testes no browser.
export const questions = [
  ['confusao', 'Com que objeto ou símbolo conhecido ainda se confunde?'],
  ['silhueta', 'A silhueta, sozinha, parece própria?'],
  ['px16', 'Sobrevive a 16 px?'],
  ['mono', 'Sobrevive em monocromático?'],
  ['intervalo', 'O intervalo continua a ter significado?'],
  ['ui', 'O marco ainda parece interface?'],
  ['lente', 'A lente ainda parece peão, zero ou lente genérica?'],
  ['premium', 'Parece premium, ou só engenhosa?'],
  ['anos', 'Pode tornar-se um objeto de produto reconhecível ao longo de anos?'],
];
export const critique = {
  plantado: {
    confusao: '«0|»: um zero sublinhado ao lado de uma barra. Em silhueta, uma semente numa linha ao lado de um poste; a 16 px, «♦|».',
    silhueta: 'Não. É a mais limpa e a mais estável, mas é feita de primitivas (oval, linha, retângulo) nas proporções mais óbvias.',
    px16: 'Sim: lente cheia, intervalo de 2 px, marco de 3 px, rail de 2 px, tudo em pixels inteiros. A relação lê-se; a forma não é única.',
    mono: 'Sim: a lente em contorno e o marco sólido mantêm sistema | intervalo | humano sem cor.',
    intervalo: 'Sim, mas é um intervalo genérico: uma cunha entre uma forma convexa e uma plana. Existe; não tem desenho próprio.',
    ui: 'Menos do que na ronda 2 — já não é prateleira: está plantado, fora do rail, mais alto do que largo. Mas lê-se «|»: cursor, separador, barra.',
    lente: 'Zero, a 16–32 px em contorno; semente ou gota em silhueta. O bordo largo afasta-a da folha e da chama, não do zero. O peão desaparece, porque o rail já não está centrado.',
    premium: 'Premium pela contenção, não por uma ideia. Correta e sóbria, sem nada que fique na memória.',
    anos: 'Sozinha, pouco provável. Dependeria por inteiro do movimento e da consistência de uso.',
  },
  imagem: {
    confusao: 'Uma rampa de skate (quarter-pipe): a face côncava sobe do chão e, com a lente ao pé, parece que a lente vai subir por ela — o contrário do sentido. Lente e rail, com a mesma curva, podem ler-se como um rebento num caule. A 16 px, «♦◢».',
    silhueta: 'É a única das três que não se reduz a primitivas: a fenda curva de largura constante, que atravessa o chão, é desenho próprio. Mas é própria com uma leitura errada possível — a rampa.',
    px16: 'Em parte. A 16 px a curva desaparece: fica uma lente cheia e um bloco de face inclinada. O intervalo (1,5 px, em curva) é o mais frágil dos três.',
    mono: 'Sim: a fenda curva vive na silhueta, sem cor.',
    intervalo: 'É o intervalo com mais significado: folga constante, a superfície onde a imagem se forma; o foco chega à face toda, não a um ponto. Mas a razão física (curvatura de campo) não é intuitiva — tem de ser vista em movimento.',
    ui: 'Não parece interface: parece um objeto. O problema é que o objeto pode ser uma rampa.',
    lente: 'A best-form tem direção e, a 64 px ou mais, não se lê «0». A 16 px volta a ser uma semente.',
    premium: 'Como objeto grande (vidro, face côncava que acende), é a mais premium. Como sinal, é a que mais arrisca parecer engenhosa: a lógica da curvatura tem de ser explicada.',
    anos: 'Sim, se a rampa for resolvida: é a única com um comportamento de luz próprio (a face inteira acende em foco) e uma fenda que só esta marca tem.',
  },
  territorio: {
    confusao: 'Sem quadro, um bloco quase quadrado: «■», o parar dos media — ou uma parede. Enquadrado, um ícone de app com uma cena.',
    silhueta: 'Enquadrada, mais do que a 3·1: a linha entra por um lado e o magenta sai pelo outro — é uma janela sobre a linha da página, não um glifo. Sem quadro, não.',
    px16: 'Sim, é a mais legível a 16 px: a massa magenta a sair pelo bordo é uma cor e uma posição reconhecíveis. A lente continua um grão.',
    mono: 'Em parte: em monocromático, a massa escura enquadrada pesa mais do que a lente, e o quadro passa a ser obrigatório.',
    intervalo: 'Sim: o intervalo largo é uma zona, e «o espaço que o sistema não atravessa» lê-se melhor aqui do que nas outras. Perde precisão — parece distância, não folga.',
    ui: 'Não parece um controlo. O risco é outro: parecer uma parede, um bloqueio — negativo para um produto que ajuda.',
    lente: 'Estreita e alta: mais grão do que zero, mais «()» do que «0». Continua a ser uma lente genérica.',
    premium: 'Forte e gráfica, pouco subtil: mais cartaz do que instrumento.',
    anos: 'Como sistema (o magenta como território da equipa, na página e no produto), sim. Como sinal isolado, não.',
  },
};

// 1–5. A ronda 2 · V2 é reavaliada aqui com a mesma severidade (a tabela da ronda 2 fica como estava).
export const baselineName = 'R2 · V2';
export const scores = {
  base: { propriedade: 2, distincao: 2, premium: 3, simplicidade: 3, silhueta: 2, significado: 4, materialidade: 4, motion: 4, longevidade: 3, escalabilidade: 3 },
  plantado: { propriedade: 2, distincao: 2, premium: 4, simplicidade: 4, silhueta: 3, significado: 5, materialidade: 4, motion: 4, longevidade: 4, escalabilidade: 4 },
  imagem: { propriedade: 4, distincao: 4, premium: 4, simplicidade: 3, silhueta: 3, significado: 4, materialidade: 5, motion: 5, longevidade: 3, escalabilidade: 3 },
  territorio: { propriedade: 3, distincao: 3, premium: 3, simplicidade: 5, silhueta: 2, significado: 4, materialidade: 3, motion: 4, longevidade: 3, escalabilidade: 4 },
};

export const gapNotes = [
  ['Ronda 2 · V2', 'O rail magenta leva a lente até ao degrau: a lente está pousada na decisão, e o intervalo é um vazio entre peças de mobília.'],
  ['3·1', 'Cunha: a face convexa da lente contra a face plana do marco. O intervalo é mais estreito no eixo, onde a luz pousa.'],
  ['3·2', 'Fenda: a face côncava é concêntrica com a traseira da lente, e a folga é a mesma em todos os pontos — até ao chão, que também é cortado.'],
  ['3·3', 'Zona: dois módulos entre a lente e o território. É o intervalo que mais se lê como espaço, e o menos preciso.'],
];

export const gate = {
  answer: 'B',
  label: 'B) A forma ainda não é própria o suficiente',
  blocks: [
    ['Resposta', [
      'Nenhum dos três está pronto para um teste externo de reconhecimento como sinal. O problema 1 do brief — uma lente que só esta marca tem — não ficou resolvido: nas três, a 16–32 px, a lente volta a ser um zero ou uma semente, e em silhueta continua a ser uma lente genérica, mais limpa e com peso ótico.',
      'O problema 2 ficou resolvido em parte: o marco já não é prateleira. Mas cada solução trocou esse risco por outro — «|» no 3·1, rampa no 3·2, «■» ou parede no 3·3 (sem quadro).',
    ]],
    ['O que a ronda resolveu', [
      'O rail é do sistema, e a lente nunca toca em magenta. O intervalo é uma proporção (módulos de 4/64) e lê-se a 16 px (2 px limpos no 3·1 e no 3·3; 1,5 px no 3·2). Os favicons têm geometria própria, com a lente cheia a 16 px (deixa de ser um «0» de contorno). O peão desaparece com o rail a arrastar-se atrás da lente. O marco plantado, fora do rail, deixa de ser mobília.',
    ]],
    ['Pode lente + intervalo + marco ser um gesto único?', [
      'Uma vez, sim: na 3·2, a fenda curva de largura constante, que continua a face traseira da lente e corta o chão, junta as três partes num só desenho — sistema | espaço que não atravessa | decisão — sem parecer um ícone de interface. É a única forma desta ronda que não se reduz a primitivas.',
      'Mas esse gesto traz uma leitura errada provável: a face côncava magenta, ao pé de uma lente, parece uma rampa. Uma marca cuja ideia é «parar antes» não pode ter uma rampa para a decisão.',
    ]],
    ['A mais forte: 3·2 · Superfície de imagem', [
      'Não como logótipo — como a direção a continuar. É a única com um intervalo desenhado, com um comportamento de luz que só ela tem (a face inteira acende em foco) e com o melhor objeto grande. O 3·1 fica como alternativa segura: correta, legível, genérica.',
    ]],
    ['O que faria a seguir', [
      'Uma ronda curta só sobre o 3·2, para lhe tirar a rampa sem perder a face côncava. A pista mais honesta vem da própria ótica: a superfície de imagem real é duas a três vezes mais suave do que a face da lente, e a folga fica mais estreita no eixo, onde o foco pousa. Ao mesmo tempo, uma pesquisa só da lente, com o critério «reconhece-se a 16 px sem o marco».',
      'Antes de investir mais, um teste diagnóstico — não de reconhecimento — com 5 a 8 pessoas, mostrando 3·1 e 3·2 sem nome e perguntando só «o que vai acontecer a seguir?». Se a maioria disser «a lente sobe», a face côncava fica arrumada; se disser «pára», a 3·2 passa ao teste de reconhecimento.',
    ]],
  ],
};
