# Mail Reply Assistant

Sistema reutilizável de automação de respostas de email para lojas online. Lê
a caixa de apoio ao cliente, decide o que fazer com cada email novo e deixa um
rascunho encadeado na pasta Rascunhos, para uma pessoa rever e enviar.

**Nunca envia nada.** A aplicação não tem sequer permissão para isso.

Um processo serve uma loja. O mesmo repositório e o mesmo servidor podem
correr várias: a configuração de cada loja vive em `lojas/<nome>/`, o estado
dela em `estado/<nome>/`, e nenhuma das duas coisas é partilhada.

> [!IMPORTANT] Isto é o template, não uma instalação
> Este repositório é a base reutilizável, e é a partir dele que se monta cada
> instalação nova. Não traz nenhuma loja a sério: a `lojas/exemplo/` é um
> esqueleto genérico, e é dela que se copia.
>
> **Para pôr isto a funcionar numa loja nova, comece por
> [`docs/template/como-acrescentar-uma-loja.md`](docs/template/como-acrescentar-uma-loja.md).**
> Não é preciso alterar código nenhum, e há um teste que falha se alguma vez
> for.
>
> | Quero... | Ler |
> |---|---|
> | perceber como está organizado | [`docs/template/README.md`](docs/template/README.md) |
> | admitir um cliente novo, do formulário à geração | [`docs/template/admissao-de-uma-loja.md`](docs/template/admissao-de-uma-loja.md) |
> | acrescentar uma loja à mão | [`docs/template/como-acrescentar-uma-loja.md`](docs/template/como-acrescentar-uma-loja.md) |
> | usar Gmail ou IMAP em vez do Outlook | [`docs/template/como-acrescentar-um-fornecedor.md`](docs/template/como-acrescentar-um-fornecedor.md) |
> | usar WooCommerce em vez da Shopify | [`docs/template/como-acrescentar-uma-plataforma-de-comercio.md`](docs/template/como-acrescentar-uma-plataforma-de-comercio.md) |
>
> O resto deste ficheiro é o manual de referência do sistema: o que faz, como
> se instala, e que variáveis existem. Os exemplos usam domínios fictícios.
> Os números e as medições concretas que aqui aparecem vêm da primeira
> instalação e estão documentados em
> [`docs/case-study/tripat3s/`](docs/case-study/tripat3s/README.md).
>
> Os ficheiros de uma loja vivem em `lojas/<nome>/`, e a variável `LOJA_DIR`
> diz qual é. Não há loja por omissão: sem essa variável o assistente não
> arranca.

```
2026-08-06T14:02:12Z | rascunho | loja=a-sua-loja email=<CAF8x@mail.gmail.com> draft=AAMkAGI3...
2026-08-06T14:02:14Z | escalado | loja=a-sua-loja email=<CAF9y@mail.gmail.com> motivo=pede ação sobre encomenda concreta
2026-08-06T14:02:15Z | passagem | loja=a-sua-loja vistos=14 dry_run=False saltado=11 rascunhado=2 escalado=1
```

Sem base de dados servida, sem filas, sem interface, sem permissão de envio.
Quatro dependências de runtime e nenhuma de desenvolvimento.

---

## Uma loja, ou várias

Cada loja é uma pasta de configuração e uma pasta de estado, e a variável
`LOJA_DIR` diz qual é a loja desta instalação. Tudo o resto deriva daí.

```
lojas/<nome>/     CONFIGURAÇÃO — versionada
  loja.toml       nome, assinatura, saudação, categorias do Outlook, prazos
  knowledge/      a única fonte que o modelo pode citar
  prompt/         a voz da loja e os exemplos de decisão
  blocklist.txt   domínios a descartar, específicos desta loja
  casos.json      o banco de ensaio desta loja

estado/<nome>/    ESTADO — nunca versionado
  assistente.db   cursor da caixa e registo de decisões
  backups/        cópias da base
  logs/           no Windows; no Linux vai para o journal do systemd

.env              segredos e ambiente da instalação — nunca versionado
env/<nome>.env    o mesmo, mas por loja: é o que permite várias no mesmo
                  servidor sem partilharem credenciais. Nunca versionado
```

O que isto garante:

- **Cada loja tem a sua configuração.** O que a loja é e diz vive no
  `loja.toml`, que é igual em todas as máquinas dessa loja.
- **Cada loja tem o seu estado.** A base de dados deriva do `LOJA_DIR`; não há
  nome de ficheiro para escolher, e por isso não há forma de o escolher mal.
- **Várias lojas podem coexistir** no mesmo repositório e no mesmo servidor,
  sem partilhar cursor, decisões ou correspondência. Se duas lojas acabarem
  com o mesmo nome de pasta, o assistente pára no arranque em vez de as deixar
  misturar estado.
- **Os segredos ficam fora do Git.** Chaves e credenciais vivem só no `.env`
  (ou no `env/<loja>.env`), ignorados tal como `estado/`, qualquer `*.db` e os
  logs.
- **Cada loja pode ter os seus segredos.** Com `ENV_FILE` definido, o `.env` da
  pasta deixa de ser lido — é o que impede duas lojas na mesma máquina de
  partilharem um ficheiro de credenciais.
- **Não há loja por omissão.** Sem `LOJA_DIR` o assistente não arranca — uma
  omissão codificada seria a loja da instalação anterior.

Para criar uma loja nova, o guia é
[`docs/template/como-acrescentar-uma-loja.md`](docs/template/como-acrescentar-uma-loja.md).
Não é preciso alterar código nenhum, e há um teste que falha se alguma vez for.

---

## Como funciona

```
timer (2 min)
  ├─ Graph: mensagens recebidas depois do cursor
  ├─ SQLite: já processei este internetMessageId? → sim, salta
  ├─ Triagem determinística: robôs, newsletters, domínio próprio → salta
  ├─ Graph: mensagens anteriores do mesmo fio, marcadas LOJA ou CLIENTE
  ├─ Shopify: resolve a encomenda por níveis de certeza, e só a revela quando
  │  a identidade está provada (client credentials grant, scope read_orders)
  ├─ Claude: 1 chamada → {"acao": "rascunhar"|"escalar"|"saltar", ...}
  └─ "rascunhar" → Graph createReply · "escalar" → categoria para humano
```

A Shopify só responde a perguntas de leitura (estado do pagamento, se foi
expedida, código de rastreio). Pedidos para cancelar, alterar ou reembolsar
continuam sempre a escalar — a app só tem `read_orders`, nunca escrita.

### Como se decide que a encomenda é mesmo daquela pessoa

