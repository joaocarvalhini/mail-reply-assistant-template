/* Brand lab · Ronda 4 — textos. Avaliação do designer, não decisão. A copy de header e hero é a do C1 (aprovada
   para teste, P2): nenhuma claim nova. */

export const hero = {
  category: 'Atendimento por email para lojas online',
  title: 'Cada email de cliente, preparado como a sua loja o trataria.',
  lead: 'Encontra a encomenda, confirma que é de quem escreve e aplica as regras que a sua loja confirmou. Quem envia é a sua equipa.',
  cta: 'Avaliar a minha loja',
};

export const intro = {
  eyebrow: 'Mail Reply Assistant · laboratório de símbolo · ronda 4 · o intervalo · exploração, não aprovada',
  title: 'Qual é a forma do espaço que a lente nunca atravessa?',
  lead: 'Decisão humana depois da ronda 3: a 3·3 sai, a 3·1 fica só como controlo, a 3·2 é a única direção a continuar — o intervalo curvo começa a ser um gesto próprio, mas a face côncava magenta lê-se como rampa. Esta ronda não procura lente nem conceito: a lente da 3·2 fica fixa, e só mudam o intervalo, o limiar e a face do marco.',
  rule: 'Lente = sistema. Tinta = sistema e rail. Magenta = decisão humana. A lente nunca toca, entra, fica contida ou parece destinada a encaixar no magenta. Só a luz atravessa o intervalo.',
};

export const criteria = [
  ['propriedade', 'Propriedade', 'O gesto parece criado para esta marca?'],
  ['intervalo', 'Intervalo', 'O vazio é intencional, protegido e estável?'],
  ['rampa', 'Sem rampa', 'Não convida a lente a subir ou a entrar?'],
  ['humano', 'Marco humano', 'Lê-se decisão, não interface nem parede?'],
  ['px', '16 · 32 px', 'O intervalo sobrevive?'],
  ['silhueta', 'Sem cor · sem vidro', 'O gesto aguenta-se em silhueta?'],
  ['objeto', 'Objeto', 'Funciona como objeto físico e em movimento?'],
  ['anos', 'Anos', 'Imagina-se como assinatura durante anos?'],
];

export const finalists = {
  abrigo: {
    n: '4·1', name: 'Abrigo', relation: 'Côncava só acima do eixo · vertical abaixo · fenda de um módulo',
    thesis: 'A face humana mantém a curva da 3·2 só onde ela não pode ser subida: acima do eixo ótico, concêntrica com a traseira da lente. Abaixo do eixo é vertical — não há pé de rampa. A face inclina-se ligeiramente sobre o foco, como um abrigo; a fenda de um módulo desce a direito até ao chão.',
    gap: 'Folga constante acima do eixo (concêntrica); abaixo, uma fenda vertical que abre para o chão.',
    marker: 'Marco alto (34/64 acima do chão), 12/64 de largura, assente no mesmo chão que o rail.',
    motion: {
      claro: 'A lente chega, ganha foco e pára; só a luz atravessa a fenda e pousa na face, sob o lábio; a face acende. Silêncio.',
      incerteza: 'A lente chega em névoa, hesita uma vez e pára mais cedo; a luz diverge e não chega ao marco. Silêncio.',
      confirmacao: 'A lente fica; o marco responde uma vez. Silêncio.',
    },
  },
  suave: {
    n: '4·2', name: 'Curvatura suave', relation: 'Côncava de Petzval · três vezes mais suave · mais estreita no eixo',
    thesis: 'A face côncava fica, mas com a curvatura de uma superfície de imagem real — três vezes mais suave do que a face da lente. O intervalo deixa de ser constante: é mais estreito no eixo, exatamente onde o foco pousa, e abre para cima e para baixo. É a 3·2 com menos rampa.',
    gap: 'Mais estreito no eixo (1 módulo), abre ligeiramente para cima e para baixo; o rail pára antes do marco à mesma distância.',
    marker: 'Marco 12 × 23, face côncava de raio 3 × o da lente, assente no chão.',
    motion: {
      claro: 'A lente chega, ganha foco e pára; a luz converge no ponto onde o intervalo é mais estreito e a face acende. Silêncio.',
      incerteza: 'A lente pára mais cedo, em névoa; a luz não chega. Silêncio.',
      confirmacao: 'A lente fica; o marco responde uma vez. Silêncio.',
    },
  },
  fenda: {
    n: '4·3', name: 'Fenda', relation: 'Face plana · fenda reta de um módulo · o chão cortado',
    thesis: 'Nenhuma curva do lado humano: a face do marco é um plano, a um módulo exato do vértice da lente, e a fenda corta o chão com a mesma largura — a espessura do rail. A curvatura é só da lente; a decisão é plana, calma e estável. É o corte ótico mais seco possível.',
    gap: 'Uma fenda de um módulo, igual no eixo e no chão; entre os dois, a cunha da face convexa da lente.',
    marker: 'Marco 12 × 23, face plana, assente no mesmo chão que o rail.',
    motion: {
      claro: 'A lente chega, ganha foco e pára a um módulo do plano; só a luz atravessa a fenda e a face acende. Silêncio.',
      incerteza: 'A lente pára mais cedo, em névoa; a luz diverge. Silêncio.',
      confirmacao: 'A lente fica; o marco responde uma vez. Silêncio.',
    },
  },
};

