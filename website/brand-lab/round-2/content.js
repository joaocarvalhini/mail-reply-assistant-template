/* Brand lab · Ronda 2 — textos. Avaliação do designer, não decisão. A copy de header e hero é a do C1
   (aprovada para teste, P2): nenhuma claim nova. */

export const hero = {
  category: 'Atendimento por email para lojas online',
  title: 'Cada email de cliente, preparado como a sua loja o trataria.',
  lead: 'Encontra a encomenda, confirma que é de quem escreve e aplica as regras que a sua loja confirmou. Quem envia é a sua equipa.',
  cta: 'Avaliar a minha loja',
};

export const criteria = [
  ['propriedade', 'Propriedade', 'Parece criada para o Mail Reply Assistant?'],
  ['distincao', 'Distinção', 'Reconhece-se sem o nome?'],
  ['premium', 'Premium', 'Parece produto sério e bem desenhado?'],
  ['simplicidade', 'Simplicidade', 'Sobrevive mesmo a 16 e 32 px?'],
  ['silhueta', 'Silhueta', 'Reconhece-se sem vidro, cor ou efeitos?'],
  ['significado', 'Significado', 'Diz clarificação + limite + humano?'],
  ['materialidade', 'Materialidade', 'Funciona como objeto físico?'],
  ['motion', 'Motion', 'Tem comportamento distintivo?'],
  ['longevidade', 'Longevidade', 'Imagina-se daqui a vários anos?'],
  ['escalabilidade', 'Escalabilidade', 'Favicon, app icon, header, hero, produto, motion?'],
];

export const variants = {
  v1: {
    n: '1', name: 'Pousada', relation: 'Lente + rail',
    thesis: 'A lente chega, foca e assenta no rail. A luz que ela junta pousa na linha, à frente dela. É a A com o instrumento da B.',
    object: 'Uma lente de perfil com os bordos retificados, pousada num rail magenta. A luz converge num ponto do rail, à frente da lente.',
    chain: ['difuso: os raios entram pontilhados', 'foco: atravessam a lente e ficam nítidos', 'preparação: a lente assenta no rail', 'decisão: o rail é da equipa; a luz pousa nele'],
    motion: {
      claro: 'Os raios entram; a lente chega de cima, ganha foco e assenta no rail; a luz converge num ponto à frente dela; os raios apagam-se e fica o ponto de luz.',
      incerteza: 'A lente não ganha foco: desce, hesita uma vez e fica acima do rail; os raios divergem e não chegam à linha.',
      confirmacao: 'Com a lente parada, o rail responde: acende uma vez.',
    },
  },
  v2: {
    n: '2', name: 'Até ao marco', relation: 'Lente + rail + marco',
    thesis: 'A lente desliza no rail e pára a um espaço exato do marco — o degrau magenta onde começa a decisão. O foco termina na face do marco; a lente não lhe toca.',
    object: 'Um banco ótico: rail com batente. A lente de vidro pára antes do marco; a luz que atravessa a lente acaba na face dele.',
    chain: ['difuso: os raios entram pontilhados', 'foco: a lente ajusta-se e os raios ficam nítidos', 'preparação: desliza no rail até ao limite', 'decisão: o marco — o foco acaba na face dele'],
    motion: {
      claro: 'Os raios entram com a lente; ela ganha foco, desliza no rail e pára a um espaço exato do marco; a luz converge na face do marco; silêncio.',
      incerteza: 'A lente entra em névoa, desliza, hesita uma vez e pára mais cedo; os raios divergem e não chegam ao marco.',
      confirmacao: 'Com a lente parada, o marco responde: acende uma vez.',
    },
  },
  v3: {
    n: '3', name: 'Diante do limiar', relation: 'Meia lente + limiar',
    thesis: 'A mesma lente cortada na face de saída: a face plana fica paralela ao limiar. A lente aproxima-se, pára diante dele, e o foco termina exatamente na face do limiar.',
    object: 'Uma lente plano-convexa diante de uma lâmina magenta vertical. Os raios convergem na face da lâmina e não passam.',
    chain: ['difuso: os raios entram pontilhados', 'foco: a face curva junta a luz', 'preparação: a lente aproxima-se do limiar', 'decisão: o limiar — o foco acaba na face dele'],
    motion: {
      claro: 'Os raios entram com a lente; ela ganha foco, avança e pára diante do limiar; a luz converge na face do limiar; silêncio.',
      incerteza: 'A lente avança em névoa, hesita e pára longe; os raios divergem.',
      confirmacao: 'Com a lente parada, o limiar responde: acende uma vez.',
    },
  },
};