Um número de encomenda não é segredo: aparece em emails reencaminhados, em
capturas de ecrã, na etiqueta da caixa. Revelar o estado de uma encomenda a
quem cita um número é expor dados de um cliente a outro. Por isso a procura tem
níveis, decididos em código e não pelo modelo:

| Nível | Situação | Confiança | Revela? |
|---|---|---|---|
| 1 | Número, e o email da compra é o do remetente | `exata` | Sim |
| 2 | Número, outro email, mas o nome completo, o telefone ou o código postal batem certo | `alta` | Sim |
| 3 | Sem número, e o email do remetente tem exatamente uma encomenda | `alta` | Sim |
| 4 | Só o número, sem mais nada que ligue as duas pontas | `media` | **Não** |
| 5 | Vários candidatos possíveis | `nenhuma` | **Não** |

O nível 4 é o que separa isto de um sistema descuidado: há uma encomenda
plausível, e mesmo assim não se diz nada. O modelo é informado de que ela
existe, para escalar com a categoria certa, mas não recebe um único dado dela.

O nível 3 é capacidade nova: antes, um cliente que escrevesse do email da
compra sem citar o número nunca era encontrado, apesar de ser o caso mais fácil
de todos.

O contexto do fio existe porque muitas respostas de cliente são curtas — "e
quando envia?", "por mim tudo bem", "enviei já" — e sozinhas não querem dizer
nada. Serve também de travão: o que a loja já prometeu no fio é um compromisso
assumido, e o rascunho parte daí em vez de o contradizer.

Uma passagem e sai. Não há ciclo interno nem processo permanente: um arranque
limpo de dois em dois minutos é mais robusto do que um processo que tem de
sobreviver a semanas, e o estado vive no SQLite.

O rascunho é criado com `POST /messages/{id}/createReply`, o que significa que é
**uma resposta a sério**: destinatário preenchido, assunto `RE:`, cabeçalhos
`In-Reply-To`/`References` e conversa agrupada. A equipa abre os Rascunhos, revê
e carrega em Enviar.

```
assistente.py        fachada: reexporta nucleo/, correio/, comercio/, ia/ e passagem.py num só import
criar_loja.py        admissão: formulários, ficha, lacunas e geração da loja
aquecer.py           mantém a cache do prompt quente; corre de 20 em 20 minutos
aprender.py          o que aprender com as edições do lojista, e as perguntas a fazer-lhe
verificar.py         verificação prévia, para o dia da instalação
verificar_kb.py      procura contradições na base de conhecimento, antes do commit
manutencao.py        cópia de segurança da base e purga do texto livre antigo
exportar.py          exporta emails reais anonimizados + conta a distribuição
reprocessar.py       repassa decisões antigas pelo código de hoje, sem escrever
medir_deriva.py      compara rascunhos regenerados com o que o lojista respondeu
lacunas.py           a fila de lacunas de conhecimento e o peso de cada causa
casos_antigos.py     pares pergunta-resposta do histórico, sem passar pelo modelo
metricas.py          taxa de escalação, categorias, custo e taxa de "Urgente"
test_assistente.py   testes, biblioteca padrão, sem rede
eval.py              banco de ensaio: mede o que o assistente decide
admissao/            a tabela de campos da admissão, a validação e os moldes
lojas/exemplo/       o esqueleto de uma loja, de onde se copia
lojas/<nome>/        uma loja: loja.toml, knowledge/, prompt/, blocklist, casos
estado/<nome>/       o estado dessa loja: base de dados, cópias, logs. Fora do git
deploy/              agendamento: Windows (testes) e systemd (produção)
docs/template/       como isto está organizado e como se acrescenta uma loja
docs/case-study/     a auditoria da primeira instalação, congelada
```

---

## Três ações, não duas

| Ação | Quando | O que acontece |
|---|---|---|
| `rascunhar` | É um cliente e a resposta está na base de conhecimento | Rascunho em Rascunhos, categoria `IA-Rascunhado` |
| `escalar` | É um cliente mas não sabemos responder, ou o pedido exige dados da conta dele, ou é sensível | Categoria `Precisa de humano`, sem rascunho |
| `saltar` | Não é correspondência de cliente | Nada, só fica registado |

"Saltar" e "escalar" são coisas diferentes e é importante que não se misturem. O
primeiro não precisa de ninguém, nunca; o segundo precisa de alguém hoje. E o
volume de escalações é a única métrica que diz se a base de conhecimento está a
chegar — se colapsasse em "saltar", perdia-se o sinal que diz o que acrescentar
ao `knowledge/`.

---

## Instalação

```bash
git clone <url>
cd mail-reply-assistant
python -m venv .venv && .venv\Scripts\activate      # Linux: . .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                              # Linux: cp .env.example .env
```

Requer Python 3.12 ou superior.

---

## Registo da aplicação no Microsoft Entra

1. **Entra admin center → App registrations → New registration.** Nome à escolha,
   inquilino único, sem redirect URI.
2. Guardar **Application (client) ID** e **Directory (tenant) ID**.
3. **Certificates & secrets → New client secret.** Copiar o valor imediatamente;
   deixa de ser visível.
4. **API permissions → Microsoft Graph → Application permissions → `Mail.ReadWrite`
   → Grant admin consent.**

Nunca `Mail.Send`. O pior caso possível deste projeto tem de ser "um rascunho mau
que alguém apaga", nunca "um email errado enviado a um cliente". Isso não depende
do prompt, nem do modelo, nem da atenção de quem revê às três da manhã — depende
de uma permissão que não existe.

### Restringir o acesso a uma única caixa — passo obrigatório

`Mail.ReadWrite` como permissão de aplicação dá acesso a **todas** as caixas do
inquilino. Sem o passo seguinte, ficas com a chave do correio inteiro da empresa.

```powershell
New-ApplicationAccessPolicy -AppId <client-id> -PolicyScopeGroupId apoio@a-sua-loja.pt -AccessRight RestrictAccess -Description "Assistente de rascunhos"
```

```powershell
Test-ApplicationAccessPolicy -Identity apoio@a-sua-loja.pt -AppId <client-id>
```

Uma segunda verificação, com outra caixa qualquer, deve devolver `Denied`. É o
passo mais importante do projeto e o mais fácil de esquecer.

O `verificar.py` prova o mesmo a partir do lado da aplicação, que é o que
interessa: tenta ler outra caixa e **reprova se conseguir**.

```bash
python verificar.py --outra-caixa outra-caixa@a-sua-loja.pt
```

