/* Brand lab — textos do laboratório. Avaliação do designer, não decisão.
   A copy dos testes de header e hero é a do C1 (aprovada para teste, P2); não há claims novas. */

export const hero = {
  category: 'Atendimento por email para lojas online',
  title: 'Cada email de cliente, preparado como a sua loja o trataria.',
  lead: 'Encontra a encomenda, confirma que é de quem escreve e aplica as regras que a sua loja confirmou. Quem envia é a sua equipa.',
  cta: 'Avaliar a minha loja',
  line: 'Tudo até à decisão.',
};

export const criteria = [
  ['distincao', 'Distinção', 'Reconhece-se como Mail Reply Assistant sem o nome?'],
  ['propriedade', 'Propriedade', 'Foi feito para este produto ou podia ser de qualquer startup de IA?'],
  ['premium', 'Premium', 'Tem presença de produto sério?'],
  ['simplicidade', 'Simplicidade', 'Sobrevive a 16 e 32 px?'],
  ['materialidade', 'Materialidade', 'Funciona como objeto físico?'],
  ['significado', 'Significado', 'A forma tem relação verdadeira com contexto → conhecimento → preparação → decisão?'],
  ['motion', 'Motion', 'Comporta-se de forma característica?'],
  ['longevidade', 'Longevidade', 'Imagina-se daqui a cinco anos sem parecer moda?'],
];