export const critique = {
  v1: [
    ['O que tem de próprio', 'A lente de perfil com bordos retificados assente na linha magenta: o hero da Claridade com o instrumento da B, e a luz a pousar na linha.'],
    ['O que ainda parece genérico', 'Parada, a 16–32 px, é um oval sobre uma barra. O problema da A volta com outra forma.'],
    ['Com que pode confundir-se', 'O algarismo «0» sublinhado; em silhueta cheia, um peão de xadrez ou uma chama num castiçal.'],
    ['Logo tecnológico banal?', 'Médio. Não tem os clichés da IA, mas também não tem nada que só ela tenha.'],
    ['Premium?', 'Como objeto, sim. Como sinal plano, discreto demais.'],
    ['A 16 px', 'Sobrevive (oval e barra), mas o oval é só um oval.'],
    ['Sem vidro · sem magenta', 'Sem vidro, funciona. Sem magenta, vira «0» sublinhado e perde metade do sentido.'],
    ['Limite humano', 'Correto — pousa, não atravessa —, mas «pousar» é tocar a decisão; não diz «pára antes».'],
    ['Maior risco', 'Ler-se como o algarismo zero sublinhado.'],
  ],
  v2: [
    ['O que tem de próprio', 'O rail com o marco levantado: um degrau magenta que só esta marca tem. A lente pára a um espaço exato dele e o foco acaba na face do marco. É um banco ótico — um instrumento real — e a frase «tudo até à decisão» numa forma.'],
    ['O que ainda parece genérico', 'A lente, sozinha, continua a ser um oval a 16 px; a propriedade está na relação com o marco, não na lente.'],
    ['Com que pode confundir-se', '«0_|», um underscore e uma barra; em silhueta cheia, um peão junto a um degrau; um pictograma de «objeto e batente».'],
    ['Logo tecnológico banal?', 'Não. A composição é estranha à categoria — não há nada parecido em IA ou SaaS —, mas é também menos imediata.'],
    ['Premium?', 'Sim: como objeto (vidro, rail, batente) e como sinal, pela precisão do espaço entre a lente e o marco.'],
    ['A 16 px', 'A relação sobrevive: oval, espaço, degrau. É a única das três em que «parar antes do humano» ainda se lê a 16 px.'],
    ['Sem vidro · sem magenta', 'Sim nos dois casos: a silhueta (lente, espaço, degrau) mantém a paragem sem cor nem efeitos.'],
    ['Limite humano', 'O mais correto das três: a lente não toca no marco; só a luz lá chega.'],
    ['Maior risco', 'Parecer um pictograma de interface (objeto + batente) em vez de uma marca; o degrau pode ler-se como mobília.'],
  ],
  v3: [
    ['O que tem de próprio', 'A face plana da meia lente paralela ao limiar: o sistema e a decisão frente a frente, com o foco a acabar exatamente na face da decisão.'],
    ['O que ainda parece genérico', 'O sinal plano é tipográfico: um meio-oval e uma barra.'],
    ['Com que pode confundir-se', 'A letra «D» partida, «d|», um parêntese e uma barra; a 16 px, perto de «pausa».'],
    ['Logo tecnológico banal?', 'Médio: limpo, mas lê-se como glifo.'],
    ['Premium?', 'O objeto grande é o mais limpo dos três; o sinal, menos.'],
    ['A 16 px', 'Legível, mas lê-se «(|».'],
    ['Sem vidro · sem magenta', 'Sem vidro, sim; sem magenta, vira um «D» partido.'],
    ['Limite humano', 'Correto: face a face, sem toque, o foco acaba no limiar.'],
    ['Maior risco', 'A letra D — e dobra a regra da mesma espécie: é meia lente, não a lente.'],
  ],
};

export const scores = {
  v1: { propriedade: 3, distincao: 3, premium: 4, simplicidade: 5, silhueta: 3, significado: 4, materialidade: 4, motion: 4, longevidade: 4, escalabilidade: 4 },
  v2: { propriedade: 4, distincao: 4, premium: 4, simplicidade: 4, silhueta: 4, significado: 5, materialidade: 5, motion: 5, longevidade: 4, escalabilidade: 4 },
  v3: { propriedade: 3, distincao: 3, premium: 4, simplicidade: 4, silhueta: 3, significado: 4, materialidade: 4, motion: 4, longevidade: 3, escalabilidade: 3 },
};

export const verdict = [
  ['Ainda não chegámos a uma forma suficientemente forte', [
    'A família está certa — lente de perfil, linha da decisão, luz que chega à face do humano sem a lente lhe tocar —, e é melhor do que qualquer direção da ronda 1: tem objeto, tem instrumento e tem uma semântica correta. Mas o teste principal continua a falhar no sinal isolado: a 16 px a lente é um oval e, em silhueta cheia, um peão. O que é próprio está na relação e no comportamento; a lente, sozinha, ainda não é uma forma que só esta marca tenha.',
  ]],
  ['A variante mais forte: 2 · Até ao marco', [
    'É a única das três em que «parar antes do humano» se lê em todos os tamanhos: oval, espaço, degrau — até a 16 px e sem cor. O marco levantado é o elemento mais proprietário que a família produziu: um batente magenta que não existe noutras marcas de software, e que dá à frase «Tudo até à decisão» uma forma física (o rail leva até ali; a partir dali é a equipa).',
    'É também a que tem o melhor motion: a lente entra, ajusta o foco, desliza e pára a um espaço exato do marco; a luz acaba na face dele; e, na confirmação, é o marco que responde. É um instrumento que se comporta — sem cara e sem mascote.',
  ]],
  ['As outras duas', [
    '1 · Pousada é a continuação direta da A: a mais simples e a que melhor sobrevive como favicon, mas é a que mais se lê como «0» sublinhado e a lente toca na decisão. 3 · Diante do limiar tem o objeto grande mais limpo e o foco mais literal (acaba na face do limiar), mas o sinal lê-se como a letra D partida e usa meia lente, o que dobra a regra de uma só espécie.',
  ]],
  ['Respostas curtas', [
    'Maior potencial de marca proprietária: 2. Melhor favicon: 1 (a forma mais simples a 16 px), com 2 muito perto e com mais significado. Melhor objeto grande: 3 (o mais limpo), com 2 logo a seguir. Melhor motion: 2. Melhor «Tudo até à decisão.»: 2. Maior potencial de presença física / mascote abstrata: 2 — a lente que desliza, hesita e pára antes do marco é um instrumento com comportamento.',
  ]],
  ['Merece teste externo?', [
    'Sim, a 2 — mas como teste da relação, não do logótipo: mostrar o sinal sem nome e o objeto em movimento a 5–8 pessoas e perguntar o que faz e quem decide. Antes de a tratar como marca, é preciso uma ronda só sobre a silhueta da lente (tirar-lhe o peão e o zero) e sobre a proporção do marco (tirar-lhe a prateleira).',
  ]],
];