O endereço tem de ser de uma caixa que exista mesmo no inquilino. Uma que não
exista devolve 404 e não prova nada — o script diz isso em vez de dar a
verificação por boa.

### Se o Microsoft 365 foi comprado através de um revendedor

Um inquilino cujo domínio interno seja do tipo `NETORGFT…….onmicrosoft.com` foi
provisionado através da GoDaddy — foi o caso da primeira instalação. O acesso ao Entra admin
center pode estar limitado consoante o plano, e o registo de aplicações pode
exigir um pedido ao suporte do revendedor.

Confirmar **antes** de agendar a instalação: entrar em `entra.microsoft.com` com a
conta de administrador e verificar se se chega a *App registrations → New
registration*. Se não se chegar, o bloqueio é comercial e não técnico.

### Autenticação de email — verificar antes de ligar

Este projeto produz respostas que a equipa envia a partir da caixa. Se o domínio
não autenticar, essas respostas vão para o spam e o trabalho todo não serve de
nada.

```bash
nslookup -type=txt a-sua-loja.pt                        # SPF
nslookup -type=cname selector1._domainkey.a-sua-loja.pt # DKIM
```

- O **SPF** tem de incluir `include:spf.protection.outlook.com`. Um domínio cujo
  MX aponta para `mail.protection.outlook.com` mas cujo SPF não inclui a
  Microsoft falha a autenticação em todo o correio que envia — e com `-all` no
  fim, falha de forma dura.
- O **DKIM** tem de estar ativado no portal Microsoft Defender, em *Email &
  collaboration → Policies → Email authentication settings*.

Desde 2024 o Gmail exige que pelo menos um dos dois passe, e a maioria dos
clientes de uma loja online usa Gmail.

---

## Configuração

| Variável | Omissão | Função |
|---|---|---|
| `ENV_FILE` | `.env` da pasta | Ficheiro de segredos desta loja. Definido, o `.env` da pasta deixa de ser lido; um caminho que não exista pára o arranque |
| `LOJA_DIR` | — | **Obrigatória.** A pasta da loja, ex.: `lojas/a-sua-loja`. Sem omissão |
| `ANTHROPIC_API_KEY` | — | Chave da API |
| `FORNECEDOR` | `outlook` | Adaptador de correio. Um nome desconhecido pára o arranque |
| `GRAPH_TENANT_ID` | — | Directory (tenant) ID. Obrigatória só com `FORNECEDOR=outlook` |
| `GRAPH_CLIENT_ID` | — | Application (client) ID. Idem |
| `GRAPH_CLIENT_SECRET` | — | Client secret. Idem |
| `SHOPIFY_STORE` | — | Domínio `*.myshopify.com` da loja |
| `SHOPIFY_CLIENT_ID` | — | Client ID da app privada (Dev Dashboard). Obrigatória só no modo client credentials (ver abaixo) |
| `SHOPIFY_CLIENT_SECRET` | — | Client secret da app privada. Obrigatória só no modo client credentials: é ele que escolhe esse modo |
| `AGENT_TOKEN` | — | Token de agente desta loja. Modo control plane: com `AGENTE_URL`, é com ele que o runtime pede o token Shopify a `GET /v1/credenciais`; o token Shopify fica só em memória |
| `AGENTE_URL` | — | Origem HTTPS do plano de agente (`https://agente.<dominio>`). Modo control plane, junto com `AGENT_TOKEN` |
| `MAILBOX` | — | Caixa a vigiar |
| `MODELO` | `claude-sonnet-5` | Modelo da chamada única |
| `KNOWLEDGE_DIR` | `<LOJA_DIR>/knowledge` | Pasta de documentos `.md`. Sobreposição excecional |
| `PROMPT_DIR` | `<LOJA_DIR>/prompt` | Voz e exemplos. Sobreposição excecional |
| `LOJA_FILE` | `<LOJA_DIR>/loja.toml` | Sobreposição excecional |
| `BLOCKLIST_FILE` | `<LOJA_DIR>/blocklist.txt` | Domínios bloqueados |
| `DB_FILE` | `estado/<loja>/assistente.db` | Cursor e registo de decisões. Deriva do `LOJA_DIR`; sobrepor só em casos excecionais |
| `MAX_BODY_CHARS` | `4000` | Corte do corpo enviado ao modelo |
| `THREAD_MESSAGES` | `8` | Mensagens anteriores do fio dadas ao modelo |
| `THREAD_CHARS` | `800` | Corte de cada mensagem do fio (depois de tirada a citação) |
| `ENABLE_ORDER_IDENTITY_RESOLUTION` | `true` | Resolução da encomenda por níveis de certeza |
| `ENABLE_PRE_DRAFTS` | `true` | Preparar o caso quando escala um pedido acionável |
| `ENABLE_COMMITMENT_REGISTRY` | `true` | Registar e lembrar promessas feitas ao cliente |
| `ENABLE_PARTIAL_ANSWERS` | `true` | Responder à parte coberta de um email com vários assuntos |
| `DRY_RUN` | `true` | `true` não escreve nada na caixa |
| `ALERTA_WEBHOOK_URL` | vazio | Para onde vão os alertas de falha (Discord, ntfy, …). Canal opcional |
| `PERGUNTAS_WEBHOOK_URL` | vazio | Para onde vão as perguntas diárias ao lojista. Canal opcional |
| `COMPANY_NAME` | `[loja] nome` do `loja.toml` | Aparece no prompt |
| `SIGNATURE` | `[loja] assinatura` do `loja.toml` | Assinatura do rascunho |
| `DRAFTED_CATEGORY` | `IA-Rascunhado` | Categoria aplicada ao original |
| `ESCALATED_CATEGORY` | `Precisa de humano` | Categoria de escalação |
| `DRAFT_PREFIX` | aviso de revisão | Linha no topo de cada rascunho |

**Como o runtime obtém o token da Shopify.** Dois modos, escolhidos pelo que o
`ENV_FILE` da loja tem — não há variável de modo. Com `SHOPIFY_CLIENT_SECRET`
(e `SHOPIFY_CLIENT_ID`) usa client credentials, só possível quando a app é da
mesma organização da loja (a Tripat3s), e o env não leva `AGENT_TOKEN` nem
`AGENTE_URL`. Sem `SHOPIFY_CLIENT_SECRET`, usa o control plane e exige
`AGENT_TOKEN` e `AGENTE_URL` válidos (o `SHOPIFY_STORE` continua obrigatório). Os
dois juntos são ambíguos: o arranque é recusado, com uma mensagem que nomeia a
regra e nunca um valor. No modo control plane o token é reutilizado até 2
minutos antes de expirar; se o control plane não o entrega, a consulta à Shopify
falha com `credencial_indisponivel` e a passagem trata-o como uma Shopify em
baixo (escala sem dados). Ver `comercio/shopify.py`.

