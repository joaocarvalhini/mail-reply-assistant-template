# Auditoria visual e interativa — 8 setembro 2026

> Registo histórico das rondas de 08–09/09/2026. Contagens de testes, medições,
> capturas, formulário local e ausência de publicação referem-se a essas rondas.
> O intake por API e D1 foi acrescentado posteriormente. Consultar
> [README.md](README.md), configuração, implementação e testes para o estado
> atual; este registo não atesta o deployment. As pastas `qa/` citadas são
> evidência local ignorada pelo Git e podem não existir neste checkout.

Esta ronda começou no Chrome real, antes da leitura da implementação visual. Foram aplicadas as quatro skills locais: `premium-web-art-director`, `motion-interaction-director`, `premium-r3f-3d` e `browser-visual-qa`. A stack existente é HTML/CSS/ES modules e Three.js; não se introduziu React ou um novo framework.

## Evidência inicial

Navegação em 1920, 1440, 1024, 768, 390 e 375 px, do Hero ao formulário: scroll lento, normal, rápido, incrementos de 90 px, resize, hover, cursor, CTAs, FAQ, formulário e teclado. Capturas em `qa/browser-round-3/before/`. A referência Dopamine foi aberta e percorrida; a screenshot fornecida orientou contraste e hierarquia, sem cópia.

| Impacto | Área | Problema observado |
| --- | --- | --- |
| Alto | Hero | Texto impresso perde definição face à tipografia HTML. |
| Alto | 3D | Dobras planas e duras, com pouco comportamento de material. |
| Alto | Continuidade | Papel muda de composição; uma rotação esconde a substituição. |
| Alto | Saída | Dobras transparentes criam triângulos sobrepostos. |
| Alto | Workflow | Papel, fontes e processamento parecem independentes. |
| Alto | Contexto | A informação aproxima-se, mas não entra no papel. |
| Alto | Processamento | Bloco escuro tapa o pedido. |
| Alto | Ritmo | Percurso sticky longo para a variação visual. |
| Alto | Revisão | Linha quente sem uma pausa com presença. |
| Médio | Composição | Índice lateral confina a demonstração. |
| Médio | Mobile | Etapas, fontes e resultado demasiado afastados. |
| Médio | Hero mobile | Objeto e controlos chegam tarde. |
| Médio | Cor | Papel e iluminação próximos na temperatura. |
| Médio | Atmosfera | Rotas pouco relacionadas com o estado. |
| Médio | Fecho | CTA sem conclusão visual específica ao email. |

Preservados: limites factuais, revisão explícita, caso sem dados, avisos de exemplo, custos sem preços, FAQ e preparação local do pedido.

## Direção implementada

Obsidiana, luz glacial, papel marfim e acento humano quente. O Hero concentra escala tipográfica e um envelope físico. Superfícies ligeiramente curvas, com normais suaves, fazem a iluminação percorrer as dobras. A mensagem é HTML projetado por perspetiva sobre o papel e partilha o componente do workflow.

No primeiro scroll, as dobras descem opacas e a mensagem alinha com a versão HTML. Não há viragem de perfil ou troca da composição do texto. A chegada aceita o arredondamento de subpíxeis do scroll.

O workflow é aberto, com índice horizontal. O filtro desvia mensagens secundárias; três fontes convergem e encolhem até à mensagem; a análise atua sobre a superfície; o rascunho estabiliza. A revisão desloca o papel e introduz pausa, temperatura quente e ação humana. O exemplo continua sem enviar email.

A duração desktop passou de 390 para 320 svh. Mobile e movimento reduzido usam controlos manuais. Quando permitido, a mudança de etapa interpola o percurso. O contexto móvel usa duas fontes superiores e uma faixa compacta para a encomenda.

## Iterações observadas

1. **Primeira passagem:** composição, mensagem partilhada, transição, cor e revisão. O browser revelou escala excessiva no Hero, contexto tapado, largura intrínseca errada no mobile, papel próximo da revisão e corte na saída.
2. **Segunda passagem:** envelope reduzido/reposicionado, figura mobile com largura própria, espaço reservado para revisão, saída suavizada e curvatura dos materiais.
3. **Terceira correção:** normais analíticas eliminam facetas; encomenda compacta no mobile; margens herdadas removidas dos elementos gráficos; tolerância de um píxel na entrega do Hero.

Capturas intermédias em `pass-1/`, `pass-2/` e `pass-3/`. Corrigidos também um conflito de `inset` no canvas fixo e cache do browser a misturar módulos antigos/novos. As revisões seguintes usaram cache desativada.

