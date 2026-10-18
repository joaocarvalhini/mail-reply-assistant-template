---
title: Como acrescentar uma loja
type: guide
status: implemented
tags:
  - template
  - onboarding
---

# Como acrescentar uma loja

> **Pergunta que este documento responde:** o que é preciso fazer, por ordem,
> para pôr este assistente a trabalhar numa loja nova?

Escrito para quem nunca viu o projeto. Não é preciso alterar código nenhum:
há um teste (`LojaNova`) que copia a loja de exemplo, muda-lhe os valores e
falha se alguma vez for preciso mexer no núcleo para isso.

O passo que demora mais é o 6, e não é técnico. Conte com **dias**, não horas —
é o que a experiência da primeira loja mostrou.

> [!IMPORTANT] Comece pela admissão, não por aqui
> Para admitir um cliente novo, a cadeia é
> [`admissao-de-uma-loja.md`](admissao-de-uma-loja.md): qualificação,
> onboarding operacional, configuração técnica, geração, dry-run, go-live. O
> `criar_loja.py` recolhe as respostas numa ficha estruturada e gera a partir
> dela o `loja.toml`, a base de conhecimento e a voz, com um relatório do que
> ficou por responder e do que se contradiz.
>
> Este documento é a **referência do caminho manual**: o que cada variável
> significa, e o que o gerador faz por baixo. Os passos 0, 3, 7 e 8 são os
> mesmos nos dois caminhos.

---

## 0 · Preparar o ambiente

Uma vez por máquina. Sem isto, o passo 7 não corre.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# .venv/bin/python -m pip install -r requirements.txt         # Linux/macOS
```

São quatro dependências de runtime e nenhuma de desenvolvimento. Os testes
correm na biblioteca padrão.

## 1 · Copiar a pasta da loja

```bash
cp -r lojas/exemplo lojas/a-nova-loja
```

Pelo caminho gerado, isto não se faz: o `criar_loja.py --gerar` escreve a pasta
de raiz e copia do molde só o que não tem conteúdo de loja. Copiar a pasta
inteira à mão é o que arrisca deixar lá texto da loja anterior.

Fica com uma pasta completa para preencher:

```
lojas/a-nova-loja/
  loja.toml                    o que a loja é e diz
  knowledge/                   a única fonte que o modelo pode citar
    politicas.md               ← substituir por informação real
    politicas.md.template      ← o formulário de onboarding, fica fora do prompt
  prompt/voz.md                como esta loja escreve
  prompt/exemplos.md           pares email → decisão
  blocklist.txt                domínios a descartar, específicos desta loja
  casos.json                   banco de ensaio
  fixtures/                    imagens usadas por casos de ensaio
  shopify-app/shopify.app.toml manifesto da app da loja na Shopify
```

Não apague a `lojas/exemplo/`. É dela que se copia da próxima vez, e há testes
que a usam.

## 2 · Preencher o `loja.toml`

```toml
[loja]
nome       = "Nome comercial"     # entra no prompt
assinatura = "Como assina"        # assina os rascunhos
saudacao   = "Olá"

[correio]
categoria_rascunho = "IA-Rascunhado"
categoria_humano   = "Precisa de humano"
prefixo_rascunho   = "--- rascunho automático · rever e apagar esta linha ---"

