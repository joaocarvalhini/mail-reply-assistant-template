# Documento para clientes

O PDF **Mail Reply Assistant - Funcionamento e custos.pdf** é a versão visual para enviar a clientes: três páginas A4, texto selecionável, fontes incorporadas, diagramas vetoriais e ligação à referência da API.

## Fontes e geração

A fonte vive aqui, em `documentos/`, e é versionada. O que ela gera vive em
`entregas/mail-reply-assistant/`, que o `.gitignore` exclui por inteiro. São
pastas irmãs com o mesmo nome, pelo mesmo motivo que `lojas/` e `estado/`: uma
é escrita por pessoas e vai para o git, a outra é escrita pela máquina e nunca
lá deve chegar.

Nesta pasta, versionado:

- `conteudo.json`: texto e organização do documento. Editar aqui o conteúdo.
- `gerar_documento.py`: composição visual, ícones, estilos e exportação.
- `requirements.txt`: a única dependência, o ReportLab.
- `.pdf`: documento final para distribuição.
- `.md` e `.rtf`: cópias lineares do mesmo conteúdo, para leitura e edição. O RTF pode ser aberto no Word; não reproduz a paginação nem os diagramas do PDF. Alterações feitas nestas cópias devem ser transpostas para o JSON antes de voltar a gerar.

Requer Python 3 e ReportLab:

```sh
python -m pip install -r documentos/mail-reply-assistant/requirements.txt
```

O ReportLab **não entra no `requirements.txt` da raiz**: o assistente não o usa
em execução, e uma dependência de uma ferramenta de documentos não tem que ser
instalada em cada máquina que corre o assistente.

A geração usa as fontes Vera incluídas no ReportLab; não requer fontes instaladas no sistema, navegador, acesso à rede ou configuração da automação.

A partir de qualquer pasta:

```sh
python documentos/mail-reply-assistant/gerar_documento.py
```

Por omissão os resultados vão para `entregas/mail-reply-assistant/`, seja qual
for a pasta de onde o comando é dado — o destino é calculado a partir da
localização do script, não do diretório atual. Para gerar uma versão de revisão
sem substituir a entrega:

```sh
python documentos/mail-reply-assistant/gerar_documento.py --output-dir entregas/mail-reply-assistant/.qa/revisao
```

O gerador não importa nem executa o projeto Mail Reply Assistant.

> [!NOTE] Os atalhos antigos deixaram de funcionar
> `entregas/mail-reply-assistant/.qa/criar_documento.py` e `criar_rtf.py` eram
> duas linhas que corriam o gerador da pasta acima. Com a fonte em
> `documentos/`, o caminho que eles calculam já não existe. Ficam onde estão,
> numa pasta ignorada, até serem apagados: chamar o gerador pelo caminho novo é
> o que passa a valer.

## Verificação visual

Depois de mudar conteúdo ou estilos, gerar e renderizar todas as páginas com Poppler:

```sh
pdftoppm -png -r 144 "Mail Reply Assistant - Funcionamento e custos.pdf" pagina
```

Inspecionar as imagens: margens, alinhamentos, textos dentro dos cartões, ausência de sobreposições, tamanho de letra, diagramas e rodapés. Confirmar também as três páginas A4, a seleção de texto e a ligação clicável à documentação. Os limites de altura do gerador ajudam a detetar excesso de texto, mas não substituem esta inspeção.

Os registos de composição ficam em `.qa/layout.json`; os ficheiros de revisão e a versão anterior estão organizados em `.qa/`.

## Estrutura e conteúdo preservado

1. Produto, entrega, integrações, fluxo de atendimento, revisão humana e limites.
2. Componentes do custo, faturação, tokens de entrada/saída e fatores de consumo.
3. Implementação, entrega e operação; trabalho envolvido; manutenção contratada; exemplo ilustrativo de retorno.

Os parágrafos de entrega passaram a cartões; o funcionamento e os tokens passaram a diagramas; o trabalho técnico passou a grelha; os custos passaram a quatro componentes; o exemplo passou a cálculo visual. As explicações de manutenção e âmbito foram reunidas junto das fases do serviço.

Mantêm-se a revisão e o envio pela equipa; ausência de execução de reembolsos, cancelamentos e alterações de encomendas; possibilidade de erros; processamento por fornecedor externo; limites das integrações; configuração e estado por loja como trabalho de implementação; condições da proposta; custos de análise sem rascunho, cache e operações adicionais; estimativa com casos representativos e confirmação pelo consumo real; e distinção entre tempo libertado e redução efetiva de despesas. Não foram acrescentados preços, funcionalidades, resultados medidos ou garantias.