export const directions = {
  a: {
    letter: 'A', relation: 'Repouso', name: 'Lente e marco',
    title: 'A lente pousa na linha',
    thesis: 'O sistema é uma lente: lê, verifica e torna nítido. Leva o caso até à linha e pousa. A linha — a decisão — é matéria, e é da equipa.',
    object: 'Um disco de vidro ótico, com espessura, pousado num trilho magenta. Pelo vidro, o caso fica ampliado e nítido; fora dele continua difuso.',
    chain: [['Contexto', 'o caso por trás, ainda difuso'], ['Conhecimento', 'a lente lê e verifica: o que está por baixo fica nítido'], ['Preparação', 'o caso chega à linha e pousa'], ['Decisão', 'a linha: sólida, magenta, da equipa']],
    motion: {
      grammar: [['Evento', 'Chega um email: o contexto entra, difuso.'], ['Reação', 'A lente ganha foco; o que está por baixo fica nítido.'], ['Aproximação', 'Desce até à linha, sem ressalto.'], ['Paragem', 'Pousa. A linha acende uma vez.'], ['Silêncio', 'Nada se mexe.']],
      uncertain: 'A lente não ganha foco: desce, hesita e pára acima da linha. O espaço que fica é da pessoa.',
      confirm: 'A linha pulsa uma vez e a aresta da lente acende — verificado.',
      frames: [['entrada', 'Evento'], ['foco', 'Foco'], ['aproxima', 'Aproximação'], ['decisao', 'Paragem'], ['normal', 'Silêncio']],
    },
    states: { normal: 'Pousada na linha.', confirmado: 'Nítida; a aresta de luz diz «verificado».', incerteza: 'Em névoa, parada acima da linha.', decisao: 'Pousada; a linha acende uma vez.' },
  },
  b: {
    letter: 'B', relation: 'Convergência', name: 'Lente de perfil e ponto focal',
    title: 'Tudo converge num ponto',
    thesis: 'A lente vista de perfil — dois prismas unidos pela base. O contexto chega disperso; ao atravessá-la, converge num só ponto. O sistema põe tudo em foco; o ponto é da equipa.',
    object: 'Uma lente de cristal em lâmina, de pé no eixo ótico, e uma conta magenta no ponto focal. Os raios entram pontilhados e saem nítidos.',
    chain: [['Contexto', 'raios dispersos, pontilhados'], ['Conhecimento', 'a lente — as regras da loja dobram a luz'], ['Preparação', 'os raios convergem'], ['Decisão', 'o ponto focal: sólido, magenta']],
    motion: {
      grammar: [['Evento', 'Entram raios dispersos.'], ['Reação', 'A lente acende.'], ['Convergência', 'Os raios dobram e desenham-se até ao ponto.'], ['Paragem', 'O ponto enche-se.'], ['Silêncio', 'Nada se mexe.']],
      uncertain: 'Os raios atravessam a lente mas não convergem; o ponto fica vazio. Não há foco: a pessoa decide com a causa.',
      confirm: 'Um anel de foco fecha-se à volta do ponto.',
      frames: [['entrada', 'Evento'], ['foco', 'Reação'], ['normal', 'Convergência'], ['decisao', 'Paragem'], ['normal', 'Silêncio']],
    },
    states: { normal: 'Os raios convergem no ponto.', confirmado: 'O ponto em foco, com o anel.', incerteza: 'Os raios não convergem; o ponto fica vazio.', decisao: 'O ponto cheio, e mais nada.' },
  },
  c: {
    letter: 'C', relation: 'A última parte', name: 'Disco com a última parte sólida',
    replaces: 'Contenção',
    title: 'A última parte é sua',
    thesis: 'Um só disco: o caso inteiro. À esquerda ainda em névoa, ao centro nítido; a última parte é sólida e é da equipa. O sistema prepara quase tudo — a última parte do caso é humana.',
    object: 'Um disco de vidro com um segmento de esmalte magenta. A névoa, o vidro nítido e o sólido — os três graus de certeza da Claridade — num só objeto.',
    chain: [['Contexto', 'a névoa, à esquerda'], ['Conhecimento', 'o vidro nítido, ao centro'], ['Preparação', 'nítido até à aresta'], ['Decisão', 'o segmento sólido: a última parte']],
    motion: {
      grammar: [['Evento', 'O caso chega em névoa.'], ['Reação', 'A névoa recua, da aresta para trás.'], ['Clarificação', 'O disco fica nítido até à aresta.'], ['Paragem', 'A última parte acende.'], ['Silêncio', 'Nada se mexe.']],
      uncertain: 'A névoa chega até à aresta: o caso chega à pessoa ainda por esclarecer.',
      confirm: 'Acende a aresta entre o nítido e o sólido.',
      frames: [['entrada', 'Evento'], ['meio', 'Reação'], ['normal', 'Clarificação'], ['decisao', 'Paragem'], ['normal', 'Silêncio']],
    },
    states: { normal: 'Névoa, nítido, sólido.', confirmado: 'Nítido até à aresta, com a aresta acesa.', incerteza: 'A névoa chega à decisão.', decisao: 'A última parte acende.' },
  },
  d: {
    letter: 'D', relation: 'Passagem', name: 'Lâmina de vidro e lâmina magenta',
    title: '‖ Pronto para revisão · Enviar é da sua equipa',
    thesis: 'Duas lâminas, lado a lado: a de vidro é o que o sistema preparou; a magenta é o que a equipa faz. É a marca ‖ que o produto já usa no hero da Claridade.',
    object: 'Uma lâmina de vidro, com o caso nítido por dentro, e uma lâmina maciça magenta. A luz que atravessa o vidro pousa na lâmina da equipa.',
    chain: [['Contexto', 'o caso por trás'], ['Preparação', 'a lâmina de vidro, com o caso nítido'], ['Passagem', 'chega e pára a um espaço exato'], ['Decisão', 'a lâmina magenta']],
    motion: {
      grammar: [['Evento', 'A lâmina de vidro entra.'], ['Reação', 'Ganha foco: o caso fica nítido por dentro.'], ['Chegada', 'Pára a um espaço exato da lâmina magenta.'], ['Paragem', 'A lâmina magenta responde.'], ['Silêncio', 'Nada se mexe.']],
      uncertain: 'A lâmina chega em névoa, pára mais longe e inclinada: não chega em condições.',
      confirm: 'A luz que atravessa o vidro pousa na lâmina magenta.',
      frames: [['entrada', 'Evento'], ['foco', 'Reação'], ['aproxima', 'Chegada'], ['decisao', 'Paragem'], ['normal', 'Silêncio']],
    },
    states: { normal: 'Lado a lado, com o espaço exato.', confirmado: 'A luz do vidro pousa na lâmina magenta.', incerteza: 'Em névoa, mais longe e inclinada.', decisao: 'A lâmina magenta responde.' },
  },
};