---

## Base de conhecimento

O assistente **só** pode afirmar o que estiver em `knowledge/`. Os ficheiros são
markdown que a equipa da loja edita sem tocar em código — é o único ponto de
manutenção que lhes entregas.

Regra: se não souberes, deixa de fora. Uma secção em falta faz o assistente
escalar; uma secção errada faz o assistente mentir a um cliente.

Onde as páginas do site se contradizem — prazo de reembolso, custo de portes, o
banner de 30 dias contra a política de 14 — o facto **não está** na base de
conhecimento, de propósito. O assistente escala em vez de escolher uma versão.
Cada contradição que a loja resolver é uma pergunta que ele passa a responder
sozinho.

---

## Primeira execução

0. `python verificar.py --outra-caixa <outra caixa real>` — tem de passar tudo
   antes de se ligar seja o que for.
1. `DRY_RUN=true` no `.env` (é o valor por omissão).
2. `python assistente.py` — corre uma passagem e sai.
3. Ler o log. Cada mensagem mostra a decisão e a regra que a produziu.
4. Passar uma semana assim, ajustando `blocklist.txt` e o `knowledge/`.
5. Só então `DRY_RUN=false`.

A primeira passagem coloca o cursor no instante atual e ignora o histórico:
responder a um ano de arquivo seria caro e errado. Se precisar de recomeçar do
zero, apague o `assistente.db`.

Depois, de 2 em 2 minutos. Nunca um processo permanente — os ficheiros de
agendamento estão em `deploy/`.

### Windows — para a fase de testes

PowerShell **como administrador**, na pasta do projeto:

```powershell
.\deploy\agendar-windows.ps1
```

Regista a tarefa `assistente`, de 2 em 2 minutos, sem janela de consola
a piscar. Os logs ficam em `estado/<loja>/logs/assistente-AAAA-MM.log` — por
loja, pela mesma razão que a base de dados.

```powershell
Start-ScheduledTask -TaskName assistente        # correr já
Get-ScheduledTask   -TaskName assistente        # estado
Disable-ScheduledTask -TaskName assistente      # parar
Unregister-ScheduledTask -TaskName assistente -Confirm:$false
```

Se a máquina estiver desligada durante a noite não se perde nada: o cursor fica
onde estava e a passagem seguinte apanha tudo o que chegou entretanto.

### Linux — para produção

São **unidades modelo**: uma instância por loja, com o nome da loja no `%i`.
Instalar uma loja é um comando.

```bash
# Uma vez por servidor: o utilizador, a pasta e o venv (ver o guião).
# Por loja, depois de o deploy/enviar.sh ter levado o código lá:
sudo deploy/instalar-loja.sh a-sua-loja --simular   # diz o que faria
sudo deploy/instalar-loja.sh a-sua-loja
```

O script confirma que a loja, o ficheiro de ambiente e as unidades modelo
chegaram, corre a verificação com o utilizador e o ambiente do serviço — e só
instala e ativa os cinco temporizadores se ela passar. Não escreve segredos: o
`env/<loja>.env` é escrito por uma pessoa.

| Unidade | Cadência | O que faz | Se ficar por instalar |
|---|---|---|---|
| `assistente@<loja>.timer` | 2 em 2 min | A passagem: lê a caixa, decide, escreve rascunhos | Não há assistente nenhum |
| `assistente-aquecer@<loja>.timer` | 20 em 20 min | Mantém a cache do prompt quente | Corre na mesma, e cada passagem depois de 60 min de silêncio paga escrita de cache (2× a entrada) em vez de leitura (0,1×). Só se vê na fatura |
| `assistente-ciclo@<loja>.timer` | 9h30 e 18h30 | Verifica pelo id o que aconteceu a cada rascunho. **Não chama o modelo** | A taxa de aceitação — o número que diz se isto serve para alguma coisa — nunca chega a ser medida |
| `assistente-manutencao@<loja>.timer` | 4h30 | Cópia de segurança da base e purga do texto livre com mais de 90 dias | O cursor fica sem cópia, e a correspondência de clientes acumula-se para sempre |
| `assistente-perguntas@<loja>.timer` | 19h | Manda ao lojista até três perguntas sobre os rascunhos que ele editou | O ciclo de melhoria da base de conhecimento nunca arranca |
| `assistente-alerta@<loja>.service` | — | Avisa quando a passagem falha | O `OnFailure=` aponta para uma unidade inexistente: **uma falha deixa de avisar seja quem for** |

```bash
systemctl list-timers 'assistente*@a-sua-loja*'
journalctl -u assistente@a-sua-loja -f
sudo systemctl disable --now assistente@a-sua-loja.timer     # parar só esta loja
```

> [!IMPORTANT] Cada loja tem o seu ficheiro de ambiente
> As unidades passam `ENV_FILE=/opt/assistente/env/%i.env`, e com essa variável
> definida o `.env` da pasta deixa de ser lido. É o que impede duas lojas na
> mesma máquina de partilharem segredos — o `.env` é por pasta de instalação, e
> não por loja. Um `ENV_FILE` que não exista pára o arranque em vez de cair no
> ficheiro partilhado.

> [!NOTE] As unidades sem `@` continuam a existir
> `assistente.service` e as irmãs ficam em `deploy/` para as instalações que já
> correm com elas. Migrar uma é desativar as antigas **antes** de ativar as
> novas: as duas ao mesmo tempo dão duas passagens em paralelo sobre a mesma
> base de dados.

> [!WARNING] O timer das perguntas é ativado mesmo sem o webhook
> O `instalar-loja.sh` ativa os cinco temporizadores sempre, incluindo este —
> não verifica se há `PERGUNTAS_WEBHOOK_URL`. A unidade corre
> `aprender.py --perguntar 3 --enviar`, e o `--enviar` sem essa variável no
> ficheiro de ambiente dessa loja sai com erro todas as noites. Uma unidade
> cronicamente falhada é o que treina uma equipa a ignorar
> `systemctl --failed` — e é daí que vem o aviso de que o assistente parou.
> Desative-a à mão até haver canal decidido, e corra
> `aprender.py --perguntar 3` sozinho.