// Autocrítica: as doze perguntas do brief da ronda 4.
export const questions = [
  ['intencional', 'O gap parece realmente intencional?'],
  ['atravessar', 'Parece uma coisa que a lente vai atravessar?'],
  ['rampa', 'Parece uma rampa?'],
  ['ui', 'Parece UI?'],
  ['dock', 'Parece dock / socket?'],
  ['humano', 'O marker continua inequivocamente humano?'],
  ['cor', 'O gesto funciona sem cor?'],
  ['vidro', 'O gesto funciona sem vidro?'],
  ['px16', 'Sobrevive a 16 px?'],
  ['vs31', 'É mais proprietário do que 3·1?'],
  ['vs32', 'É realmente melhor do que 3·2?'],
  ['anos', 'Conseguimos imaginar esta relação como assinatura da marca durante anos?'],
];
export const critique = {
  abrigo: {
    intencional: 'Sim, acima do eixo: a folga constante entre duas curvas concêntricas é desenhada. Abaixo do eixo é uma fenda comum.',
    atravessar: 'Não. A face é vertical onde a lente assenta, e o lábio fecha por cima em vez de abrir.',
    rampa: 'Não: o pé de rampa desapareceu. Esta é a única das três sem rampa que guarda a curva da 3·2.',
    ui: 'Pouco. O risco novo é outro: um bloco alto ao lado de uma oval pode ler-se «0▌», porta ou parede.',
    dock: 'Ligeiramente: o lábio sobre a lente sugere uma cobertura. Não sugere encaixe, porque abaixo do eixo a face é reta.',
    humano: 'Sim: é o único sólido e a única cor, e é o maior dos três — talvez pesado de mais.',
    cor: 'Em parte: a silhueta mantém a fenda, mas a curva acima do eixo tem 2/64 de flecha e quase não se vê.',
    vidro: 'Sim, a 128 px. O gesto não depende do vidro; depende do tamanho.',
    px16: 'O intervalo sim (2 px, face vertical em pixels inteiros). A curva não: a 16 e 32 px o Abrigo é uma lente cheia e um bloco alto.',
    vs31: 'Um pouco, a 64 px ou mais: o lábio é um detalhe próprio. Abaixo disso, não se distingue da 3·1.',
    vs32: 'Mais correto (sem rampa) e menos próprio: a curva que fazia da 3·2 um gesto ficou reduzida a um detalhe.',
    anos: 'Como detalhe de um objeto grande, sim. Como assinatura compacta, não chega.',
  },
  suave: {
    intencional: 'Sim: o intervalo é mais estreito no eixo, onde o foco pousa — uma razão ótica visível no objeto grande.',
    atravessar: 'Menos do que a 3·2, mas a face ainda desce ao encontro da lente.',
    rampa: 'Ainda um pouco: a face inclina-se para a lente em baixo. É uma rampa suave — o problema diminuiu, não desapareceu.',
    ui: 'Não.',
    dock: 'Não.',
    humano: 'Sim.',
    cor: 'Em silhueta a face lê-se como um bloco ligeiramente inclinado — um trapézio — mais do que como uma curva.',
    vidro: 'Sim, mas sem vidro a razão ótica (a superfície de imagem) deixa de se perceber.',
    px16: 'O intervalo é o mais frágil dos três (1,5 px em curva); a face vira um bloco de lado inclinado.',
    vs31: 'Pouco: a inclinação é o único traço próprio, e é também o traço que lembra rampa.',
    vs32: 'Menos rampa e menos gesto. Uma versão mais tímida da mesma ideia.',
    anos: 'Não: nem resolve a rampa nem guarda a força da 3·2.',
  },
  fenda: {
    intencional: 'Sim: um módulo exato, igual no eixo e no chão, a mesma medida que a espessura do rail. É o intervalo mais preciso das três.',
    atravessar: 'Não: um plano não convida a subir.',
    rampa: 'Não.',
    ui: 'Um pouco: lente, fenda e bloco retangular lêem-se «0▌» — mais pictograma do que símbolo.',
    dock: 'Não.',
    humano: 'Sim: plano, calmo, estável.',
    cor: 'Sim: a fenda vive na silhueta.',
    vidro: 'Sim.',
    px16: 'Sim, a mais robusta: 2 px limpos, face em pixel inteiro.',
    vs31: 'Não o suficiente. É a 3·1 com a lente da 3·2, um marco mais largo e um intervalo mais estreito. A diferença existe, mas não se reconhece sem as duas lado a lado.',
    vs32: 'Mais claro e mais seguro, mas perdeu o que a 3·2 tinha de próprio.',
    anos: 'Como sistema limpo, sim; como gesto que alguém reconhece, não.',
  },
};