[politica]
prazo_devolucao_dias = 30
limiar_urgencia_eur  = 80
frequencia_urgente   = "uma ou duas vezes por mês"
```

> [!WARNING] O `prazo_devolucao_dias` aparece em dois sítios
> Aqui, e em prosa na base de conhecimento. Se puser 30 aqui e deixar a base a
> dizer 14, o assistente calcula um prazo e escreve outro na mesma resposta.
> O teste `ConfiguracaoDaLoja` confronta os dois **em todas as lojas de
> `lojas/`**, a nova incluída — deixou de ser preciso confirmar à mão.

**Não deixe o `prefixo_rascunho` vazio no início.** Se aquela linha aparecer
num email enviado a um cliente, fica a saber-se no próprio dia que ninguém
está a rever. Esvazia-se quando a revisão estiver estabelecida, não antes.

## 3 · As credenciais e a loja, no `.env`

Se já recolheu a configuração técnica na ficha da loja, o
`criar_loja.py --env --loja <nome>` imprime o fragmento com os
identificadores já preenchidos — cole-o e escreva à mão só as três linhas
de segredos, que nunca passam por ficheiro nenhum desta ferramenta. O resto
desta secção continua a valer como referência do que cada variável significa.

> A loja usa Gmail e não Outlook? **Pare aqui.** As quatro perguntas de
> viabilidade — e o que muda entre Workspace e conta gratuita — estão em
> [`como-acrescentar-um-fornecedor.md`](como-acrescentar-um-fornecedor.md),
> secção "Antes de escrever código". Respondê-las depois de prometer prazo
> é o erro caro.

Copie o `.env.example`. A variável mais importante é a que diz qual é a loja:

```
LOJA_DIR=lojas/a-nova-loja
```

**Não há loja por omissão.** Sem esta linha o assistente não arranca. É
deliberado: uma omissão codificada seria a loja da instalação anterior, e uma
variável esquecida punha esta loja a responder a clientes com a base de
conhecimento e a assinatura de outra empresa.

Daqui deriva **tudo o resto**: o `loja.toml`, a `knowledge/`, o `prompt/`, a
blocklist, os casos de ensaio e — o que mais importa quando há mais do que uma
loja — a pasta de estado. Não há mais caminhos para acertar, e não há nome de
base de dados para escolher.

| | Onde | Versionado |
|---|---|---|
| O que a loja **é** | `lojas/a-nova-loja/` | Sim |
| O que a instalação **escreve** | `estado/a-nova-loja/` | **Nunca** |

Em `estado/a-nova-loja/` ficam a base de dados (`assistente.db`, com o cursor
da caixa e o registo de decisões), as cópias de segurança (`backups/`) e, no
Windows, os logs (`logs/`). No Linux os logs vão para o journal do systemd,
por unidade.

As variáveis dividem-se em duas famílias, e vale a pena saber qual é qual:

- **Da instalação** (mudam de máquina para máquina): as credenciais, o
  `LOJA_DIR`, o `DRY_RUN`, os webhooks. Vivem no `.env`.
- **Da loja** (iguais em todas as máquinas dessa loja): nome, assinatura,
  saudação, categorias do Outlook, prazos. Vivem no `loja.toml`.

As oito credenciais obrigatórias:

| Variável | Onde se obtém |
|---|---|
| `ANTHROPIC_API_KEY` | console.anthropic.com |
| `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET` | Registo de aplicação no Azure |
| `SHOPIFY_STORE`, `SHOPIFY_CLIENT_ID`, `SHOPIFY_CLIENT_SECRET` | App na Shopify da loja |
| `MAILBOX` | A caixa de apoio, ex.: `apoio@a-loja.pt` |

> [!IMPORTANT] Peça `Mail.ReadWrite` e mais nada
> Não peça `Mail.Send`. É a ausência dessa permissão que faz com que o pior
> resultado possível de qualquer falha seja um rascunho que alguém apaga.
>
> E aplique uma `New-ApplicationAccessPolicy` a restringir a aplicação a essa
> caixa. Sem isso, a aplicação lê a organização inteira. Ponha o endereço de
> outra caixa real em `OUTRA_CAIXA_VERIFICACAO` e o assistente confirma
> sozinho, uma vez por dia, que continua sem lhe conseguir aceder.

Na Shopify, preencha o `client_id` e o `application_url` em
`lojas/a-nova-loja/shopify-app/shopify.app.toml`. O secret vai para o `.env` e
nunca para lá.

**Dois modos para a credencial da Shopify.** As `SHOPIFY_CLIENT_ID` e
`SHOPIFY_CLIENT_SECRET` da tabela acima são o modo *client credentials*, que só
funciona quando a app e a loja são da mesma organização Shopify — é o caso da
Tripat3s. Uma loja nova, de um lojista que liga a Shopify dele, usa o modo
*control plane*: o `.env` leva `AGENT_TOKEN` e `AGENTE_URL` (que o
provisionador escreve) em vez do client id e do secret, e o runtime pede o
access token a `GET {AGENTE_URL}/v1/credenciais`, só em memória. A regra é uma
só, pelo que o `.env` tem: com `SHOPIFY_CLIENT_SECRET`, client credentials, e o
`.env` não leva `AGENT_TOKEN` nem `AGENTE_URL`; sem ele, control plane, e
`AGENT_TOKEN` e `AGENTE_URL` válidos são obrigatórios. Os dois juntos páram o
arranque. O `SHOPIFY_STORE` é obrigatório nos dois modos. No modo control plane
o token é reutilizado até 2 minutos antes de expirar, e um control plane
indisponível faz a consulta à Shopify falhar com `credencial_indisponivel`
(tratada como uma Shopify em baixo).

## 4 · A voz da loja

`prompt/voz.md` é como esta loja escreve: a estrutura do email, a saudação e o
fecho, o que nunca se escreve. O que vem na pasta de exemplo é uma voz neutra
que funciona — não é a voz de nenhuma loja a sério, e é para ser substituída.

`prompt/exemplos.md` são pares email → decisão. Reescreva-os com casos reais
da loja nova: números de encomenda, produtos e prazos dela.

> [!CAUTION] Os exemplos têm chavetas duplicadas
> `{{"acao": "rascunhar", ...}}` e não `{"acao": ...}`. O ficheiro passa por um
> `.format()` e uma chaveta simples rebenta ou é comida. E há um exemplo com
> quebras de linha reais e nove com `\n` literal — não uniformize sem correr os
> testes.

> [!CAUTION] Um carácter a mais custa dinheiro, e em silêncio
> O prompt é um bloco em cache. Se mudar um byte depois de a loja estar a
> correr, a cache é invalidada e **todos** os emails passam a pagar escrita
> (2× o preço de entrada) em vez de leitura (0,1×). Não há erro nem alerta: só
> a fatura sobe. Agrupe as alterações à voz e à base num deploy só. O
> `deploy/enviar.sh` avisa quando o prompt mudou.

## 5 · O banco de ensaio

`casos.json` vem preenchido com casos genéricos que exercitam a triagem. É um
ponto de partida útil: corra-o antes de mexer, para ver o sistema a funcionar.

```bash
LOJA_DIR=lojas/a-nova-loja python eval.py --triagem    # grátis
```

Depois substitua-os por casos reais da loja. O campo `expect` é `rascunhar`,
`escalar` ou `saltar`.

> [!WARNING] Sem `--triagem` gasta créditos
> A corrida completa chama o modelo uma vez por caso. Saiba o custo antes.

## 6 · A base de conhecimento

**É aqui que está o trabalho.** A base é a única fonte que o modelo pode citar:
não inventa políticas, não procura na internet, não deduz. O que não estiver lá
não existe, e o caso escala.

Pelo caminho gerado, as secções de factos saem do `criar_loja.py --gerar`, a
partir das respostas da ficha, e o que se escreve à mão é o que exige
julgamento. À mão, comece pelo `knowledge/politicas.md.template`: o sufixo
`.template` mantém-no fora do prompt, e as respostas escrevem-se no
`politicas.md`, por cima do esqueleto.

Divida em vários `.md` quando passar de duas páginas — o carregador junta todos
os ficheiros da pasta por ordem alfabética.

**Não interrogue o lojista às cegas.** Com as credenciais do passo 3 já a
funcionar, `casos_antigos.py` lê pares pergunta-resposta reais da caixa dele
antes de a chamada acontecer, e transforma "quais são as vossas políticas?"
em "encontrei isto — ainda é assim?", que é mais rápido para os dois. O
[[guiao-de-onboarding|playbook de entrevista]] tem a ordem das perguntas, a
técnica para forçar as exceções à superfície, e as armadilhas já conhecidas
(o envio de devolução, os packs, a data de entrega vs. expedição) — comece
por ele em vez do `.template` sozinho.

Três regras que custaram a aprender:

**Uma pergunta simples não é uma regra simples.** "Quem paga o envio da
devolução?" tem duas respostas verdadeiras conforme o motivo. Duas regras que
se contradizem lidas fora de contexto têm de ficar **explicitamente ligadas uma
à outra**, cada uma a apontar para a outra.

**Uma base ambígua não produz respostas erradas. Produz escalações a mais.** O
agente é instruído a escalar na dúvida, por isso o custo da ambiguidade aparece
na fatura e na carga de trabalho, não na qualidade.

**Se não souber, deixe de fora.** Uma secção vazia faz o assistente escalar;
uma secção errada fá-lo mentir a um cliente.

Marque a proveniência de cada regra: `(Confirmado diretamente pelo lojista, <data>)`
ou `(Caso real de produção, <data>)`. Vai precisar disto para saber o que pode
mudar sem perguntar.

Quando achar que está pronta, corra o detetor de contradições:

```bash
LOJA_DIR=lojas/a-nova-loja python verificar_kb.py    # uma chamada ao modelo
```

## 7 · Correr

```bash
python -m unittest test_assistente                              # tem de estar verde
LOJA_DIR=lojas/a-nova-loja python verificar.py                  # config, credenciais, restrição da caixa (toca na rede)
LOJA_DIR=lojas/a-nova-loja python assistente.py --dry-run       # decide e não escreve nada
```

Com o `LOJA_DIR` no `.env`, não é preciso repeti-lo na linha de comandos — está
aqui só para ser explícito.

O `--dry-run` é o modo por omissão. Só sai dele quando puser `DRY_RUN=false`.

**Corra em `--dry-run` durante dias, com o lojista a ler os rascunhos**, antes
de o deixar escrever na caixa. É a única forma de descobrir o que falta na base
antes que falte a um cliente.

## 8 · Deploy

```bash
SERVIDOR=root@1.2.3.4 LOJA_DIR=lojas/a-nova-loja deploy/enviar.sh
```

Corre os testes e a triagem antes de escrever no servidor, e aborta se algum
falhar. O `LOJA_DIR` aceita mais do que uma loja, separadas por espaços — num
servidor que sirva várias, enviar todas de uma vez evita três arquivos, três
ligações e três momentos diferentes em que o servidor está a meio.

> [!IMPORTANT] Nem o servidor nem a loja têm omissão
> O script pára se faltar `SERVIDOR` ou `LOJA_DIR`. É de propósito: este
> ficheiro é copiado de loja para loja, e um endereço codificado nele seria o
> do servidor da loja anterior — um deploy distraído escrevia o código de uma
> loja por cima da de outra.

## 9 · Pôr a correr, no servidor

O código chegou; falta a loja ficar a correr. São duas coisas, por esta ordem:
o ficheiro de ambiente, que é escrito por uma pessoa, e as unidades, que são
instaladas por um comando.

### 9.1 · O ficheiro de ambiente da loja

Cada loja tem o seu, em `env/<loja>.env`. **Não é o `.env`.**

O `.env` é por pasta de instalação e não por loja: duas lojas na mesma máquina
partilhavam-no, e um ficheiro de segredos partilhado entre dois clientes não é
uma inconveniência. A separação de estado já resolvia isto do lado dos dados
(`estado/<loja>/`); do lado das credenciais faltava.

```bash
# Na máquina da agência, para ter o ponto de partida com os identificadores
# já preenchidos:
python criar_loja.py --env --loja a-nova-loja