// Autocrítica por direção (a mesma grelha para as quatro), escrita depois dos testes no browser.
const critique = {
  a: [
    ['O que comunica', 'Clareza e limite. A lente torna o caso nítido e pousa na linha; a linha é da equipa. É «Tudo até à decisão» numa forma.'],
    ['O que tem de próprio', 'É o hero da Claridade reduzido a dois materiais. No hero de teste, a linha do símbolo e a linha da página são a mesma coisa: o símbolo não se acrescenta ao site, já está lá.'],
    ['Onde é mais forte', 'Continuidade com o site, 16 e 32 px, monocromático e movimento. O app icon leva a linha de ponta a ponta, como a página.'],
    ['Onde falha', 'O sinal plano, sozinho, é simples: «um anel sobre uma barra». Um estranho não o reconhece sem o sistema à volta. E, ao lado do nome, o anel pode ler-se «O», o artigo — o peso ótico do anel e a laje atenuam, não eliminam.'],
    ['Risco de genérico', 'Médio: «º», avatar, bola numa prateleira.'],
    ['Risco de lúdico', 'Baixo. Não tem cara nem expressão; comporta-se como um instrumento.'],
    ['Em tamanhos pequenos', 'Anel e barra sobrevivem a 16 px e mantêm a relação: é o favicon que continua a dizer alguma coisa.'],
    ['Potencial de motion', 'O mais próprio dos quatro: ganha foco, desce, pousa, a linha acende uma vez. Na incerteza, fica em névoa e pára acima da linha. É o motion que o hero já tem.'],
    ['Como identidade futura', 'Pode ser a presença do sistema dentro do produto: a lente a trabalhar, pousada quando o caso está pronto, em névoa quando pára — sempre sobre a mesma linha.'],
  ],
  b: [
    ['O que comunica', 'Convergência e precisão: o disperso atravessa a lente e fica num só ponto. Explica o produto melhor do que qualquer outra.'],
    ['O que tem de próprio', 'A lente de perfil é rara em marcas; a conta magenta no foco liga-a à decisão.'],
    ['Onde é mais forte', 'O objeto grande. Com os raios é o melhor diagrama do que o produto faz, e o hero mais elegante dos quatro.'],
    ['Onde falha', 'O significado vive nos raios, e os raios não sobrevivem abaixo de 64 px. Sem eles, a 16 e 32 px, o sinal é «0•»: zero e ponto, semente e baga.'],
    ['Risco de genérico', 'Médio: um ponto magenta é genérico; a lente sozinha é uma folha.'],
    ['Risco de lúdico', 'Baixo; algum risco de chama ou vela.'],
    ['Em tamanhos pequenos', 'Legível, mas com outro significado.'],
    ['Potencial de motion', 'Muito bom — os raios dobram e o ponto enche-se —, mas lê-se como física de manual, não como produto.'],
    ['Como identidade futura', 'Forte como ilustração que explica («como funciona»); fraco como marca e como presença no produto.'],
  ],
  c: [
    ['O que comunica', 'Proporção: o sistema prepara quase tudo, a última parte é humana. Os três graus de certeza da Claridade — névoa, nítido, sólido — num só objeto.'],
    ['O que tem de próprio', 'O significado. A forma, não.'],
    ['Onde é mais forte', 'O objeto grande (vidro, névoa e esmalte) e a robustez do app icon.'],
    ['Onde falha', 'A silhueta é a do ícone universal de contraste e modo escuro (◐), de uma lua ou de um indicador de progresso — e sugere percentagem, que o produto recusa. A tentativa de a afastar com uma fenda virou as letras «D)» e «C)».'],
    ['Risco de genérico', 'Alto (◐).'],
    ['Risco de lúdico', 'Baixo.'],
    ['Em tamanhos pequenos', 'Robusto, mas com a leitura errada.'],
    ['Potencial de motion', 'Bom (a névoa recua até à aresta), mas lê-se como carregamento.'],
    ['Como identidade futura', 'Pode dar linguagem ao estado de um caso (quanto está esclarecido); como marca, confunde-se com um controlo de interface.'],
  ],
  d: [
    ['O que comunica', 'Papéis e passagem: o que o sistema prepara, o que a equipa faz. E «sabe quando parar».'],
    ['O que tem de próprio', 'O ‖ já é o glifo de decisão do produto («‖ Pronto para revisão · Enviar é da sua equipa»). É o único dos quatro que o produto já escreve.'],
    ['Onde é mais forte', 'A silhueta mais robusta a 16 px e em monocromático; coerência total com as marcas de origem.'],
    ['Onde falha', 'Lê-se «pausa», o controlo de media mais universal que existe. Sem contexto não é Mail Reply Assistant. Como objeto, duas lâminas são pouco memoráveis — a de vidro lê-se como um telemóvel.'],
    ['Risco de genérico', 'Alto.'],
    ['Risco de lúdico', 'Baixo.'],
    ['Em tamanhos pequenos', 'Excelente.'],
    ['Potencial de motion', 'Claro — a lâmina chega, pára a um espaço exato e a magenta responde —, mas pouco característico.'],
    ['Como identidade futura', 'Excelente glifo de estado dentro do produto; fraco como marca principal.'],
  ],
};
for (const id of Object.keys(critique)) directions[id].critique = critique[id];