> [!IMPORTANT] O `deploy/enviar.sh` não toca nas unidades
> O envio é um `git archive` para `/opt/assistente`: o código chega, os
> ficheiros de `deploy/` chegam, mas o que está em `/etc/systemd/system/` fica
> como estava. Depois de alterar um modelo, repita o `instalar-loja.sh` (ou o
> `cp` e o `daemon-reload`) — senão continua a correr a versão antiga, sem nada
> o assinalar.

Assume o projeto em `/opt/assistente` e um utilizador `assistente`, lidos
diretamente de `deploy/assistente@.service` (`WorkingDirectory=`, `User=`,
`ExecStart=`) — não são variáveis a passar ao script. Para mudar o caminho ou
o utilizador, editam-se as unidades modelo.

O timer usa `OnUnitActiveSec`, e não `OnCalendar`, para que duas passagens nunca
se sobreponham se uma demorar mais do que o intervalo. No Windows, o equivalente
é o `MultipleInstances IgnoreNew`.

> [!WARNING] No Windows, uma loja de cada vez
> O `deploy/agendar-windows.ps1` regista uma tarefa só e lê o `LOJA_DIR` do
> `.env` da pasta. Duas lojas agendadas na mesma máquina Windows continuariam a
> partilhar esse ficheiro. É o caminho da fase de testes, e não de produção:
> em produção são as unidades do systemd acima.

Durante a primeira semana cada rascunho começa com a linha
`--- rascunho automático · rever e apagar esta linha ---`. Se ela aparecer num
email enviado a um cliente, ficas a saber no próprio dia que ninguém está a
rever. Custo: zero. Esvazia-se o `DRAFT_PREFIX` quando a revisão estiver
estabelecida.

### Ver as lojas todas

```bash
python situacao.py           # esta loja: viva, o que custou, onde vai o ciclo
python frota.py              # todas, a partir do frota.toml
python frota.py --json       # o mesmo, para outra ferramenta ler
```

O `situacao.py` corre no servidor da loja e lê só a base de dados e a
configuração — sem credenciais, sem rede, sem chamadas ao modelo. O `frota.py`
corre do lado da agência: lê o `frota.toml` (que diz que loja está em que
máquina), corre o `situacao.py` em cada uma por `ssh`, e junta as respostas.
Uma loja que não responde aparece como **inacessível**, nunca como saudável.

Não há agente nas máquinas dos clientes, nem porta aberta, nem base de dados
central: é o `ssh` que o deploy já usa. Copie o `frota.example.toml` para
`frota.toml` — que não é versionado, tal como o `.env`.

### Manutenção do registo

O `assistente.db` guarda o cursor da caixa e o corpo dos rascunhos. São duas
responsabilidades diferentes e o `manutencao.py` trata das duas:

```bash
python manutencao.py --simular    # diz o que faria, sem escrever
python manutencao.py              # cópia de segurança + purga; é o que o cron corre
```

Em produção corre sozinha, no `assistente-manutencao@<loja>.timer`, às 4h30.
Era uma linha de crontab escrita à mão por loja, e passou a unidade pela mesma
razão que as outras: uma linha de crontab não aparece no `systemctl
list-timers`, não deixa rasto no journal com o nome da loja, e não é vista por
quem instala a loja seguinte.

**A cópia de segurança** usa a API de backup do SQLite, e não um `cp`, para não
apanhar a base a meio de uma escrita — o timer corre de dois em dois minutos e
não vale a pena coordenar os dois. Guarda as últimas 14 em
`estado/<loja>/backups/`.

Perder o `assistente.db` não é perder histórico: é perder o sítio onde o
assistente ia. Uma reinstalação sem cursor começa em "agora" e **salta em
silêncio** tudo o que chegou entretanto.

**A purga** esvazia o texto livre com mais de 90 dias (assunto, corpo)
e mantém a classificação, que é o que o `metricas.py` e o `lacunas.py` leem.
Não apaga linhas nenhumas de propósito: a chave `message_id` é o que impede o
assistente de responder duas vezes ao mesmo email.

---

## Testes e avaliação

```bash
python -m unittest test_assistente          # sem rede nem credenciais; total no resultado
python eval.py --triagem                    # regras determinísticas, grátis
python eval.py --casos <LOJA_DIR>/subset.json   # um subconjunto, mais barato
python eval.py                              # todos os casos da loja, contra o modelo real
```

Os testes provam que o código faz o que foi escrito. O `eval.py` prova que o
**prompt** faz o que é preciso, e é a única forma de saber se uma alteração ao
prompt ou ao `knowledge/` melhorou ou piorou o comportamento.

Três números, com pesos diferentes:

| Número | Significado | Alvo |
|---|---|---|
| **Clientes perdidos** | Casos que deviam gerar rascunho ou escalação e foram descartados. Não deixam rasto nenhum em produção | **Zero.** Reprova a execução sozinho |
| **Recall de escalação** | Dos que deviam escalar, quantos escalaram. Baixo significa que respondeu ao que não sabia | O mais alto possível |
| **Precisão de escalação** | Dos que escalaram, quantos deviam | Secundário |

Uma falha técnica é marcada `ERRO`, fica fora da aritmética e reprova a execução.
Sem isso, uma chave expirada daria "recall 100%" — todos os casos por responder
escalam, e escalar parece correto.

Os casos que vêm no repositório são todos verdadeiros independentemente das
políticas da loja. Um caso pode trazer `dados_encomenda`, e nesse caso o ensaio
faz de conta que a consulta à Shopify devolveu aquilo — permite testar o caminho
com dados de encomenda sem depender da loja real.

### Reprocessar decisões passadas

```bash
python reprocessar.py --acao escalar            # todos os escalados
python reprocessar.py --acao escalar --detalhe  # com o corpo dos rascunhos novos
```

Responde a uma pergunta que o eval não responde: uma alteração ao prompt, à base
de conhecimento ou uma integração nova mudou alguma coisa nos **casos reais** que
já passaram por aqui? Vai buscar cada email à caixa pelo `Message-ID` e volta a
correr a passagem inteira. Nunca cria rascunhos nem marca categorias.

Duas cautelas ao ler o resultado. Mudar de decisão não é o mesmo que decidir
melhor: é preciso ler os rascunhos novos, porque um rascunho errado é pior do
que uma escalação. E o mesmo conjunto corrido duas vezes não dá o mesmo número —
já se viram 9, 11 e 6 mudanças com o mesmo código. Serve para encontrar padrões,
não para afinar contra o número.

### Escalar não é despachar

Um terço dos escalados nunca vai desaparecer: cancelar uma encomenda, decidir
uma garantia ou responder a uma disputa são decisões que a loja deve mesmo
tomar. Baixar a percentagem tem um chão. Tornar cada escalação barata para
quem decide não tem.