## Validação final

Evidência em `qa/browser-round-3/final/`. A pasta `experience/` contém navegação integral e capturas de Hero, workflow, integrações e CTA nas seis larguras principais.

O teste funcional cobre sete larguras, incluindo 320 px: ausência de overflow horizontal, separação entre rascunho e revisão, confirmação invalidada ao editar, caso sem dados, calculadora ilustrativa, download local, teclado e limpeza do formulário. Verifica ainda scroll nos dois sentidos, ausência de aprovação automática, pausa fora do ecrã, pausa humana, movimento reduzido, perda real de contexto WebGL, falha do módulo, HTML sem JavaScript, PDF e ausência de pedidos externos.

Build estático gerado. Os 11 testes unitários passaram. O teste de browser passou sem erros de consola ou pedidos externos. As últimas margens gráficas e escritas DOM foram novamente verificadas no percurso renderizado.

## Performance e limites

Hero: 3.444 triângulos, 14 draw calls, desenho limitado a aproximadamente 60 Hz. Dados ambientes: cerca de 30 Hz. O 3D para depois da entrega e liberta recursos ao desmontar. Mobile não pede Three.js. A mensagem só atualiza texto quando muda de estado.

Carregamento local sem compressão: cerca de 1,02 MB / 285 KB (desktop/mobile); JavaScript de 789 KB / 54 KB. Uma amostra de 1920 px teve p95 de 28 ms e duas pausas acima de 50 ms. Na repetição isolada de cinco segundos: p95 de 7 ms e 301 desenhos WebGL. As outras amostras tiveram p95 de 7 ms. Pico de inicialização de 1,14 s. Os valores dependem da carga e deste computador; não são uma garantia.

Observação por interação real e capturas incrementais, sem transmissão de vídeo contínua. Mobile emulado no Chrome, sem dispositivos físicos. Não se mediram utilização percentual da GPU, Core Web Vitals em produção, Safari ou Firefox.

O formulário prepara um ficheiro local; não recebe pedidos online. PDF, factos, backend e modelo comercial preservados. Nenhuma dependência nova, commit, merge, push ou publicação.

## Correção do refresh — 9 setembro 2026

Ao atualizar a página a 75% da transição, com o módulo principal atrasado, o browser restaurava o scroll a 964 px, mas a figura inicial já estava fora do ecrã. O carregamento condicionado apenas pela interseção dessa figura não montava o 3D: o papel desaparecia da trajetória e surgia diretamente na posição do workflow. A reprodução está em `qa/refresh-fix/reproduced/`.

`main.js` passa a considerar todo o percurso entre o Hero e a entrega ao workflow. Reavalia a necessidade do 3D no arranque, no scroll restaurado, no regresso pelo histórico e nas alterações de viewport ou movimento reduzido. Inicializações pendentes são invalidadas quando o estado da página muda. O cabeçalho também recebe imediatamente o estado correspondente à posição restaurada.

Criado `tests/refresh.cjs`, documentado no README. O build foi regenerado. Validação concluída:

- 11 testes unitários aprovados.
- Teste funcional do browser aprovado em 320, 375, 390, 768, 1024, 1440 e 1920 px, incluindo revisão explícita, formulário, alternativas ao WebGL e pausas da animação.
- 27 cenários de refresh aprovados: cinco posições em três larguras desktop, carregamento lento e normal, cache, chegada ao workflow, regresso ao topo, modo manual, movimento reduzido e alterações de viewport. Confirmados posição e tamanho do papel, cabeçalho e ausência de duplicação da cena.
- Verificação adicional do botão voltar com restauração real da cache de navegação (`pageshow.persisted: true`) e mudança de movimento reduzido durante um import pendente: uma única cena após o regresso.
- Capturas inspecionadas em desktop e mobile. Nenhum erro de consola ou pedido externo nos testes funcionais e de refresh.

Evidência final: `qa/refresh-fix/final/`, `qa/refresh-fix/browser/` e `qa/refresh-fix/lifecycle/`. Os testes aguardam a restauração nativa do scroll, que pode terminar depois de `load`; a simulação de rede mantém a interceção estável durante os imports dinâmicos.

Validação em Chrome local e mobile emulado. Safari, Firefox e dispositivos físicos continuam por testar. Não se repetiram as medições de performance da ronda anterior. O website continua local, com o formulário e as condições comerciais no estado documentado no README.