// Avaliação 1–5 com a razão curta de cada nota. É a leitura do designer, não uma decisão.
export const scores = {
  a: { distincao: [4, 'Só com a linha do site; sozinho, 3'], propriedade: [4, 'É o hero reduzido'], premium: [4, 'Instrumento ótico, sóbrio'], simplicidade: [5, 'Anel e barra a 16 px'], materialidade: [4, 'Vidro sobre trilho'], significado: [5, '«Tudo até à decisão»'], motion: [5, 'Foca, pousa, a linha acende'], longevidade: [4, 'Ótica, não moda'] },
  b: { distincao: [3, 'Silhueta rara, mas «0•»'], propriedade: [3, 'Sem raios, ótica genérica'], premium: [4, 'Cristal e conta'], simplicidade: [3, 'Perde os raios'], materialidade: [5, 'O melhor objeto'], significado: [4, 'Convergência'], motion: [4, 'Raios que convergem'], longevidade: [4, 'Diagrama clássico'] },
  c: { distincao: [2, 'Lê-se «◐» ou lua'], propriedade: [3, 'Significado próprio, forma comum'], premium: [4, 'Vidro e esmalte'], simplicidade: [4, 'Robusto'], materialidade: [4, 'Três materiais num'], significado: [4, 'A última parte'], motion: [3, 'Parece carregamento'], longevidade: [3, 'Lido como interface'] },
  d: { distincao: [2, 'Lê-se «pausa»'], propriedade: [3, 'Glifo do produto'], premium: [3, 'Sóbrio, pouco objeto'], simplicidade: [5, 'Duas barras'], materialidade: [3, 'Duas lâminas'], significado: [4, 'Passagem'], motion: [3, 'Chegar e parar'], longevidade: [4, 'Neutro'] },
};

export const verdict = [
  ['Recomendação: A · Lente e marco', [
    'É a única das quatro que junta significado verdadeiro, sobrevivência a 16 px e um comportamento próprio. E é a única que o site já está a desenhar: a linha magenta onde o caso pousa é o elemento proprietário mais forte que a Claridade tem, e a lente é o que a janela do caso faz. No hero de teste, o símbolo e a página deixam de ser duas coisas.',
    'O motion confirma-o: focar, descer, pousar, a linha acende — e, na incerteza, parar antes da linha. Nenhuma outra direção tem um comportamento tão próprio e tão ligado ao produto.',
  ]],
  ['Mas ainda não é uma marca proprietária acabada', [
    'O teste principal — «isto é Mail Reply Assistant sem o nome?» — só passa com o sistema à volta. O sinal plano, sozinho, é um anel sobre uma barra; um estranho não o reconhece. O que é próprio em A é a relação (a lente pousa na decisão) e o comportamento, não a silhueta.',
    'Para chegar a marca: a linha tem de ser a constante em todo o lado (site, produto, ícone) e o símbolo passa a ser a sua unidade; o detalhe ótico (o anel iluminado de cima à esquerda, a refração da linha dentro da lente) tem de ficar preciso e próprio; e é preciso testar reconhecimento com pessoas.',
  ]],
  ['O que as outras três dão à marca, sem serem a marca', [
    'B · a convergência é a melhor ilustração de «como funciona»: os raios dispersos que ficam num ponto. D · o ‖ continua a ser o glifo de estado dentro do produto, onde já existe. C · os três graus de certeza num objeto dão linguagem ao estado de um caso. Nenhuma aguenta, sozinha, o teste do nome tapado: B vira «0•», C vira «◐», D vira «pausa».',
  ]],
  ['Maior potencial proprietário · melhor favicon · melhor objeto grande', [
    'Potencial proprietário: A, pela relação com a linha e pelo comportamento. Favicon: D é a silhueta mais robusta, mas diz «pausa»; A é a melhor combinação de robustez e significado. Objeto grande: B é o objeto mais bonito e o que melhor explica; A é o que melhor funciona como hero, porque é o próprio hero.',
  ]],
  ['Riscos', [
    'O «O» ao lado do nome, lido como artigo. A leitura «º» ou de avatar em tamanhos médios. Dependência da linha: se o site perder a linha magenta, A perde metade do significado. O vidro como tendência (Liquid Glass): o símbolo tem de viver sem translucidez — e vive, em plano e monocromático. Nenhuma destas direções foi vista por lojistas.',
  ]],
  ['O que testaria a seguir', [
    'Um teste de reconhecimento com 5 a 8 pessoas: os quatro sinais sem nome e, depois, ao lado da página Claridade — «qual é deste produto?». Uma ronda só de A: proporção anel/laje, lockups sem a leitura «O» (símbolo depois do nome, ou mais afastado), o ícone ao lado dos da Shopify e do Outlook, e o favicon num separador real.',
  ]],
];