Por isso escalar **não é ficar calado**. Um pedido concreto sobre uma encomenda
leva sempre a resposta de retenção já escrita — o texto que o lojista pode
enviar enquanto trata do caso. Medido a 01/09/2026: **94% dos casos escalados
trazem a resposta pronta**.

O rascunho é só o email, sem nada à volta. Sem resumo, sem validação, sem
categoria — decisão explícita do lojista: nota interna dentro do rascunho é
nota interna que um dia sai para o cliente por engano.

A triagem faz-se pelas **etiquetas no Outlook**, que dizem o que há a fazer sem
ser preciso abrir nada:

```
Re: Encomenda #22241    [Precisa de humano] [Ação na encomenda] [Urgente]
Re: Encomenda #22440    [Precisa de humano] [Já prometido]
Re: Devolução           [Precisa de humano] [Decisão]
```

A etiqueta de urgência só aparece quando esperar piora o caso — ameaça de
queixa, invocação de legislação, terceira insistência, valor elevado. Nos dados
históricos isso dava cerca de dois casos por semana, e é a raridade que lhe dá
peso.

O corpo fica vazio, e não se cria rascunho, em três situações deliberadas:
falta de conhecimento, porque não há nada a preparar quando o assistente não
sabe a resposta; identidade por confirmar, porque escrever obrigaria a usar
dados de uma encomenda que pode não ser de quem escreveu; e encomenda sem
correspondência nenhuma.

> Até 01/09/2026 os casos escalados faziam uma **segunda chamada ao modelo**
> para preparar um dossiê — resumo, validações, ação recomendada e risco, além
> da resposta. Cinco desses campos nunca chegavam ao lojista: ficavam no registo
> local, e ele trabalha no Outlook. Quando confirmou que não precisava deles, a
> segunda chamada saiu e a resposta passou para o campo que já existia.
> O prompt encolheu de 34 268 para 32 331 tokens e a cache passou a ter uma
> entrada em vez de duas.

### Um assunto descoberto não deita fora o resto

Um email real raramente traz um assunto só: "onde está a encomenda, veio com
defeito e já agora fazem desconto?". Até agosto de 2026, bastava um desses
temas não estar na base de conhecimento para o email inteiro escalar — e a
resposta ao rastreio, que o assistente sabia dar, ia ao lixo com ele.

Agora o assistente escreve a parte que sabe e regista o que ficou de fora no
campo `por_responder`, numa frase para o colega. **O corpo do rascunho nunca
menciona a parte que ficou por responder**: nem a prometer, nem a recusar, nem
a dizer que alguém responde depois. Essa parte não existe para o cliente.

O que torna isto seguro é a marca dupla: um rascunho parcial leva a categoria
de rascunhado **e** a de "precisa de humano". Sem isso ficava na fila dos
rascunhos completos e alguém enviava-o a responder a meio email. Assim é o que
deve ser — meio trabalho feito para quem revê, em vez de uma folha em branco.

Se não souber responder a nada, escala como sempre. Isto não é uma licença para
responder por alto: é uma licença para não deitar fora o que já sabe.

### Propor não é comprometer

Regra relacionada, no prompt. Um caso à espera de uma ação da loja continua a
escalar — mas *perguntar* ao cliente se aceita o passo seguinte que a base de
conhecimento prescreve não é assumir essa ação:

| Pode escrever | Escala |
|---|---|
| "Aceita que lhe enviemos um novo?" | "Vamos enviar-lhe um novo na segunda." |
| "Pode enviar-nos uma fotografia?" | "Confirmamos o reembolso de 49,90 €." |

A diferença é entre uma pergunta e um compromisso com data ou valor. Sem esta
distinção, o caso mais comum da loja — defeito confirmado, e a troca sem custo
é sempre a primeira oferta — escalava sempre, apesar de a resposta estar
escrita na base de conhecimento.

### Compromissos que sobrevivem ao fio

`THREAD_MESSAGES` só dá ao modelo as últimas mensagens do fio. Uma promessa
feita há semanas — "enviamos um par novo assim que recebermos o antigo" — pode
já ter saído dessa janela quando o cliente volta a escrever. Sem registo
próprio, o assistente esqueceria a promessa e trataria o pedido como novo.

Cada decisão pode gravar um compromisso (tipo, descrição, estado, data) numa
tabela `compromissos` à parte do fio, indexada por conversa. Um compromisso
novo do mesmo tipo substitui o anterior em vez de duplicar; "concluído" ou
"cancelado" deixam de contar como pendente. A regra mais importante: **nunca
se inventa nem se estima uma data** — sem confirmação explícita da loja, o
campo fica vazio, mesmo que o modelo pudesse "adivinhar" um prazo plausível.

Quando existe um compromisso pendente para a conversa, entra no prompt como
contexto e influencia a categoria (`COMPROMISSO_ANTERIOR`): um cliente a
perguntar pelo estado de algo já prometido não é uma pergunta nova, é um
follow-up a uma decisão que a loja já tomou.

### Porque é que cada email escalou

```bash
python lacunas.py --categorias   # peso de cada causa de escalação
python lacunas.py                # lacunas de conhecimento por fechar
```

Cada escalação traz uma categoria de uma lista fixa, além do motivo em palavras.
O motivo é para o colega que pega no caso; a categoria é o que se conta. Sem
identificadores estáveis, medir o efeito de uma alteração obriga a classificar
texto livre com expressões regulares, que não é reproduzível.

| Categoria | Fecha-se com |
|---|---|
| `DADOS_ENCOMENDA_EM_FALTA` | Melhor resolução de identidade, ou o cliente dar o número |
| `IDENTIDADE_NAO_VERIFICADA` | Nada. É a salvaguarda a funcionar |
| `ENCOMENDA_ANTIGA` | Scope `read_all_orders`, que exige aprovação da Shopify |
| `INVENTARIO_INDISPONIVEL` | Scope `read_products`, que exige aprovação da Shopify |
| `CONTEXTO_EM_FALTA` | Mais mensagens do fio, ou fios que o Graph não agrupa |
| `LACUNA_DE_CONHECIMENTO` | Escrever o facto em `knowledge/`, depois de o confirmar |
| `ACAO_SOBRE_ENCOMENDA` | Nada, por desenho. A app não tem escrita |
| `JULGAMENTO_HUMANO` | Escrever a política que a loja já pratica de facto. O que sobra é a fronteira do que se delega |
| `COMPROMISSO_ANTERIOR` | Nada, por desenho. É o registo de compromissos a funcionar |
| `OUTRO` | Rever periodicamente: se crescer, falta uma categoria |