// 1–5, as três finalistas mais os dois controlos, com a mesma severidade.
export const scores = {
  controlo: { propriedade: 2, intervalo: 3, rampa: 5, humano: 4, px: 4, silhueta: 3, objeto: 4, anos: 3 },
  original: { propriedade: 4, intervalo: 4, rampa: 1, humano: 4, px: 3, silhueta: 3, objeto: 5, anos: 3 },
  abrigo: { propriedade: 3, intervalo: 4, rampa: 5, humano: 4, px: 3, silhueta: 3, objeto: 4, anos: 3 },
  suave: { propriedade: 3, intervalo: 3, rampa: 3, humano: 4, px: 3, silhueta: 2, objeto: 4, anos: 2 },
  fenda: { propriedade: 2, intervalo: 4, rampa: 5, humano: 4, px: 5, silhueta: 3, objeto: 4, anos: 3 },
};

export const gate = {
  answer: 'B',
  label: 'B) GAP / THRESHOLD STILL NOT DISTINCTIVE ENOUGH',
  blocks: [
    ['Resposta', [
      'A rampa resolve-se — mas, ao resolvê-la, o gesto que fazia da 3·2 uma forma própria encolhe até um detalhe. A curva só era visível porque descia até ao chão; é essa descida que se lê como rampa. Tirada a descida (Abrigo), a curva fica acima do eixo, com dois sessenta e quatro avos de flecha: vê-se num objeto grande, não se vê num sinal. Tirada a curva (Fenda), volta-se à 3·1.',
      'Nenhum dos três intervalos se reconhece sozinho, a 16 ou a 32 px, como «aquela lente que pára naquele intervalo». Lêem-se como «lente, fenda, bloco».',
    ]],
    ['Ganhámos propriedade suficiente para abandonar a 3·1?', [
      'Não. A Fenda é a 3·1 com outra lente; o Abrigo só se distingue da 3·1 a 64 px ou mais; a Suave é menos clara do que a 3·1 e ainda tem rampa. A clareza simples da 3·1 continua a ser a melhor versão compacta desta relação.',
    ]],
    ['Melhor do que a 3·2 original?', [
      'Mais correto — sem rampa no Abrigo e na Fenda —, mas menos próprio. A 3·2 continua a ser o melhor objeto e a única forma com um gesto; o gesto é que está errado para esta marca.',
    ]],
    ['A mais forte desta ronda: 4·1 · Abrigo', [
      'Não como sinal. É a única que guarda a relação ótica da 3·2 (folga concêntrica sobre o foco) sem rampa, e é a que tem o melhor objeto grande desta ronda. Maior risco: um bloco alto que, pequeno, se lê parede ou porta.',
    ]],
    ['O que isto sugere (sem abrir uma ronda 5)', [
      'O comportamento — a lente que foca, hesita, pára, e a luz que atravessa sozinha — é próprio; a forma compacta não. Vale a pena considerar que a lente seja o objeto e a mascote da marca (hero, produto, estados, movimento) e que o símbolo compacto siga outra estratégia, em vez de pedir ao mesmo desenho que seja objeto e favicon ao mesmo tempo.',
    ]],
  ],
};