# No servidor, colar num ficheiro só desta loja e fechá-lo a quem passa:
sudo -u assistente nano /opt/assistente/env/a-nova-loja.env
sudo chmod 600 /opt/assistente/env/a-nova-loja.env
```

As unidades passam `ENV_FILE=/opt/assistente/env/%i.env`. Com essa variável
definida, **o `.env` da pasta deixa de ser lido** — não se juntam os dois, de
propósito: se juntassem, uma variável em falta no ficheiro de uma loja era
silenciosamente preenchida pelo valor de outra, e a `SHOPIFY_STORE` de um
cliente respondia pela do outro. Um `ENV_FILE` que aponte para um ficheiro que
não existe pára o arranque, em vez de cair no partilhado.

#### O crédito de IA (`CREDITO_IA`, BR-02)

Uma loja da beta só gasta IA com crédito. O modo liga-se **só** com
`CREDITO_IA=ativo` no env da loja, exatamente. Sem a chave, o sincronizador faz
o que sempre fez (é o caso da Tripat3s: fica fora e como está). Qualquer outro
valor (vazio, `1`, `sim`, `ATIVO`), ou `CREDITO_IA` junto de
`SHOPIFY_CLIENT_SECRET`, é configuração inválida: o sincronizador sai com 2,
sem pedidos, e a causa nomeia a regra sem o valor.

No modo ativo, a `assistente.db` ganha (migração aditiva, em `abrir_db()`) a
tabela `lease_local` — a **cópia** da lease emitida pelo control plane, com o
que foi gasto e o que está em voo — e a coluna `consumo.reserva_id`, que liga
cada chamada à lease (`lease_seq`) que a reservou; `NULL` nas linhas antigas e
nas das ferramentas. A cópia nunca é a autoridade e reconstrói-se: o que se
reporta calcula-se pelas linhas de `consumo` com esse `reserva_id`. O dinheiro
é sempre em micros inteiros (`nucleo/credito.py`), arredondado por excesso.

Em cada invocação, depois de tudo o resto, o sincronizador reporta a lease
local se já é devida (`POST /v1/utilizacao`: expirou, está esgotada ou pede
renovação) e pede uma nova (`GET /v1/lease`) se não há nenhuma viva — no máximo
um de cada, sem laços. `404`/`409` no reporte fecham a lease como «não
reportável» (o consumo fica) e não se repetem; rede e `5xx` reenviam o mesmo
reporte na invocação seguinte. O bloqueio das chamadas de IA quando não há
orçamento vive na passagem (BR-03c), descrito a seguir.

#### O crédito de IA na passagem (BR-03c)

Com `CREDITO_IA=ativo` (`Config.credito_ia`, decidido pela **mesma** regra do
sincronizador, `credito.modo_credito`), a passagem — o único gasto autónomo de
IA por email — não faz nenhuma chamada ao modelo sem uma reserva local que a
cubra. Um `CREDITO_IA` ambíguo, ou junto de `SHOPIFY_CLIENT_SECRET`, pára o
arranque de **qualquer** ferramenta que carregue a configuração, com a regra na
mensagem e nunca o valor. Sem o modo, a passagem, o `decidir()` e o registo de
consumo são exatamente os de antes (também na Tripat3s).

O fluxo, por email que chega ao modelo:

1. **Estimar** o teto: `tokens_entrada_maximos` conta um token por byte UTF-8
   de tudo o que vai no pedido (prompt de sistema, email, fio, encomendas,
   compromissos, esquema), mais uma margem fixa (4096) e 10 000 por imagem;
   `MAX_TOKENS` de saída; `custo_maximo_micros`. A estimativa nunca subestima: o
   teto fica tipicamente ~3x acima do custo real e a diferença volta à lease.
   Uma base de conhecimento muito grande aproxima o teto de 0,6 USD; um teto
   acima de qualquer lease possível retém tudo (ver abaixo).
2. **Reservar** (`credito.reservar`, atómico). Só com uma `Reserva` há chamada, e
   uma só: a reserva cobre exatamente uma.
3. **Liquidar** com o custo real (`custo_real_micros` do `uso`): a reserva
   fecha-se e a linha de `consumo` (`ferramenta=email.decisao`, `origem=email`,
   `reserva_id=lease_seq`) grava-se **na mesma transação** — ou ficam as duas
   coisas ou nenhuma. A folga volta à lease; um custo real acima do teto fica
   registado e fecha o orçamento. A linha `email.decisao` não conta em
   `consumo_de_email` (o custo da decisão já está em `processados`).
4. **Falhas.** A chamada nem saiu, ou o fornecedor a recusou: `libertar`. Saiu e o
   `uso` é conhecido (resposta ilegível, ou uma falha depois de a chamada
   devolver): liquida-se pelo real (`email.resposta-ilegivel`,
   `email.falha-paga`). `TimeoutError` dentro da chamada, ou um adaptador que não
   reportou tokens: liquida-se pelo **teto** (`email.sem-uso`) — nunca se
   subestima.
5. **Órfãs.** Uma reserva em voo há mais de 10 minutos (`IDADE_RESERVA_ORFA`,
   menor do que a margem de 15 min do reporte) é de um processo que morreu: a
   passagem seguinte fecha-a **pelo teto** (`email.reserva-orfa`). Diverge do
   texto da §3.19 («libertadas»): libertar uma reserva cuja chamada pode ter
   saído subestimava o gasto. Com a loja pausada a recuperação não corre.

**Sem orçamento** (sem lease, lease expirada, sem orçamento, par não tarifável,
base indisponível): zero chamadas, e o email **não se perde nem recebe uma
resposta inventada**. O resultado é `sem-orcamento`: sem linha em `processados`,
sem rascunho, sem marca, e o `cursor_seguro()` recua como numa falha — a passagem
seguinte, com lease nova (o sincronizador renova-a), processa-o uma só vez. O
motivo (um código, nunca um valor) vai no log (`credito-retido`). Não é uma
falha do modelo: não conta para o alerta de «tudo falhou». Fica visível: o estado
do batimento passa a `usage_budget_exhausted` (a saúde do `situacao` fica
`degradada`) e a meta guarda `credito-retidas`, `credito-retidas-seguidas`,
`credito-ultimo-motivo` e `credito-retido-em`; uma passagem com reserva e sem
retidas repõe os contadores. `dry_run` e `REGIME` não mudam nada: continua a
gastar crédito.

**Dívida explícita — o que este bloqueio NÃO cobre.** Só a passagem está sob
reserva. As restantes operações chamam o modelo sem reserva, correm por
operador (ou por timer) e gravam em `consumo` com `reserva_id` NULL: o gasto
delas **não** é reportado à lease. «Billable por defeito» não está aplicado a
elas.

| Operação | Chama o modelo | Ferramenta em `consumo` | Corre |
|---|---|---|---|
| `aquecer.py` | sim, uma chamada de cache | `aquecer` | **timer `assistente-aquecer` (20 em 20 min), sem operador** |
| `aprender.py --perguntar 3 --enviar` | sim (`classificar` e `perguntar`) | `aprender.classificar`, `aprender.perguntar` | **timer `assistente-perguntas` (diário, 19:00), sem operador** |
| `eval.py` | sim | `eval` | operador |
| `reprocessar.py` | sim | `reprocessar` | operador |
| `medir_deriva.py` (modo que regenera) | sim | `medir_deriva` | operador (o `--fechar-ciclo` do timer `assistente-ciclo` não chama o modelo) |
| `verificar.py`, `verificar_kb.py` | sim | `verificar`, `verificar_kb` | operador |
| `criar_loja.py` (descoberta) | sim | `descoberta.extrair` | operador |

**Atenção:** os dois timers a negrito gastam IA sozinhos numa loja com o modo
ativo, sem reserva e sem reporte à lease. Antes de ligar o crédito numa loja
real há que decidir se se desativam, se passam por reserva ou se o gasto é
aceite.

**Regra de ativação:** `CREDITO_IA` só se ativa em lojas reais **depois** desta
validação completa (review independente e smoke). Esta alteração não o ativa em
nenhum env.

### 9.2 · As unidades

```bash
sudo deploy/instalar-loja.sh a-nova-loja --simular   # diz o que faria
sudo deploy/instalar-loja.sh a-nova-loja
```

Confirma que a loja e o ficheiro de ambiente chegaram, instala as unidades
modelo, ativa os cinco temporizadores desta loja e corre a verificação com o
utilizador e o ambiente do serviço.

São **unidades modelo** (`assistente@.service`), uma instância por loja. O `%i`
é o nome da loja, e dele derivam o `LOJA_DIR`, o `ENV_FILE`, a pasta de estado,
o nome no journal e o alerta. Não há ficheiros para renomear nem `Unit=` para
acertar.

| Temporizador | Cadência | O que faz |
|---|---|---|
| `assistente@<loja>` | 2 em 2 min | A passagem: lê a caixa, decide, escreve rascunhos |
| `assistente-aquecer@<loja>` | 20 em 20 min | Mantém a cache do prompt quente |
| `assistente-ciclo@<loja>` | 9h30 e 18h30 | Verifica o destino dos rascunhos. Não chama o modelo |
| `assistente-manutencao@<loja>` | 4h30 | Cópia de segurança e purga do texto livre |
| `assistente-perguntas@<loja>` | 19h | Manda ao lojista até três perguntas sobre o que ele editou |

`assistente-alerta@<loja>` não tem temporizador: é o `OnFailure=` da passagem
que o invoca, e o nome da loja vai no alerta.

```bash
systemctl list-timers 'assistente*@a-nova-loja*'
journalctl -u assistente@a-nova-loja -f
sudo systemctl disable --now assistente@a-nova-loja.timer   # parar só esta
```

> [!WARNING] O timer das perguntas precisa do webhook
> A unidade corre `aprender.py --perguntar 3 --enviar`, e o `--enviar` sem
> `PERGUNTAS_WEBHOOK_URL` no ficheiro de ambiente **desta loja** sai com erro
> todas as noites. Uma unidade cronicamente falhada é o que treina uma equipa a
> ignorar `systemctl --failed`. Enquanto não houver canal decidido, desative-a:
> `sudo systemctl disable --now assistente-perguntas@a-nova-loja.timer`.

> [!NOTE] As unidades antigas continuam a existir
> `assistente.service` e as irmãs sem `@` ficam em `deploy/` para as
> instalações que já correm com elas. Uma instalação nova usa as modelo. Migrar
> uma antiga é desativar as antigas **antes** de ativar as novas — as duas ao
> mesmo tempo dão duas passagens em paralelo sobre a mesma base.

## 10 · O primeiro dia

```bash
# Como está:
sudo -u assistente env LOJA_DIR=lojas/a-nova-loja   ENV_FILE=/opt/assistente/env/a-nova-loja.env   /opt/assistente/.venv/bin/python situacao.py
```

E, na máquina da agência, acrescentar a loja ao `frota.toml` — a partir daí ela
aparece no `python frota.py` ao lado das outras, e uma paragem passa a ser
visível sem ninguém entrar no servidor.

**Fica em `DRY_RUN=true` durante dias, com o lojista a ler os rascunhos.** É a
única forma de descobrir o que falta na base antes que falte a um cliente.

---

---

## Renomear uma loja

O estado está amarrado ao **nome da pasta**: `lojas/x` escreve em `estado/x`.
Renomear a pasta da loja **não move o estado**, e nada o faz sozinho.

O que acontece se se esquecer disso: o assistente arranca com um estado
vazio, e um estado vazio significa "primeira passagem". Ele grava o instante
atual como cursor e não fala sequer com o Graph. **Os emails que chegaram
entre a última passagem e a renomeação nunca chegam a ser vistos** — não são
reprocessados, são saltados. Perde também o histórico de decisões, de que
vivem o `metricas.py`, o `aprender.py` e o registo de compromissos.

O procedimento, por ordem:

```bash
# 1. Parar o serviço (ou desativar a tarefa agendada). Sem isto, uma passagem
#    a meio da mudança escreve num sítio e lê noutro.
sudo systemctl stop assistente.timer assistente-aquecer.timer \
                    assistente-perguntas.timer assistente.service