Quando a causa é falta de conhecimento, o modelo não escreve "não sei": produz
o tema e a informação concreta que falta, e é isso que alimenta a fila. O que
ele produz é a pergunta, nunca a resposta — escalou precisamente por não saber,
e transformar a suposição dele em facto seria o pior erro possível na base.

### Números, não só casos

```bash
python metricas.py              # últimos 30 dias
python metricas.py --dias 7     # só a última semana
python metricas.py --tudo       # desde sempre
```

`lacunas.py` mostra casos individuais; `metricas.py` mostra a
proporção entre rascunhar, escalar e saltar, a categoria de cada escalação e o
taxa de "Urgente" e quantos escalados trazem resposta escrita. Não faz chamadas à
API nem à caixa — lê só o que
já está no registo local, por isso corre em qualquer altura sem custo.

É o número que decide se a arquitetura está a cumprir o objetivo: a taxa de
escalação a descer sem o recall de escalação descer com ela — recall baixo
significa que o assistente passou a responder ao que não sabia, não que ficou
melhor.

### Medir a deriva contra respostas reais

```bash
python medir_deriva.py                      # rascunhos já gravados como "rascunhar"
python medir_deriva.py --incluir-escalados  # tenta também os que ficaram "escalar"
python medir_deriva.py --so-numero          # só a tabela, sem os textos
```

Regenera o rascunho de cada email já marcado `rascunhar` com o código de hoje
(não o texto gravado, que pode ser de antes da última correção), vai buscar a
resposta que o lojista realmente enviou a seguir na mesma conversa, e mostra as
duas lado a lado. Um número de semelhança (0-100%, `difflib`) serve só para
ordenar por onde começar a ler — não é nota de qualidade.

Com `--incluir-escalados`, faz o mesmo para os emails que na altura escalaram:
se o contexto do fio, a Shopify ou uma correção ao prompt já resolveriam o
caso, mostra o que o assistente escreveria hoje a par do que o lojista
respondeu de facto — casos que nunca passaram por um rascunho real.

Duas armadilhas reais, já encontradas:
- Um rascunho criado manualmente fora do fluxo normal (por exemplo para o
  cliente ver a qualidade) pode aparecer como se fosse "a resposta real" —
  a função ignora mensagens que comecem pelo `DRAFT_PREFIX`, mas qualquer outro
  texto colocado à mão na caixa passa despercebido.
- A "resposta real" é a próxima mensagem da loja na mesma conversa, que pode
  estar a responder a outra pergunta do mesmo fio, não à que gerou o rascunho.
  Semelhança baixa não é prova de rascunho mau; é preciso ler.

Enquanto a caixa está em `DRY_RUN` há poucas conversas fechadas para comparar —
a amostra cresce à medida que o lojista vai respondendo aos fios reais. Faz
sentido correr isto periodicamente, não uma vez só.

### Exportar emails reais

```bash
python exportar.py --quantos 200
python eval.py --casos eval/real-2026-08.json
```

**Só lê.** Não escreve, não marca, não move nem apaga nada na caixa, e não faz
uma única chamada ao Claude — correr isto não custa nada.

Grava em `eval/real-AAAA-MM.json`. A pasta `eval/` inteira está no
`.gitignore`: mesmo pseudonimizada, aquela é correspondência de clientes, e um
caso etiquetado à mão é tão sensível como o exportado. Cada caso sai com
`expect` vazio, para ser
etiquetado à mão, e com dois campos de apoio — `_triagem` diz se a triagem o
descartaria, `_palpite` dá um palpite por palavras-chave.

Ao mesmo tempo conta a distribuição real dos tipos de email, que é a pergunta que
decide o âmbito deste projeto: se a maioria for sobre estado de encomendas, o
assistente escala quase tudo e a conversa a ter com o cliente é outra.

**A anonimização é pseudonimização, não garantia.** Substitui o que se reconhece
por padrão — endereços, telefones, NIF, IBAN, códigos postais, números longos — e
o nome do remetente onde aparecer no corpo. Um nome escrito a meio de uma frase
pode escapar. O domínio do remetente é preservado de propósito: é o que a triagem
lê, e sem ele os casos não testariam nada.

### Perguntar ao lojista o que ele mudou

```bash
python aprender.py                    # as divergências por rever
python aprender.py --perguntar 3      # compõe a mensagem, imprime para copiar
python aprender.py --perguntar 3 --enviar   # e manda pelo PERGUNTAS_WEBHOOK_URL
```

Compara o rascunho que o assistente escreveu com o email que o lojista
acabou por enviar. Onde há divergência, há uma de duas coisas: uma regra que
falta à base de conhecimento, ou uma regra que já lá está e o modelo não
aplicou. `--classificar` gasta mais uma chamada para separar as duas.

Diário e não semanal, de propósito: ao fim do dia o lojista ainda se lembra do
email que editou de manhã; à segunda-feira seguinte já não, e uma resposta
inventada é pior do que nenhuma, porque vira regra. O máximo é de três casos, e
nas noites sem divergências não sai mensagem nenhuma.

**O `--enviar` precisa do `PERGUNTAS_WEBHOOK_URL`.** Sem ele sai com erro logo
no arranque, antes de gastar a chamada ao modelo. Em produção é o
`assistente-perguntas@<loja>.timer` que corre isto — o `instalar-loja.sh`
ativa-o sempre, e por isso deve ser desativado à mão enquanto não houver
canal.

### Procurar contradições na base de conhecimento

```bash
python verificar_kb.py    # uma chamada ao modelo, offline, antes do commit
```

Lê os ficheiros de `knowledge/` e devolve uma lista estruturada de
contradições — duas regras que dizem coisas diferentes sobre o mesmo assunto.
Não entra no caminho de produção e não custa nada por email: custa uma chamada,
cada vez que se corre. O sítio para o correr é depois de editar a base e antes
de comitar.

Uma base que se contradiz não faz o assistente falhar de forma visível: faz-lhe
escolher uma das duas versões, email a email, sem nada o assinalar.

---

## Custos

Os valores e comparações até «Manter a cache quente» pertencem à primeira
instalação, com medições de agosto de 2026, preservadas na
[auditoria de custo](docs/case-study/tripat3s/06-engineering/cost-optimization.md).
Não são preços atuais nem uma previsão para outra loja. O prefixo, a amostra
de avaliação e o regime de cache descritos são os dessa instalação à época;
a configuração e o adaptador atuais determinam o regime usado hoje.

Para 30 emails/dia, com a triagem a descartar a parte automática antes de custar
alguma coisa:

| Rubrica | Mensal |
|---|---|
| Servidor (Hetzner CX22 ou equivalente) | ~4 € |
| Inferência (Sonnet 5, com cache do prompt) | ~10 € |
| **Total operacional** | **~14 €/mês** |

O valor da inferência depende muito do ritmo a que os emails chegam. Medido a
26/08/2026, o prefixo de sistema tem 28 929 tokens no Sonnet 5:

- **Emails em rajada** (menos de 5 minutos entre si): a cache está quente e
  lê-se a 0,1× do preço base. Cerca de 0,02 € por email.
- **Emails espaçados** (o normal numa loja pequena): paga-se a escrita da cache
  (1,25×) sem chegar a ler o desconto. Cerca de 0,12 € por email.

A tabela acima assume o primeiro regime. Numa caixa com pouco volume, o segundo
domina, e o custo mensal pode ser várias vezes maior.

O `claude-haiku-4-5` é cerca de três vezes mais barato **e também cacheia**: a
base de conhecimento tem 22 092 tokens no tokenizador dele, bem acima do mínimo
de 4096. (Uma versão anterior deste ficheiro dizia o contrário; era verdade
quando foi escrita e deixou de ser à medida que a base de conhecimento
cresceu.)

A escolha entre os dois não é de mecânica de cache, é de qualidade. No
subconjunto de 23 casos delicados do `eval/`, o Haiku manteve o recall de
escalação (91%) e **não perdeu nenhum cliente**, mas a precisão caiu de 91%
para 77% — escala casos que sabia resolver. Traduzido: não piora as respostas
ao cliente, piora a poupança de trabalho à equipa.

> [!IMPORTANT] Um modelo fora da tabela de preços não tem custo medido
> O custo por email é calculado no momento em que a decisão é gravada, a
> partir dos tokens que a API reportou, e a tabela está em `nucleo/custo.py`.
> Um `MODELO` que não esteja lá grava `0.0` em todas as linhas, e o
> `metricas.py` passa a mostrar `$0.0000` sem se queixar.
>
> Os identificadores com data (`claude-haiku-4-5-20251001`) são reconhecidos.
> Um modelo novo tem de ser acrescentado à mão — o `verificar.py` avisa se o
> `MODELO` configurado não for tarifável.

### Manter a cache quente

```bash
python aquecer.py            # não faz nada se a cache ainda está quente
```

A cache do prompt dura 60 minutos. Numa caixa de pouco volume, o intervalo
entre emails ultrapassa isso com frequência, e cada passagem depois desse
silêncio volta a **pagar a escrita** do prefixo inteiro (2× o preço de
entrada) em vez da leitura (0,1×).

O `aquecer.py` olha para o registo, vê há quanto tempo foi a última chamada e
só gasta uma chamada mínima se a cache estiver prestes a expirar. Em produção
é o `assistente-aquecer@<loja>.timer` que o corre, de 20 em 20 minutos — não de 40
em 40, para haver folga entre a decisão de aquecer e o fim do TTL.

---

## Decisões de desenho

**Uma chamada, três ações.** O modelo classifica e redige no mesmo passo. Separar
em duas chamadas duplicava latência para separar o que ele já faz de uma vez.

**A triagem determinística fica.** São ~70 linhas que não custam nada e evitam uma
chamada ao modelo por cada newsletter. É também onde vive a proteção anti-ciclo:
sem ela, um out-of-office de um fornecedor e este assistente respondem-se um ao
outro indefinidamente.

**Sem filtro de "não lidas".** Numa caixa a ser trabalhada, o operador abre o
email minutos depois de chegar. Filtrar por não lidas faria desaparecer
precisamente os emails em que alguém está a trabalhar agora — e o produto é
justamente o rascunho já estar lá quando ele abre o Outlook. O SQLite garante que
não se repete.

**O registo é indexado pelo `internetMessageId`, não pelo `id` do Graph.** O `id`
tem âmbito de pasta e é reatribuído quando a mensagem muda de sítio, portanto um
registo indexado por ele deixa silenciosamente de fazer correspondência assim que
alguém arruma a caixa de entrada.

**O modelo devolve texto simples; o HTML é construído aqui.** O corpo deriva de um
email não confiável. Escapar texto é uma linha; sanitizar HTML de terceiros são
cinquenta e nunca fica fechado. Uma resposta de duas a quatro frases não precisa
de mais.

**Uma falha técnica não marca o email.** Fica por processar para a passagem
seguinte tentar outra vez. Nunca se perde um email por causa de um timeout.

**O corpo do rascunho fica gravado no SQLite.** O `assistente-ciclo@<loja>.timer`
compara-o, duas vezes por dia, com o que foi realmente enviado na mesma
conversa. Acima de 60% editado, o rascunho é ruído e vale a pena desligar.

---

## Âmbito — o que este assistente não faz

- **Só lê encomendas dos últimos 60 dias.** A integração com a Shopify responde a
  "onde está a minha encomenda?" com estado de pagamento, expedição, rastreio e
  data de entrega — mas o scope `read_orders` só alcança 60 dias para trás.
  Na primeira instalação, a amostra de 14/08/2026 continha 10 encomendas
  mencionadas por clientes, 9 dentro da janela. Esse resultado histórico
  não estima a frequência noutras lojas ou períodos.
  Ver `<LOJA_DIR>/shopify-app/shopify.app.toml` para o que seria preciso para o alargar.
- **Não sabe o stock.** Falta o scope `read_products`, por isso qualquer pergunta
  sobre disponibilidade ou reposição escala.
- **Não altera nada na loja.** Cancelar, reembolsar, trocar ou mudar a morada
  escalam sempre, com o caso preparado. A aplicação tem permissão de leitura e
  mais nada.
- **Não envia.** Por construção.
- **Não aprende.** Melhora quando alguém edita o `knowledge/`. É intencional: o
  mecanismo de melhoria tem de ser legível por um humano.

## Riscos

- **O corpo do email é input não confiável.** Sem permissão de envio, o dano está
  contido a um rascunho que alguém apaga.
- **RGPD.** O assistente processa correspondência de clientes. É preciso um acordo
  de subcontratação escrito *antes* do arranque, não depois.
- **Deriva silenciosa.** Em três meses ninguém sabe se ainda serve. A medição
  do rascunho contra o enviado, duas vezes por dia, existe para isso.
- **Dependência de uma pessoa.** Um ficheiro Python que só uma pessoa percebe é
  uma dependência dessa pessoa. Para desligar: parar o timer. Mais nada quebra.