# 2. Mover as duas pastas, a de configuração e a de estado.
mv lojas/nome-antigo  lojas/nome-novo
mv estado/nome-antigo estado/nome-novo

# 3. Corrigir a marca de dono. Sem isto o assistente pára a dizer que a pasta
#    de estado é de outra loja -- que é exatamente o que deve fazer.
echo lojas/nome-novo > estado/nome-novo/loja.txt

# 4. Apontar o .env à pasta nova.
#    LOJA_DIR=lojas/nome-novo

# 5. Confirmar antes de retomar.
python -m unittest test_assistente
LOJA_DIR=lojas/nome-novo python verificar.py

sudo systemctl start assistente.timer assistente-aquecer.timer \
                     assistente-perguntas.timer
```

O passo 3 pode ser feito apagando o `loja.txt`, que é recriado — mas escrever
o nome novo é preferível: apagar a marca também apaga a proteção, e se se
enganar no passo 2 fica sem nada a assinalá-lo.

> [!WARNING] Não renomeie a pasta da loja para "arquivar" uma loja
> Se quiser parar uma loja, pare o serviço e guarde as duas pastas como
> estão. Renomear só a de configuração deixa o estado órfão em
> `estado/nome-antigo/`, e ninguém o assinala.

---

## O que NÃO precisa de fazer

- Alterar nada em `nucleo/`, `correio/`, `comercio/` ou `passagem.py`.
- Escrever código, se os formulários web da loja nova forem de um dos dois
  formatos já suportados. Se for um terceiro, são ~20 linhas em
  `nucleo/triagem.py` — e é deliberado que seja código e não configuração:
  duas formas não chegam para inventar uma linguagem de configuração.

## Se alguma coisa correr mal

| Sintoma | Causa provável |
|---|---|
| `Falta LOJA_DIR no .env` | É isso mesmo. Não há loja por omissão; a mensagem lista as que existem |
| `A pasta de estado ... é da loja X, não da Y` | Duas lojas com o mesmo nome de pasta final. Dê nomes diferentes |
| `Não encontrei o .../loja.toml` | O `LOJA_DIR` aponta para uma pasta que não é uma loja |
| `Base de conhecimento vazia` | A `knowledge/` não tem ficheiros `.md`, ou têm outra extensão |
| `ModuleNotFoundError: msal` | Falta o passo 0 |
| `ENV_FILE aponta para ... que não existe` | O caminho no `Environment=` da unidade não bate certo com o ficheiro em `env/`. Não se cai no `.env` de propósito |
| `... é um dublê de ensaio` | O `.env` tem `FORNECEDOR=falso` (ou `PLATAFORMA=falsa`, ou `FORNECEDOR_IA=falso`) com `DRY_RUN=false`. São os adaptadores da loja de prova |
| Tudo escala | A base está vazia ou ambígua. É o comportamento correto |
| O prompt custa muito mais do que o esperado | A cache está a ser reescrita. Ver `docs/case-study/tripat3s/06-engineering/cost-optimization.md` |

## Related

- [[README|O template — arquitetura]]
- [[admissao-de-uma-loja|Admissão de uma loja]] — a cadeia inteira, e o ponto de partida
- [[guiao-de-onboarding|Guião de onboarding de uma loja nova]] — o playbook da chamada
- [[como-acrescentar-um-fornecedor|Como acrescentar um fornecedor de correio]]
- [[como-acrescentar-uma-plataforma-de-comercio|Como acrescentar uma plataforma de comércio]]
