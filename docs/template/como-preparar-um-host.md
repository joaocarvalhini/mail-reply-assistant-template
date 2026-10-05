---
title: Como preparar um host de provisionamento (ensaio M2-D)
type: guide
status: implemented
tags:
  - template
  - operacao
  - m2
---

# Como preparar um host de provisionamento (ensaio M2-D)

> **Pergunta que este documento responde:** como se leva um host Linux novo e
> limpo até ao primeiro provisioning real de uma loja de teste — com gates de
> PASS/FAIL objetivos e um rollback que não destrói evidência.

**Estado:** executado e **fechado** num host real a 2026-09-29, com PASS pelos
critérios H: C0–C8, G0–G15 e R1–R7, nenhum critério I, evidência L recolhida.
O host correu `7bdc652` (`feat/m2-d-linux-real`), que contém o runtime do
freeze do M2-E `8ca1760` mais alterações só do M2-D — ver
[a decisão do freeze](../decisoes/2026-09-29-freeze-m2-e.md). As marcas
**«Gate após integração M2-E Pass 2»** ao longo do documento assinalam o que
dependia do Pass 2; ficou provado contra esse freeze (R1–R7). Continua aberta
a R8 (opcional para o M2-D, obrigatória antes de duas lojas no mesmo host) e
as lacunas da secção «Lacunas e decisões». Registo da execução:
[work log](../project-memory/work-logs/2026-09-29-m2-d-host-bootstrap.md).

**Autoridade:** o código e a configuração mandam (`provisionador.py`,
`nucleo/livro.py`, `deploy/`, `app/`). A arquitetura está em
[BETA-ARCHITECTURE §7.2](../architecture/BETA-ARCHITECTURE.md) e o contrato do
fio em [`app/CONTRATO-API.md`](../../app/CONTRATO-API.md). Onde este documento
diverge deles, o erro é deste documento.

Convenção: `<slug>` é o slug técnico da loja de teste (o que o control plane
atribuiu; ex. `m2d-ensaio`). `<host>` é o nome operacional do host (ex.
`beta-1`). Os comandos no host correm como **root** (os que precisam de ser
`assistente` dizem-no com `sudo -u assistente`), na pasta `/opt/assistente`,
salvo indicação em contrário. **Proposta** marca um comando que o repositório não
documenta e que é a prática Debian corrente — confirmar antes de correr.

---

## A · Objetivo do M2-D

Provar, num host que nunca correu o assistente, a cadeia completa da Fase 1 do
provisionamento (BETA-ARCHITECTURE §7.2):

```
host novo e limpo
  → pré-requisitos validados
  → segredos/config do host instalados (env/.host.env)
  → provisionador.timer ativo
  → claim de UM job de teste (pool beta)
  → passos locais: token_env, estado_dir, lojas_dir, bases, sincronizar_timer
  → resultado succeeded confirmado pelo control plane
  → sincronizar@<slug>.timer ativo
  → smoke tests → PASS ou FAIL inequívoco
  → rollback/cleanup seguro, se necessário
```

## B · Scope

| Dentro | Fora |
|---|---|
| Um host novo, dedicado ao ensaio | O host legacy da Tripat3s (nem leitura, nem escrita) |
| Uma loja de teste, sem caixa real nem credenciais de cliente | Integrações Microsoft/Shopify (M3) |
| Fase 1 — provisionar | Fase 2 — `deploy/instalar-loja.sh` e os timers `assistente*@<slug>` |
| Provisionador + `sincronizar@<slug>.timer` | `pausar`/`retomar` (M2-F) |
| Ações reversíveis | Apagar dados, reutilizar tokens, qualquer ação irreversível sem aprovação |

---

## C · Preconditions

Nenhuma é executada por este documento: cada uma tem de estar **verificada e
registada** (quem, quando, evidência) antes do passo F.

| # | Precondição | Como verificar (read-only) | Responsável |
|---|---|---|---|
| C0 | **Decisão SEG-01 registada** (secção M.1) | Registo escrito: quem aprovou, data, opção (a) ou (b) | Humano |
| C1 | O runtime M2-E do código a enviar é o do freeze `8ca1760` ([decisão](../decisoes/2026-09-29-freeze-m2-e.md)). Commits posteriores são aceites se não mudarem esse runtime e só trouxerem alterações do M2-D (deploy/bootstrap/hardening) | O freeze é antecessor do checkout de envio (`git merge-base --is-ancestor 8ca1760 HEAD`) e nenhum `.py` de runtime difere fora de `deploy/` e dos testes (`git diff 8ca1760 HEAD -- '*.py' ':!deploy/' ':!test_*.py'` vazio); o que mudar em `deploy/` fica documentado | Operador |
| C2 | Migrations 0001–0005 aplicadas à APP D1 real | Em `app/`: `npx wrangler d1 migrations list mail-reply-assistant-app --remote` → «No migrations to apply» | Operador |
| C3 | Worker com o código do freeze deployado | Painel Cloudflare / `npx wrangler deployments list` | Operador |
| C4 | Rota do plano de agente configurada: `agente.mailreplyassistant.com/v1/*`, **path-qualified, nunca `custom_domain`**, e registo DNS proxied para o hostname | `wrangler.toml` com a rota; em `app/`: `npm test` (o `tests/wrangler-agente.test.js` recusa qualquer forma insegura); smoke G2 | Operador + aprovação |
| C5 | Host registado no pool **`beta`** (é o `POOL_PADRAO` dos jobs em `app/src/provisioning.js`) | Em `app/`: `npx wrangler d1 execute mail-reply-assistant-app --remote --command "SELECT id, nome, pool, visto_em FROM hosts WHERE nome = '<host>'"` | Operador |
| C6 | **O pool `beta` não tem outros jobs `pending`/`running`** além do de teste — o host reclama QUALQUER job do pool, não escolhe loja | `... --command "SELECT id, store_id, estado, created_at FROM provisioning_jobs WHERE pool = 'beta' AND estado IN ('pending','running')"` → só o job de teste | Operador |
| C7 | Job de teste criado (loja de teste com o passo «Loja» concluído) — ver lacuna L1 | Mesma query de C6 → uma linha `pending`; `SELECT id, slug FROM stores WHERE id = '<store_id>'` | Operador |
| C8 | Relógio do host sincronizado (NTP) — o control plane recusa `em` com mais de 5 min no futuro (M2-E) e as leases são por relógio | `timedatectl show -p NTPSynchronized` → `NTPSynchronized=yes` | Operador |

**Registo do host (C5)** — em `app/`, na máquina do operador:

```bash
node scripts/registar-host.mjs --nome <host> --pool beta --remote
```

O script recusa correr sem o índice `idx_hosts_nome` (migration 0002) e
imprime o `HOST_TOKEN` **uma única vez**, só depois do INSERT confirmado. Não
copiar o token para nenhum ficheiro da máquina do operador, chat, ticket ou
gestor de notas: vai direto para o `env/.host.env` do host (E.2).

---

## D · Host bootstrap checklist

### D.1 · Requisitos do host

| Requisito | Valor | Origem |
|---|---|---|
| SO | Debian-like com **usrmerge** (`/bin/bash` e `/bin/systemctl` são os caminhos reais). Na prática Debian 13 ou Ubuntu 24.04 LTS | `deploy/ativar-sincronizar.sh` |
| Python | **≥ 3.12** (o Debian 12 traz 3.11 → não serve), com `venv` | `README.md` («Requer Python 3.12 ou superior»); CI em 3.12 |
| SQLite | O do módulo `sqlite3` do Python; o CLI `sqlite3` é opcional | `nucleo/livro.py`, `nucleo/registo.py` |
| systemd | ≥ 244 (`MONITOR_UNIT` no `OnFailure=`); `network-online.target` funcional (wait-online ativo) | `.env.example`, units |
| sudo | Necessário: o passo `sincronizar_timer` usa `sudo -n` para o helper | `provisionador.py` |
| Pacotes | `python3 python3-venv sudo ca-certificates curl tar` (instalados pelo bootstrap se faltarem); `openssh-server` já tem de existir para o operador entrar | `deploy/preparar-host.sh` (`PACOTES`) |
| Inbound | **Só SSH** do operador (o `deploy/enviar.sh` usa `ssh` + `tar`). Nenhuma outra porta — o control plane nunca liga ao host | BETA-ARCHITECTURE §7.2 |
| Outbound | HTTPS/443 para `agente.mailreplyassistant.com`; PyPI durante o `pip install`; NTP | `provisionador.py`, `requirements.txt` |
| DNS/TLS | Resolver `agente.mailreplyassistant.com`; cadeia TLS verificada pelo trust store do sistema (o `httpx` nunca desativa a verificação) | `ClienteAgente` |

### D.2 · Layout no host

| Caminho | Dono / modo | Quem cria | O que é |
|---|---|---|---|
| `/opt/assistente/` | `assistente:assistente`, 750 | `preparar-host.sh base` + `enviar.sh` (faz `chown -R`) | Árvore da aplicação (`WorkingDirectory=`) |
| `/opt/assistente/.venv/` | `assistente` | `preparar-host.sh instalar` | venv (`ExecStart=/opt/assistente/.venv/bin/python …`) |
| `/opt/assistente/env/` | `assistente`, **700** | `preparar-host.sh instalar` | Envs do host e das lojas |
| `/opt/assistente/estado/`, `estado/.host/` | `assistente`, 750 / **700** | `preparar-host.sh instalar` (o provisionador também os cria se faltarem) | Estado das lojas / do host |
| `/root/mra-bootstrap/` | `root`, 700 | `deploy/enviar-referencia.sh` (D.3.0) | Referência root-owned: o payload inteiro do `enviar.sh` (`COMUNS`) do commit C1. Root corre daqui o bootstrap e o preflight, e o bootstrap compara-a com `/opt/assistente` |
| `/opt/assistente/env/.host.env` | `assistente`, **600** | humano, no bootstrap | `HOST_TOKEN` + `AGENTE_URL` |
| `/opt/assistente/env/<slug>.env` | `assistente`, **600** | provisionador (escrita atómica) | Env da loja (ver E.3) |
| `/opt/assistente/lojas/<slug>/` | `assistente` | provisionador (`admissao/gerar.py` sobre o molde `lojas/exemplo`) | Configuração da loja |
| `/opt/assistente/estado/<slug>/loja.txt` | `assistente` | provisionador (`pasta_de_estado`) | Marca de dono: bytes exatos `lojas/<slug>\n` |
| `/opt/assistente/estado/<slug>/assistente.db`, `descoberta.db` | `assistente` | provisionador (passo `bases`) | Bases da loja |
| `/opt/assistente/estado/.host/provisionador.db` | `assistente`, **600** (dir **700**) | provisionador (`nucleo/livro.py`) | Ledger do host |
| `/opt/assistente/estado/.host/provisionador.lock` | `assistente` | provisionador | `flock` global (um por host) |
| `/usr/local/libexec/mail-reply-assistant/ativar-sincronizar` | `root:root`, **0755**, cadeia até `/usr` sem escrita por group/other e sem symlinks | `preparar-host.sh instalar` | Helper privilegiado |
| `/etc/sudoers.d/mail-reply-assistant` | `root`, **0440** | `preparar-host.sh instalar` (validado com `visudo -c` antes de entrar) | Autoriza SÓ o helper |
| `/etc/systemd/system/provisionador.{service,timer}` | `root`, 0644 | `preparar-host.sh instalar` | Host-level |
| `/etc/systemd/system/sincronizar@.{service,timer}` | `root`, 0644 | `preparar-host.sh instalar` | Template por loja |
| Logs | journal | systemd | `journalctl -u provisionador.service`, `-u sincronizar@<slug>.service` |

### D.3 · Passos (por ordem)

O bootstrap é **`deploy/preparar-host.sh`**, em dois modos. **Só PRÉ-GO**: é
para um host novo, antes do passo F.3; um host que já passou o GO é recusado
antes de qualquer mutação (ver «Contrato da beta», abaixo). Dentro disso é
idempotente: pode ser reexecutado antes do GO sem apagar dados, recriar o
utilizador, tocar em segredos, limpar estado, reemitir tokens nem resetar
bases. Uma divergência perigosa (symlink, dono errado, venv
partido, sudoers editado à mão, conta `assistente` diferente da canónica,
`docs/` de um deploy antigo, árvore que não é o payload da referência) pára
com a correção por escrito e nada mais é feito.
**Nunca ativa** o `provisionador.timer` — o GO é F.3.

Tudo o que o script faz, e o que se verifica depois, está no cabeçalho dele.
Parar ao primeiro passo que falhe.

**D.3.0 · Referência root-owned** — na máquina da agência, na raiz do
checkout do commit C1 (o **mesmo** checkout do D.3.2):

```bash
SERVIDOR=root@<ip-do-host> deploy/enviar-referencia.sh
```

Põe em `/root/mra-bootstrap` (root, 700) o payload **inteiro** que o
`enviar.sh` envia: o `git archive HEAD` da lista `COMUNS` do próprio
`enviar.sh` — lida pelo mesmo leitor (`ler_comuns`) que o bootstrap usa no
host, nunca copiada para uma segunda lista. A pasta é substituída inteira a
cada envio, para que um ficheiro que o commit já não tem não fique na
referência. Só aceita `SERVIDOR=root@…`.

Porquê uma referência: a `/opt/assistente` pertence ao `assistente` (o
`enviar.sh` faz `chown -R`), e root nunca executa, importa nem instala em
sítios privilegiados um ficheiro que esse utilizador possa reescrever — um
runtime comprometido que editasse `deploy/provisionador.service` (`User=root`)
ganhava root no bootstrap seguinte. Por isso o bootstrap e o preflight correm
da referência, e o helper, o sudoers e as units saem dela; da árvore, root só
lê bytes. O script recusa correr de dentro de `/opt/assistente` ou de uma
pasta que não seja root-owned sem escrita g/o.

Os `*.sh` e as units de `deploy/` saem sempre em LF (`.gitattributes`): num
checkout Windows com `core.autocrlf=true`, o `git archive` aplica a conversão
do checkout, e um `#!/bin/bash\r` não arranca. Os `.py` e o resto não têm
atributo e podem sair em CRLF — é mais uma razão para a referência e o envio
saírem do **mesmo** checkout: a comparação do D.3.3 é byte a byte, e dois
checkouts com configurações de fim de linha diferentes dão «não são o mesmo
commit».

**D.3.1 · Base** (no host, como root) — SO Debian-like com systemd ≥ 244,
pacotes, Python ≥ 3.12 com venv, utilizador e grupo de sistema `assistente`,
`/opt/assistente` (750):

```bash
bash /root/mra-bootstrap/deploy/preparar-host.sh base
```

A conta `assistente` tem de ser **exatamente** a que o `useradd` do script
cria: UID ≠ 0, grupo primário `assistente`, nenhum grupo suplementar, home
`/opt/assistente`, shell `/usr/sbin/nologin`. É a mesma validação para uma
conta acabada de criar e para uma que já existia. Uma conta pré-existente
diferente pára o bootstrap — recebe os segredos do host, o estado e o sudo do
helper, por isso o script **nunca** a corrige sozinho (nada de `usermod`
automático): o operador decide e volta a correr.

**D.3.2 · Código** — na máquina da agência, do mesmo checkout. O `enviar.sh`
exige um `LOJA_DIR`: num host sem lojas usa-se o molde, que já faz parte do
envio (`COMUNS`):

```bash
SERVIDOR=root@<ip-do-host> LOJA_DIR=lojas/exemplo deploy/enviar.sh
```

Corre os testes e a triagem localmente **antes** de enviar e faz `chown -R
assistente:assistente /opt/assistente`. A impressão digital remota não corre
neste primeiro envio (ainda não há venv), e a confirmação pós-envio passa para
o D.3.3: o `enviar.sh` termina com «Enviado, mas NÃO confirmado aqui» só num
host por instalar — `LOJA_DIR=lojas/exemplo`, a referência em
`/root/mra-bootstrap` e nenhum de `.venv`, `env/`, `estado/` em
`/opt/assistente` —, e o `instalar` prova o payload byte a byte antes de
escrever. Em qualquer outro estado, sem impressão digital é erro.

**D.3.3 · Instalar** (no host, como root):

```bash
bash /root/mra-bootstrap/deploy/preparar-host.sh instalar
```

Por esta ordem, cada passo com a sua verificação:

| # | O quê | Como |
|---|---|---|
| 1 | A árvore é o payload da referência | `comparar_payload`: cada ficheiro da referência (a `COMUNS` inteira — os `.py` da raiz como `provisionador.py` e `sincronizar.py`, os pacotes `nucleo/`, `admissao/`, `descoberta/`…, `deploy/`, `requirements.txt`, `lojas/exemplo`) existe em `/opt/assistente`, é regular e igual byte a byte. Só num host pré-GO; antes da limpeza e depois da prova verifica-se, como defesa adicional, que não há runtime conhecido ativo (ver abaixo). Antes da prova, `limpar_bytecode` apaga, **como `assistente`**, as caches `__pycache__/` do payload (só nas pastas da `COMUNS` e na raiz; cada uma tem de ser uma pasta verdadeira só com `.pyc` regulares — um symlink ou outro conteúdo pára sem seguir nem apagar nada). Pára com um ficheiro em falta, diferente ou symlink; com algo a mais que o runtime possa carregar (um ficheiro dentro de uma entrada da lista; qualquer bytecode — `__pycache__`, `.pyc`, `.pyo` — que a referência não tenha, incluindo `.pyc` soltos, que não se apagam; um `.py`/`.so` solto na raiz; uma pasta na raiz que o envio não conhece); ou com uma referência que não é a `COMUNS` atual. Nunca olha para `env/`, `estado/`, `lojas/<loja>` nem `.venv/`. Uma mistura de versões não é corrigida: refazer D.3.0 e D.3.2 do mesmo checkout (e retirar à mão o que sobrar de envios anteriores — o `tar -x` do `enviar.sh` nunca apaga) |
| 2 | `env/` 700, `estado/` 750, `estado/.host/` 700 | Criados como `assistente` (`runuser`); os modos de `env/` e `estado/.host/` convergem |
| 3 | `.host.env` e ledger, se existirem | Só verificados: regulares, dono `assistente`, 600. Nunca lidos, criados nem corrigidos |
| 4 | venv + requirements | `python3 -m venv` e `pip install --no-cache-dir -r requirements.txt` como `assistente`; um venv partido não é apagado |
| 5 | Helper | `install -m 0755 -o root -g root` atómico (temp + `mv`), cadeia até `/usr` verificada por `lstat` antes e depois; prova de arranque com um slug inválido (exit 1, sem chegar ao `systemctl`) |
| 6 | sudoers | Só a regra do helper, 0440, `visudo -cf` antes de entrar; um ficheiro existente com outra coisa pára. Depois, `sudo -l -U assistente` tem de conceder **apenas** o helper |
| 7 | Units | As 4, `root` 0644, atómicas; `daemon-reload`; `LoadState=loaded` (o template por uma instância que nunca é ativada); `systemd-analyze verify` informativo |
| 8 | Estado final | `provisionador.timer` disabled; `provisionador.service` nunca enabled; nenhuma instância `sincronizar@` ativada (pré-GO não há lojas); nenhuma unit do provisionador/sincronizar falhada |

O que o passo 1 prova é o estado **no momento da instalação**: o
`assistente` pode mudar a árvore depois, e isso só afeta código que corre como
ele (não é escalada para root, mas deixa de se poder afirmar «o mesmo
commit»). A proteção do root não depende disso: as escritas privilegiadas dos
passos 5–7 saem sempre da referência, nunca da árvore, e os passos 2 e 4
correm como `assistente`.

Porque as caches se apagam em vez de se ignorarem: o Python carrega um
`__pycache__/x.pyc` com o mtime e o tamanho do `x.py` no cabeçalho **em vez**
do `x.py`, mesmo com `-B` (que só impede escrever) — um `.py` provado ao lado
de uma cache por provar não prova nada. Antes do GO só o `enviar.sh` as cria
(a impressão digital remota importa o código como `assistente`), e um rerun
pré-GO apaga-as outra vez. O `provisionador.service` corre com
`PYTHONDONTWRITEBYTECODE=1`.

**Contrato da beta: só pré-GO.** A árvore `/opt/assistente` é gravável pelo
`assistente`. Enquanto um processo dele puder correr, nenhuma sequência de
verificações sobre ela — duas leituras de processos, uma última procura de
bytecode — prova que ficou estável: um escritor transitório escreve numa
pasta já percorrida, acaba, e deixa tudo verde. Por isso o `preparar-host.sh`
é **só para hosts pré-GO**, e o passo 1b recusa, antes de qualquer mutação
(nem pacotes, nem limpeza, nem prova, nem units, nem helper), um host com
evidência durável de ter passado o GO — o estado que o próprio runtime deixa:

- `estado/.host/provisionador.lock` ou `provisionador.db` (o provisionador
  já correu);
- `estado/<loja>/loja.txt` (marca de dono de uma loja provisionada);
- `env/<loja>.env` (o `.host.env` não conta);
- `lojas/<loja>` além do molde `lojas/exemplo`;
- units do produto (`provisionador.*`, `sincronizar@*`, `assistente*`)
  ativadas em `/etc/systemd/system/*.wants/`.

Depois do GO, **não reutilizar `instalar` para atualizar o runtime**: o
bootstrap recusa e não altera nada. Atualizar um host em produção fica fora do
M2-D beta — pede um mecanismo de releases imutáveis root-owned com
publicação/troca controlada (lacuna L13). Para um segundo ensaio com código
novo, um host novo.

**Defesa adicional: nenhum runtime conhecido ativo.** Num host pré-GO não
devia haver runtime. Verifica-se na mesma, antes da limpeza e outra vez depois
da prova: nenhum processo com UID efetivo ou real `assistente`, nenhuma unit
do produto a correr nem armada (só `inactive`/`failed`), nenhum cron do
`assistente`; uma leitura que falhe ou venha num formato inesperado conta como
ativo. É um gate operacional que deteta runtime **conhecido** ativo, e uma
última procura de bytecode é uma rede a mais — nenhum dos dois prova
estabilidade contínua da árvore. Se encontrar runtime, o bootstrap pára com a
lista do que viu e **não para, desativa nem mata nada** por si.

O systemctl do script passa por uma allowlist sem `enable`/`start`/`restart`,
e nenhuma unit `assistente*@` é instalada: isso é a Fase 2 (`deploy/instalar-loja.sh`),
fora do M2-D.

**D.3.4 · `env/.host.env`** — passo manual, E.2.

**D.3.5 · Preflight** (read-only; ver G.0) — depois de E.2, da cópia
root-owned (pela mesma razão de D.3.0: root não corre código que o
`assistente` possa reescrever):

```bash
python3 -I /root/mra-bootstrap/deploy/verificar_host.py pre
```

Esperado: `RESULTADO: PASS`. O `WARN seg01` aparece sempre enquanto o
host e o runtime partilharem o UID; não bloqueia o preflight, mas o ensaio
só avança com o G0 registado. Depois da rede e do control plane (C4, F.2):
`python3 -I /root/mra-bootstrap/deploy/verificar_host.py pre --rede`.

**Voltar a correr, antes do GO**, depois de um envio novo: D.3.0 e D.3.2 do
mesmo checkout, e `preparar-host.sh instalar` — prova outra vez o payload
inteiro, atualiza o helper e as units que o commit mudou, instala requirements
novos e não desliga nada. Depois do GO não há rerun (ver «Contrato da beta»).

---

## E · Config/secrets checklist

### E.1 · Mapa de segredos

| Segredo | Onde vive | Quem pode ler | Quem NUNCA o recebe |
|---|---|---|---|
| `HOST_TOKEN` (43 chars base64url, 256 bits) | Em claro: só `env/.host.env` no host. Em D1: só o hash (`hosts.token_hash`) | O `provisionador.service`, e — **tecnicamente** — qualquer processo com UID `assistente` (ver M.1) | `env/<slug>.env`, units de loja, logs, ledger, argv, repositório, chat/tickets, máquina do operador depois do bootstrap |
| `AGENT_TOKEN` (idem, um por loja) | Em claro: só `env/<slug>.env`, escrito pelo provisionador a partir da resposta do claim. Em D1: só o hash (`agent_tokens`) | O runtime DESSA loja (M2-E) e o provisionador na captura | `.host.env`, env de outra loja, logs, ledger (não tem coluna para isso), argv, `erro` reportado (redigido pela forma nos dois lados) |
| `AGENTE_URL` | `env/.host.env`. No env da loja: **Gate após integração M2-E Pass 2** | Não é segredo, mas é a fronteira do bearer: só `https://`, sem path/query/userinfo | — |
| Token de convite (claim da loja) | Email/link do lojista (fragmento `#`); em D1 só o hash | Lojista / operador de teste | Host |
| Credenciais Cloudflare (`wrangler login`) | Máquina do operador | Operador | Host |
| `CREDENTIALS_KEKS` | Secret do Worker | Worker | Host (o provisioning não o usa desde o M4) |
| `ANTHROPIC_API_KEY`, Graph, Shopify | **Não existem no M2-D** | — | `env/<slug>.env` do ensaio não pode conter nenhum |

### E.2 · Criar `env/.host.env`

Na máquina do operador, em PowerShell, na mesma janela do `registar-host.mjs`
(C5) e logo a seguir. O token é pedido oculto e validado localmente (43
caracteres `[A-Za-z0-9_-]`); segue só pelo stdin de `ssh -T` — sem
pseudo-TTY, por isso sem eco, sem sequências de colagem e sem Ctrl-D — e
nunca em argv, variável de ambiente ou histórico. No host é validado outra
vez; o ficheiro nasce como `assistente` com `umask 077` e `set -C`
(noclobber: nunca substitui um `.host.env` por engano — a rotação é K.7), com
exatamente as duas linhas, 104 bytes:

```powershell
$s = Read-Host -AsSecureString 'HOST_TOKEN (oculto)'
$p = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
try { $t = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($p).Trim() } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p) }
if ($t -cmatch '^[A-Za-z0-9_-]{43}\z') {
  $t | ssh -T root@<ip-do-host> 'umask 077; t=$(tr -d ''\r\n''); case $t in *[!A-Za-z0-9_-]*) echo FALHOU: forma no host >&2; exit 1;; esac; [ ${#t} -eq 43 ] || { echo FALHOU: tamanho no host >&2; exit 1; }; printf ''HOST_TOKEN=%s\nAGENTE_URL=https://agente.mailreplyassistant.com\n'' $t | runuser -u assistente -- sh -c ''umask 077; set -C; cat > /opt/assistente/env/.host.env'' && stat -c ''%F %U:%G %a %s'' /opt/assistente/env/.host.env'
  "ssh exit=$LASTEXITCODE"
} else { 'FALHOU: o token não tem 43 caracteres [A-Za-z0-9_-]. Nada foi enviado.' }
Remove-Variable s, t, p -ErrorAction SilentlyContinue
Clear-Host; Set-Clipboard -Value ' '
```

Esperado: `regular file assistente:assistente 600 104` e `ssh exit=0`. O
`printf` é builtin da shell do root (o token não chega ao argv de nenhum
processo). Um tamanho diferente, ou um `FALHOU`, pára aqui: não se repete nem
se apaga nada sem rever. Foi o método usado no primeiro host real
(29/09/2026); o anterior — colar as duas linhas no `cat` de um `ssh -t` e
terminar com Ctrl-D — não terminou a partir do PowerShell e deixou um
ficheiro inválido.

Verificação no host (não mostra o valor):

```bash
stat -c '%U %a' /opt/assistente/env/.host.env                         # assistente 600
sudo -u assistente awk -F= '/^HOST_TOKEN=/{print length($2)}' /opt/assistente/env/.host.env   # 43
sudo -u assistente grep -c '^AGENT_TOKEN' /opt/assistente/env/.host.env                        # 0
```

O provisionador valida isto sozinho e falha fechado (exit 2, zero requests)
se faltar o ficheiro, se o token não tiver a forma ou se a URL não for `https`
pura (`carregar_config_host`). A causa no log nomeia o campo, nunca o valor.

### E.3 · O env da loja (escrito pelo provisionador, nunca à mão)

No código desta base (M2-C), `_merge_env` impõe no topo, por esta ordem:
`LOJA_DIR=lojas/<slug>`, `REGIME=ensaio`, `DRY_RUN=true`, `AGENT_TOKEN=…`, e
preserva o resto verbatim.

**Gate após integração M2-E Pass 2:** o contrato pós-M2-E tem **cinco**
chaves — `LOJA_DIR`, `REGIME`, `DRY_RUN`, `AGENT_TOKEN`, `AGENTE_URL`. O
ensaio M2-D corre com o código do freeze do M2-E, por isso o gate G7 exige
as cinco (ver G).

---

## F · Provisioning procedure

Pré-requisito: C0–C8 verificados e D completo.

1. **Snapshot «antes»** (evidência L): `sha256sum` das units instaladas e do
   helper; `ls -la /opt/assistente /opt/assistente/env`; estado do job em D1
   (C6).
2. **Prova de rede e de rota sem credencial** — smoke G2, ou, como root,
   `python3 -I /root/mra-bootstrap/deploy/verificar_host.py pre --rede` (a única forma do
   preflight que sai para a rede: DNS, TLS verificado e o claim **sem**
   Authorization, à espera de `401` JSON).
3. **Go:** `systemctl enable --now provisionador.timer`. O timer tem
   `Requires=provisionador.service`: a ativação arranca também **uma
   invocação imediata**, e as seguintes chegam de 2 em 2 minutos
   (`OnUnitActiveSec=2min`, `RandomizedDelaySec=30s`).
4. **Seguir** (noutro terminal):
   `journalctl -u provisionador.service -f -o cat`. A sequência esperada
   numa invocação que reclama o job:

   ```
   … | provisionador.claim | loja=<slug> job=<uuid> tentativa=<8 chars>
   … | provisionador.passo | loja=<slug> … passo=token_env
   … | provisionador.passo | loja=<slug> … passo=estado_dir
   … | provisionador.passo | loja=<slug> … passo=lojas_dir
   … | provisionador.passo | loja=<slug> … passo=bases
   … | provisionador.passo | loja=<slug> … passo=sincronizar_timer
   … | provisionador.concluida | loja=<slug> … estado=succeeded
   ```

   (`payload_validado` nasce com a tentativa, no ledger; o seu ACK aparece
   como `provisionador.passo … passo=payload_validado` antes do `token_env`.)
   As invocações seguintes: `provisionador.sem_trabalho`.
5. **Control plane:**
   `SELECT id, estado, passo, attempts, host_id, last_error, started_at, finished_at FROM provisioning_jobs WHERE id = '<job_id>'`
   → `succeeded`, `host_id` = id deste host, `last_error` NULL.
6. **Correr os gates G** e decidir PASS/FAIL (H/I).

**Retry e idempotência (o que é normal):**

| Situação | Comportamento do código |
|---|---|
| Rede em baixo / 5xx / 429 | `provisionador.transporte`, exit 1; o tick seguinte retoma do ledger (resume-first) |
| Falha local transitória (disco, sqlite, helper em falta, sudo) | `provisionador.falha_local … falhas=N`, exit 1; no 5.º falha (`MAX_FALHAS_LOCAIS`) → `orcamento_esgotado` → `failed` |
| Falha determinística (dono divergente, guardas do molde, helper adulterado) | `provisionador.falhou`, resultado `failed` persistido e reportado |
| 404/409 num passo/resultado | `provisionador.stale`: a tentativa morreu; espera-se um claim novo |
| 401/403 | `provisionador.config`/`sem_confirmacao`, exit 2; a tentativa fica intacta até a credencial ser corrigida |
| Lease perdida (30 min) | O control plane devolve o job a `pending` com recuo de 5/15 min; no máximo 3 tentativas; o claim seguinte cunha um `AGENT_TOKEN` novo e revoga o anterior |
| Resposta de claim perdida | Risco aceite (CONTRATO-API): ~lease + recuo (≈35 min) até nova entrega |

---

## G · Smoke tests (gates)

### G.0 · Preflight automático — `deploy/verificar_host.py`

Os gates passados a código, para não se fazerem à mão nem arriscar imprimir
um segredo. **Só leitura:** não escreve ficheiros nem bases (SQLite em
`mode=ro`), não corre `sudo` nem nada que mude o systemd (allowlist de
`systemctl is-enabled|is-active|show|--failed`, `journalctl`, `timedatectl
show`), e **por omissão não faz nenhuma chamada remota** — a rede é opt-in
com `--rede`. Os tokens são lidos para memória e só saem booleanos e
contagens. Só stdlib: corre com o `python3` do sistema, como root (para ler
o journal e os sudoers), e **só da cópia root-owned**
`/root/mra-bootstrap/deploy/verificar_host.py` (D.3.0) — como root recusa
correr a cópia de `/opt/assistente/deploy/`, que o `assistente` pode
reescrever. Nenhum código que o `assistente` controla corre ou é importado
como root: o venv inteiro é dele, por isso os checks que precisam do python
do venv (versão, requirements importáveis) descem privilégios —
`runuser -u assistente -- .venv/bin/python -I -B -c …`, com ambiente mínimo e
cwd `/`; da árvore só se leem bytes. **Não abre bases SQLite**: cada base tem um único
módulo dono do seu SQL (gate `SqlNumSitioSo` do `test_assistente.py`) e o
preflight não é um deles — o conteúdo e a integridade do ledger e das bases
(G5, G9) verificam-se com os snippets abaixo.

| Modo | Quando | Cobre |
|---|---|---|
| `pre` | D.3.5, antes do go | D.1–D.3, E.2, SEG-01 (WARN) |
| `pre --rede` | F.2 | G2 |
| `pos --loja <slug>` | Depois do F.5 | G6, G7, G8 (lado do host), G10, G10b, G11 (último resultado), G14; existência e modos do ledger e das bases |
| `pos --loja <slug> --contrato-env LOJA_DIR,REGIME,DRY_RUN,AGENT_TOKEN,AGENTE_URL` | **Gate após integração M2-E Pass 2** (R1) | O contrato do env com as cinco chaves, e o `AGENTE_URL` da loja https pura |

O contrato do env **não está fixo no preflight**: lê o `CHAVES_ENV` (e os
`PASSOS`) do `provisionador.py` instalado no host, por `ast`, sem o importar.
Na base M2-C imprime `INFO contrato … LOJA_DIR,REGIME,DRY_RUN,AGENT_TOKEN`;
depois do M2-E tem de imprimir as cinco, e o `--contrato-env` dá FAIL se o
código instalado não for esse. Exit: `0` sem FAIL, `1` com FAIL, `2` uso
inválido ou fora de Linux. O preflight **não substitui** G0, G2/C4 no
control plane, G3/G4 (D1 e o journal de claim), G12/G13 nem os gates R —
esses continuam manuais.

Cada gate: comando → resultado esperado. Tudo read-only, salvo G12/G13, que
só voltam a disparar o provisionador (sem efeitos, por construção). Nos
snippets Python, os tokens são lidos para memória e **só se imprimem
booleanos e contagens**.

| Gate | Prova | Comando | Esperado |
|---|---|---|---|
| **G0** | Decisão SEG-01 | Registo (M.1) | Opção (a) ou (b) aprovada por um humano identificado, com data |
| **G1** | Config do host | E.2 (`stat`, `awk`, `grep`) | `assistente 600`, `43`, `0` |
| **G2** | DNS + TLS + rota + Worker + auth, **sem credencial** | `curl -sS -o /dev/null -w '%{http_code} %{content_type}\n' -X POST https://agente.mailreplyassistant.com/v1/provisioning/claim` | `401 application/json…` (sem Authorization o Worker responde 401 antes de qualquer leitura ou escrita). HTML ou 200 → rota errada (SPA no hostname de agente). Erro TLS/DNS → camada network |
| **G3** | Claim aceite | journal (F.4) + D1 (F.5) | `provisionador.claim` e depois `concluida estado=succeeded`; job `succeeded` com o `host_id` deste host |
| **G4** | Loja correta | `journalctl -u provisionador.service -o cat \| grep -o 'loja=[^ ]*' \| sort -u` | Só `loja=<slug>` e `loja=provisionador` (a etiqueta do processo) |
| **G5** | Ledger íntegro e completo | Snippet G5 | `integrity=ok`, uma tentativa `succeeded` com `ack_em`, os 6 passos com `ack_em`, zero `running` |
| **G6** | Marca de dono | `printf 'lojas/%s\n' <slug> \| cmp - /opt/assistente/estado/<slug>/loja.txt` | Sem output, exit 0 (igualdade byte a byte) |
| **G7** | Env da loja, escrito atomicamente | `stat -c '%U %a' env/<slug>.env`; `sudo -u assistente cut -d= -f1 env/<slug>.env \| head -5`; `sudo -u assistente grep -E '^(LOJA_DIR\|REGIME\|DRY_RUN)=' env/<slug>.env`; `ls -la env/ \| grep -c '\.tmp-'` | `assistente 600`; chaves no topo pela ordem do contrato; `LOJA_DIR=lojas/<slug>`, `REGIME=ensaio`, `DRY_RUN=true`; `0` temps órfãos. **Gate após integração M2-E Pass 2:** as cinco chaves `LOJA_DIR, REGIME, DRY_RUN, AGENT_TOKEN, AGENTE_URL`, e `AGENTE_URL` https pura |
| **G8** | Âmbito dos tokens | Snippet G8 + D1: `SELECT COUNT(*) FROM agent_tokens WHERE store_id = '<store_id>' AND revogado_em IS NULL` | `host_token_no_env_da_loja=False`, `agent_token_no_host_env=False`, `agent_token_noutros_envs=0`, `tokens_iguais=False`, forma válida; D1 → `1` |
| **G9** | Bases criadas e íntegras | Snippet G9 | `ok` para `assistente.db` e `descoberta.db` |
| **G10** | systemd esperado | `systemctl is-enabled provisionador.timer sincronizar@<slug>.timer`; `systemctl is-active provisionador.timer sincronizar@<slug>.timer`; `systemctl --failed --no-legend`; `systemctl list-unit-files 'assistente*@*' --no-legend` | `enabled enabled`; `active active`; nenhuma unit falhada; nenhuma unit `assistente*@<slug>` ativada (Fase 2 fora) |
| **G10b** | `sincronizar@` enquanto o `sincronizar.py` não existe | `systemctl show sincronizar@<slug>.service -p ConditionResult -p Result` | `ConditionResult=no`, `Result=success` (skip limpo). **Gate após integração M2-E Pass 2:** o `sincronizar.py` existe e o serviço corre com exit 0 — ver R2 |
| **G11** | Sem crash loop | `systemctl show provisionador.service -p Result -p ExecMainStatus`; `journalctl -u provisionador.service --since '-30 min' -o cat \| grep -c sem_trabalho` | `Result=success`, `ExecMainStatus=0`; uma invocação a cada ~2 min, todas `sem_trabalho` depois da conclusão |
| **G12** | Rerun não duplica nem estraga | Snapshot S (abaixo) → `systemctl start provisionador.service` → snapshot S outra vez | O journal diz `sem_trabalho`; os snapshots são idênticos |
| **G13** | Restart não destrói estado | Snapshot S → `systemctl restart provisionador.timer` (e, opcionalmente, `reboot`) → snapshot S | Idênticos; `sincronizar@<slug>.timer` continua `enabled` |
| **G14** | Logs sem tokens | Snippet G14 | `host_token_exato=0`, `agent_token_exato=0`, `forma_de_token=0` (qualquer valor >0 é FAIL até explicado) |
| **G15** | Isolamento entre lojas | Local: G6 (a marca de dono recusa outra `LOJA_DIR` sobre `estado/<slug>`). Control plane: `app/tests/` (token A nunca alcança B). **Gate após integração M2-E Pass 2** para a prova ao vivo com duas lojas | Ver M.1: **não** há isolamento ao nível do SO entre lojas no mesmo host |

**Snapshot S** (G12/G13):

```bash
cd /opt/assistente
sudo -u assistente sha256sum env/<slug>.env estado/<slug>/loja.txt
sudo find lojas/<slug> -type f -exec sha256sum {} + | sort -k2 | sha256sum
sudo -u assistente .venv/bin/python -c "
import sqlite3
c = sqlite3.connect('file:estado/.host/provisionador.db?mode=ro', uri=True)
print(c.execute('SELECT COUNT(*), MAX(atualizado_em) FROM tentativas').fetchone(),
      c.execute('SELECT COUNT(*) FROM passos').fetchone())"
```

(O `sha256sum` do env imprime o hash do ficheiro, não o conteúdo — um hash de
um ficheiro com 256 bits de segredo não revela o segredo.)

**Snippet G5 — ledger** (como `assistente`, read-only):

```bash
cd /opt/assistente && sudo -u assistente .venv/bin/python - <slug> <<'PY'
import sqlite3, sys
slug = sys.argv[1]
c = sqlite3.connect("file:estado/.host/provisionador.db?mode=ro", uri=True)
print("integrity=" + c.execute("PRAGMA integrity_check").fetchone()[0])
for t in c.execute("SELECT job_id, claim_nonce, estado, ack_em, falhas FROM tentativas "
                   "WHERE loja = ? ORDER BY criado_em", (slug,)):
    print("tentativa", t[0], t[1][:8], t[2], "ack" if t[3] else "SEM-ACK", "falhas=%d" % t[4])
    for p in c.execute("SELECT passo, feito_em IS NOT NULL, ack_em IS NOT NULL FROM passos "
                       "WHERE job_id = ? AND claim_nonce = ?", (t[0], t[1])):
        print("   ", p[0], "feito" if p[1] else "-", "ack" if p[2] else "SEM-ACK")
print("running=%d" % c.execute("SELECT COUNT(*) FROM tentativas WHERE estado='running'").fetchone()[0])
PY
```

**Snippet G8 — âmbito dos tokens** (só booleanos e contagens):

```bash
cd /opt/assistente && sudo -u assistente .venv/bin/python - <slug> <<'PY'
import pathlib, re, sys
slug = sys.argv[1]
forma = re.compile(r"[A-Za-z0-9_-]{43}")
def chaves(p):
    d = {}
    for l in pathlib.Path(p).read_text(encoding="utf-8").splitlines():
        l = l.strip()
        l = l[7:].lstrip() if l.startswith("export ") else l
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1)
            d[k.strip()] = v.strip().strip('"').strip("'")
    return d
host, loja = chaves("env/.host.env"), chaves(f"env/{slug}.env")
at, ht = loja.get("AGENT_TOKEN", ""), host.get("HOST_TOKEN", "")
print("agent_token_forma_valida", bool(forma.fullmatch(at)))
print("host_token_no_env_da_loja", "HOST_TOKEN" in loja or bool(ht and ht in pathlib.Path(f"env/{slug}.env").read_text(encoding="utf-8")))
print("agent_token_no_host_env", "AGENT_TOKEN" in host or bool(at and at in pathlib.Path("env/.host.env").read_text(encoding="utf-8")))
print("tokens_iguais", at == ht)
outros = [p for p in pathlib.Path("env").glob("*.env") if p.name not in (f"{slug}.env", ".host.env")]
print("agent_token_noutros_envs", sum(1 for p in outros if at and at in p.read_text(encoding="utf-8")))
PY
```

**Snippet G9 — bases**, pelos acessores read-only dos módulos donos
(`abrir_db_para_leitura`: `mode=ro`, nunca cria, nunca migra):

```bash
cd /opt/assistente && sudo -u assistente .venv/bin/python -B - <slug> <<'PY'
import sys
from pathlib import Path
from nucleo import registo
from descoberta import registo as descoberta
pasta = Path("estado") / sys.argv[1]
for abrir, nome in ((registo.abrir_db_para_leitura, "assistente.db"),
                    (descoberta.abrir_db_para_leitura, "descoberta.db")):
    con = abrir(pasta / nome)
    print(nome, con.execute("PRAGMA integrity_check").fetchone()[0])
    con.close()
PY
```

O snippet G5 lê o ledger diretamente em `mode=ro` porque, quando foi validado
num host real, o `nucleo/livro.py` não tinha um acessor de leitura (o
`livro.abrir()` cria/migra). O acessor já existe — `livro.abrir_para_leitura()`,
lacuna L12 fechada — mas o G5 **não mudou**: só se muda com nova validação.

**Snippet G14 — journal sem tokens:**

```bash
cd /opt/assistente && journalctl -u provisionador.service -u 'sincronizar@<slug>.service' --no-pager -o cat \
 | sudo -u assistente .venv/bin/python -c "
import re, sys
def val(p, k):
    for l in open(p, encoding='utf-8'):
        if l.strip().startswith(k + '='): return l.split('=', 1)[1].strip()
    return ''
texto = sys.stdin.read()
ht, at = val('env/.host.env', 'HOST_TOKEN'), val('env/<slug>.env', 'AGENT_TOKEN')
print('host_token_exato=%d' % (texto.count(ht) if ht else 0))
print('agent_token_exato=%d' % (texto.count(at) if at else 0))
print('forma_de_token=%d' % len(re.findall(r'[A-Za-z0-9_-]{43,}', texto)))"
```

### G.R · Gates após integração M2-E Pass 2

Não há comandos aqui para código que ainda não existe nesta base. Cada gate
diz **o que** tem de ficar provado; o **como** escreve-se contra o código
congelado do M2-E, antes do ensaio.

| Gate | O que tem de ficar provado |
|---|---|
| **R1** | Env da loja com as 5 chaves (`LOJA_DIR, REGIME, DRY_RUN, AGENT_TOKEN, AGENTE_URL`), pela ordem do contrato congelado, e `AGENTE_URL` https pura |
| **R2** | `sincronizar@<slug>.service` corre (já não é skip por `ConditionPathExists`), com exit 0 e sem crash loop |
| **R3** | Runtime state reportado: `store_runtime_state` tem a linha da loja, com `reportado_em` recente, `regime=ensaio` e `dry_run=1`; o dashboard mostra `online` |
| **R4** | Command poll seguro: sem comandos, o poll dá `204` e não há efeitos; o ledger de comandos do host (Pass 2) fica íntegro |
| **R5** | O processo de runtime não tem `HOST_TOKEN` no ambiente (`systemctl show sincronizar@<slug>.service -p Environment` e o código do Pass 2). **Isto não prova que o ficheiro seja ilegível** — ver M.1 |
| **R6** | Restart do runtime (`systemctl restart sincronizar@<slug>.timer`, reboot) não perde nem duplica estado |
| **R7** | G14 alargado ao journal do `sincronizar@<slug>` com o runtime a correr |
| **R8** | G15 ao vivo, com uma segunda loja de teste: o token da loja A recebe `404`/`403` sobre dados da B |

---

## H · PASS criteria

O M2-D é **PASS** se, e só se:

1. C0–C8 estão verificados e registados;
2. G0–G15 dão todos o resultado esperado;
3. R1–R7 passam contra o código congelado do M2-E (R8 é opcional para o
   M2-D e obrigatório antes da beta com duas lojas no mesmo host);
4. nenhum critério I se verificou em momento nenhum do ensaio (não só no
   fim);
5. a evidência L está recolhida.

## I · FAIL criteria

Qualquer um destes é **FAIL imediato** — parar, preservar evidência (L),
diagnosticar (J), e só depois decidir entre retry e rollback (K):

- `provisionador.config_invalida` ou exit 2 depois de E.2 validado;
- `provisionador.claim_invalido`, `provisionador.falhou`,
  `provisionador.orcamento_esgotado`, `provisionador.ledger_indisponivel`
  ou `provisionador.captura_falhou`;
- `provisionador.stale` na tentativa de teste (a tentativa morreu sem
  concluir);
- o host reclamar um job que **não** é o de teste (G4) — incidente, não só
  FAIL;
- job em D1 `failed`/`expired`, ou `succeeded` com outro `host_id`;
- G6 (marca de dono) diferente, ou G7 com modo ≠ 600, chave em falta ou temp
  órfão;
- `HOST_TOKEN` no env da loja, `AGENT_TOKEN` no `.host.env` ou noutro env, ou
  os dois tokens iguais;
- qualquer ocorrência de token no journal (G14 > 0 por explicar);
- `integrity_check` ≠ `ok` em qualquer base ou no ledger;
- qualquer unit `failed`, invocações repetidas com exit ≠ 0 depois da
  conclusão, ou uma unit `assistente*@<slug>` ativada;
- G12/G13 com snapshots diferentes;
- mais do que um `agent_tokens` ativo para a loja depois da conclusão.

---

## J · Diagnóstico por camada

O journal tem uma linha por acontecimento no formato
`<ts> | <evento> | loja=… job=… tentativa=<8 chars> …` (`nucleo/texto.log`).
Exit codes do provisionador: **0** concluída/stale/sem trabalho/ocupado,
**1** transporte/falha local/ledger/claim inválido, **2** config/auth.

| Camada | Sintoma | Evento / exit | Onde olhar | Causas típicas |
|---|---|---|---|---|
| **Config** | Nenhum request sai | `provisionador.config_invalida causa=…`, exit 2 | journal; E.2 | `.host.env` em falta/ilegível, token fora da forma, URL não https pura |
| **Auth** | Claim recusado | `provisionador.config onde=claim status=401\|403`, exit 2 | journal; D1 `hosts` | Token errado ou colado com espaços; host apagado de `hosts`; 403 = token de loja no lugar do de host |
| **Auth/pool** | `sem_trabalho` para sempre com o job `pending` | `provisionador.sem_trabalho`, exit 0 | D1: `hosts.pool` vs `provisioning_jobs.pool`, `available_at`, `expires_at` | Host registado noutro pool que não `beta`; job em recuo; job expirado (TTL 7 dias) |
| **Network** | Timeouts, DNS, TLS | `provisionador.transporte onde=…`, exit 1 | journal; G2; `getent hosts agente.mailreplyassistant.com` | Firewall outbound, DNS, trust store, relógio (TLS) |
| **Control plane** | 5xx/429 persistentes, 404 em rotas | `provisionador.transporte … status=5xx`; G2 ≠ 401 | Cloudflare (Worker logs); `wrangler d1 migrations list` | Migrations em falta (a 0003 parte o claim), rota mal configurada, deploy antigo |
| **Provisioning** | Passo falha | `provisionador.falha_local passo=… falhas=N` / `provisionador.falhou passo=…` | journal; snippet G5; D1 `provisioning_jobs.last_error` | Disco/permissões em `/opt/assistente`, marca de dono divergente, guardas do molde, `lojas/exemplo` em falta |
| **Provisioning (ledger)** | Aborta sem claim | `provisionador.ledger_indisponivel`, exit 1 | `ls -la estado/.host`; snippet G5 | Permissões, disco cheio, base alterada à mão |
| **systemd/sudo** | Falha no último passo | `falha_local passo=sincronizar_timer` (transitória) ou `falhou … helper: …` (determinística) | `sudo -l -U assistente`; D.3.3 (passos 5–6); `journalctl -t sudo` | Helper não instalado, sudoers em falta, cadeia não-root/escrita g/o/symlink, `systemctl enable` bloqueado pelo sandbox (ver N) |
| **systemd (timers)** | Nada corre | — | `systemctl list-timers provisionador.timer 'sincronizar@*'`; `systemctl status provisionador.service` | Timer não ativado; `network-online.target` nunca chega |
| **Runtime** | `sincronizar@` sem efeito | `ConditionResult=no` | `systemctl show sincronizar@<slug>.service` | Esperado nesta base (sem `sincronizar.py`). **Gate após integração M2-E Pass 2** para o resto |
| **Concorrência** | Invocação sai logo | `provisionador.ocupado`, exit 0 | `ls -la estado/.host/provisionador.lock`; `systemctl status` | Outra invocação em curso (normal); o `flock` morre com o processo |

---

## K · Rollback / cleanup (ensaio M2-D)

Princípios: **congelar → preservar evidência → revogar → mover (nunca apagar)
→ só a loja de teste**. O job `desprovisionar` da §7.2 não está implementado;
isto é a sua versão manual e só se aplica à loja de teste. Nada disto é
executado sem decisão humana registada.

1. **Congelar** (host, root):
   ```bash
   systemctl disable --now provisionador.timer
   systemctl disable --now sincronizar@<slug>.timer
   systemctl is-active provisionador.service    # esperar por inactive antes de continuar
   ```
2. **Preservar evidência** (L) **antes** de tocar em qualquer ficheiro:
   ```bash
   TS=$(date -u +%Y%m%dT%H%M%SZ); E=/root/m2d-evidencia-$TS; install -d -m 0700 "$E"
   journalctl -u provisionador.service -u 'sincronizar@<slug>.service' --no-pager -o short-iso > "$E/journal.txt"
   sudo -u assistente /opt/assistente/.venv/bin/python -c "import sqlite3; s=sqlite3.connect('file:/opt/assistente/estado/.host/provisionador.db?mode=ro',uri=True); d=sqlite3.connect('$E/provisionador.db'); s.backup(d)"
   ```
   Correr os snippets G5/G8/G14 e guardar a saída em `$E/`. O `env/<slug>.env`
   **não** entra na evidência (tem o token).
3. **Revogar o AGENT_TOKEN da loja de teste** em D1 (SQL manual, aprovado —
   lacuna L7):
   `UPDATE agent_tokens SET revogado_em = '<ISO agora>' WHERE store_id = '<store_id>' AND revogado_em IS NULL`.
   Verificar com o `COUNT` de G8 → `0`.
4. **Retirar os artefactos da loja** para quarentena (mesmo filesystem →
   `mv` atómico), como `assistente`:
   ```bash
   cd /opt/assistente && Q=estado/.abandonadas/<slug>-$TS
   sudo -u assistente mkdir -p "$Q"
   sudo -u assistente mv lojas/<slug> "$Q/lojas"
   sudo -u assistente mv estado/<slug> "$Q/estado"
   sudo -u assistente rm env/<slug>.env       # só DEPOIS do passo 3: o token já está revogado
   ```
   O env é o único ficheiro removido: guardar um segredo revogado não tem valor
   de evidência e mantém o risco.
5. **Não tocar** em `estado/.host/provisionador.db` (estado global do host; a
   cópia está na evidência), no `.host.env`, nas units nem no helper — o host
   continua pronto para um segundo ensaio.
6. **Control plane:** a loja e o job de teste ficam em D1 como estão — limpar
   D1 é decisão humana (lacuna L7). Para reensaiar, um job novo é criado pelo
   fluxo normal (recuperação §11.5 se o anterior estiver `failed`/`expired`);
   o claim desse job cunha um `AGENT_TOKEN` **novo**. Nunca reutilizar um
   token.
7. **HOST_TOKEN comprometido** (apareceu num log, num ecrã partilhado, num
   ticket): apagar a linha em `hosts` (é assim que se revoga — não há coluna
   de revogação), registar um host novo (C5), reescrever `.host.env` (E.2).

**Voltar ao estado pré-ensaio** (host dedicado ao ensaio, decisão humana):
passos 1–7, e depois `systemctl disable provisionador.timer`, remover as 4
units de `/etc/systemd/system` + `daemon-reload`, remover o helper e
`/etc/sudoers.d/mail-reply-assistant`, apagar a linha do host em D1. A árvore
`/opt/assistente` e o utilizador ficam, ou o host é reinstalado — não há
«unbootstrap» parcial a meio caminho.

---

## L · Evidence to retain

| Evidência | Como | Nunca incluir |
|---|---|---|
| Commit enviado | `git rev-parse HEAD` na máquina de envio | — |
| Hashes | `sha256sum` das 4 units instaladas, do helper, de `provisionador.py`, e snapshot S antes/depois | Conteúdo de `env/*.env` |
| Journal | `journalctl … -o short-iso` do provisionador (e do `sincronizar@<slug>`) | — (G14 prova que não tem tokens) |
| Ledger | Cópia por backup API (K.2) + saída do snippet G5 | — (o ledger não tem tokens por desenho) |
| IDs não sensíveis | `host_id`, `store_id`, `job_id`, os 8 primeiros chars do `claim_nonce`, `slug` | `HOST_TOKEN`, `AGENT_TOKEN`, token de convite, hashes de tokens |
| D1 | Linhas de `provisioning_jobs`, `hosts` (sem `token_hash`), `COUNT` de `agent_tokens`, `audit_log` com `acao LIKE 'provisionamento.%'` para a loja | `token_hash`, `payload` completo |
| Timestamps | Início/fim de cada fase, em UTC | — |
| Outputs dos gates | Texto de G1–G15 (e R1–R8) | — |
| Screenshots | Só o dashboard com `runtime` da loja (R3), se ajudar | Consolas com tokens |

---

## M · Security checks

### M.1 · DECISÃO DE SEGURANÇA PRÉ-M2-D — SEG-01: mesmo UID para host e lojas

**Boundary atual, exato:**

- `env/.host.env` (com o `HOST_TOKEN`) é modo 600, dono `assistente`;
- o `provisionador.service` corre como `User=assistente`;
- o `sincronizar@.service` (runtime por loja, M2-E) também corre como
  `User=assistente`, com `ReadWritePaths=/opt/assistente`, e as units da
  Fase 2 (`assistente*@`) idem;
- logo, **qualquer processo de runtime de loja consegue tecnicamente abrir e
  ler `env/.host.env`** (e o env de qualquer outra loja), mesmo que o
  `HOST_TOKEN` nunca esteja no `Environment=` do serviço nem no ficheiro da
  loja. O que hoje separa os segredos é **disciplina de código** (cada
  processo só lê o seu ficheiro: `ENV_FILE`, `carregar_config_host`), não uma
  fronteira do SO.

Este documento **não afirma** que o `HOST_TOKEN` é inacessível ao runtime.
Enquanto os dois correrem com o mesmo UID, não é.

**Gate G0 — decisão humana, registada antes do ensaio real:**

- **(a)** aceitar conscientemente este boundary para a beta (com o risco
  escrito: um runtime comprometido ou com um bug de leitura de ficheiros
  obtém o `HOST_TOKEN`, que reclama jobs do pool e recebe `AGENT_TOKEN`s de
  lojas novas); **ou**
- **(b)** separar o acesso ao segredo host-level antes do ensaio (por
  exemplo, UID próprio para o provisionador ou credencial entregue ao serviço
  pelo systemd) — trabalho de desenho à parte, fora desta branch.

Registo: quem aprovou, data, opção, âmbito, referência. Sem registo, o M2-D
não arranca.

**Registado a 2026-09-29: opção (a)**, só para a beta — ver
[a decisão](../decisoes/2026-09-29-seg-01-mesmo-uid-na-beta.md).

### M.2 · Checklist

- [ ] G0 registado.
- [ ] `HOST_TOKEN` só em `env/.host.env` (G1, G8); nunca em argv, histórico
      (E.2), logs (G14), ledger ou envs de loja.
- [ ] `AGENT_TOKEN` só em `env/<slug>.env` da loja certa (G8), e um único
      token ativo em D1.
- [ ] Marca de dono exata (G6).
- [ ] Modos: `.host.env` 600, `env/<slug>.env` 600, `env/` 700, ledger 600,
      `estado/.host` 700.
- [ ] Escrita atómica: nenhum `.*.tmp-*` órfão em `env/`, `estado/<slug>/`,
      `lojas/<slug>/`.
- [ ] Helper e cadeia root-owned, sem escrita g/o, sem symlinks, byte a byte
      iguais a `deploy/ativar-sincronizar.sh` (D.3.3, passo 5).
- [ ] sudoers: `assistente` só pode correr o helper (D.3.3, passo 6).
- [ ] Hostname de agente só serve `/v1/*` (C4, G2).
- [ ] Nenhuma porta inbound nova (`ss -ltn` = só SSH).
- [ ] Nenhuma unit `assistente*@<slug>` e nenhum segredo de cliente no env da
      loja.
- [ ] O host legacy da Tripat3s não foi tocado.

---

## N · Baselines Windows-dev que NÃO se aplicam ao host Linux

O desenvolvimento e os testes correram em Windows. Estas diferenças
significam que o M2-D é a **primeira prova real** de várias garantias:

| Baseline Windows | No host Linux |
|---|---|
| Checkout com `core.autocrlf=true` (CRLF no disco) | O `git archive` aplica a conversão do checkout: sem atributo, envia CRLF (verificado nesta máquina, Git 2.44 com `autocrlf=true` no gitconfig do sistema). Os `*.sh` e as units de `deploy/` têm `eol=lf` no `.gitattributes` e saem sempre em LF; os `.py` e o resto podem sair em CRLF (o Python tolera). Tamanhos/hashes medidos no disco do Windows não servem de referência |
| `loja.txt` com `dono + \r\n` aceite como exceção legada (writer antigo em Windows) | O provisionador só escreve LF; G6 exige `lojas/<slug>\n` exato |
| Lock com `msvcrt.locking` | `fcntl.flock` (o ramo real no host) |
| `chmod` best-effort (ACL da conta) — testes de modos POSIX com `skipIf(os.name == "nt")` | Os modos 600/700 são reais e são gate (G7, M.2) — nunca antes provados neste SO |
| Testes de symlink saltados no Windows | O pre-check `lstat` do helper corre a sério pela primeira vez |
| `deploy/agendar-windows.ps1`, `deploy/correr.ps1`, Task Scheduler | systemd; os `.ps1` não se usam |
| `.venv/Scripts/python.exe` | `/opt/assistente/.venv/bin/python` |
| Sem sandbox de serviço | `ProtectSystem=strict`, `PrivateTmp`, `ProtectHome` etc. O `provisionador.service` corre `sudo -n` → helper → `systemctl enable --now` **dentro** desse sandbox: combinação nunca exercitada; G10 e o passo `sincronizar_timer` são a prova |
| Sem `network-online.target` | As units dependem dele — confirmar que o wait-online está ativo |

---

## O · Pausa da loja (M2-F)

O que `pausar`/`retomar` fazem num host, para quem o inspeciona. O contrato é
[`app/CONTRATO-API.md` §«Pausar e retomar»](../../app/CONTRATO-API.md); o
código é `nucleo/pausa.py` e os executores do `sincronizar.py`.

- **O estado é uma marca:** `/opt/assistente/estado/<slug>/pausada`
  (`assistente`, conteúdo `pausada\n`). Existe → pausada; ausente → a
  trabalhar. Escrita e apagada **só** pelo `sincronizar@<slug>` (executores
  `pausar`/`retomar`), nunca à mão — uma marca criada ou apagada à mão
  diverge do comando que o dashboard mostra.
- **O que NÃO muda:** `env/<slug>.env`, `lojas/<slug>/`, o regime, o
  `DRY_RUN`, as bases, as units e os timers. Nenhum `systemctl` corre (o
  `sincronizar@` não tem privilégios). Pausar não desprovisiona.
- **Quem respeita a marca:** `assistente@`, `assistente-aquecer@`,
  `assistente-perguntas@` e `assistente-ciclo@` saem com 0 e uma linha
  `pausada ferramenta=<…>` no journal, sem abrir a base nem a rede; a
  `assistente-manutencao@` continua. Uma loja em «0 · Configurada» (só o
  `sincronizar@`, como no ensaio M2-D) não tem trabalho agendado — a marca
  só muda o que reporta.
- **O relato:** o `situacao/1` traz `pausada`; o `sincronizar@` só pede
  comandos numa invocação cujo relato foi aceite, e volta a reportar logo a
  seguir a aplicar um. No journal: `sincronizar.confirmado` (com o
  `command_id`) seguido de `sincronizar.estado`; `sincronizar.comandos_adiados`
  quando o relato não foi aceite.

Inspeção (só leitura, root):

```bash
ls -l /opt/assistente/estado/<slug>/pausada 2>/dev/null || echo "sem marca (a trabalhar)"
journalctl -u 'sincronizar@<slug>.service' --since -15min --no-pager -o short-iso
```

**Levar o M2-F a um host que já passou o GO é a lacuna L13** (abaixo): o
runtime deste documento não tem `nucleo/pausa.py` nem os executores, e o
`preparar-host.sh` recusa correr depois do GO. Nenhum procedimento de
atualização geral está aprovado. **Exceção única:** o `beta-1` foi atualizado a
2026-10-01 por um procedimento de uma só vez (aprovado por João Carvalho,
«GO L13 beta-1 v5», âmbito exclusivo a esse host, Worker `12f69b1` e runtime
`3829e4c`) e o E2E real passou. Não é um mecanismo de release.

### O.1 · Armadilhas ao atualizar o runtime de um host (aprendidas no L13)

Host de referência: Ubuntu 26.04, uutils coreutils 0.10, sudo-rs, systemd 259.

- **EOL do tar:** `git archive` a partir do Windows com `* text=auto` dá CRLF;
  usar `git -c core.autocrlf=false -c core.eol=lf archive` e comparar o SHA256
  do tar com o esperado antes de o enviar.
- **`sha256sum -c` e o diretório corrente:** o manifesto tem caminhos
  relativos; correr sempre dentro da pasta de evidência.
- **`sync` (uutils):** `sync FICHEIRO` abre o ficheiro e faz o `sync()` global;
  não assumir a semântica GNU (`-f`/`-d`). Provar a capacidade em vez de
  comparar versões.
- **`systemctl show` rejeita nomes de template** (`sincronizar@.service`) no
  systemd 259: usar o nome da instância (`sincronizar@<slug>.timer`) e hash do
  `FragmentPath` e dos `DropInPaths`.
- **Enablement:** a fonte de verdade é `systemctl is-enabled` (disco; `enabled`
  e `static` rc 0, `disabled` rc 1). `show -p UnitFileState` fica **stale**
  depois de `enable`/`disable --no-reload` até haver `daemon-reload`.
- **sudo-rs** tem diferenças de ambiente e de sintaxe face ao sudo clássico:
  testar cada forma de invocação com o binário real do host.
- **Migrations D1:** o procedimento tem de aceitar «já aplicada e validada»
  como estado de partida (idempotente), não só «por aplicar».

---

## Lacunas e decisões

Estado a 2026-09-29, depois do ensaio M2-D fechado num host real. A evidência
de cada fecho está no
[work log](../project-memory/work-logs/2026-09-29-m2-d-host-bootstrap.md).

### Fechadas

| # | Lacuna | Como fechou |
|---|---|---|
| **SEG-01** | Mesmo UID para provisionador e runtime (M.1) | **Decidido a 2026-09-29: (a)** aceite para a beta; separar UIDs é hardening pós-beta — [decisão](../decisoes/2026-09-29-seg-01-mesmo-uid-na-beta.md) (G0) |
| L1 | Não havia ferramenta para emitir o convite (`criarClaim()` sem caller fora dos testes) | `app/scripts/emitir-convite.mjs` (fluxo C7 do `app/README.md`). No ensaio, o job de teste nasceu pelo ciclo de recuperação canónico da loja de teste (passo «Loja» → `provisionamento.job_recriado`), sem SQL em `provisioning_jobs` |
| L2 | Rota `agente.mailreplyassistant.com/v1/*` + DNS por configurar | Rota path-qualified e DNS proxied em produção, Worker M2 deployado; C4 e G2 → `401` JSON |
| L3 | Estado real das migrations na APP D1 desconhecido | C2: `d1_migrations` 0001–0005, nenhuma pendente |
| L4 | O bootstrap único do host (`deploy/preparar-host.sh` + `deploy/enviar-referencia.sh`, D.3) nunca tinha corrido num host real | Corrido a 2026-09-29 (Ubuntu 26.04.1, `7bdc652`): D.3.1/D.3.3 verdes, `pre` e `pre --rede` PASS |
| L5 | BETA-ARCHITECTURE §7.2 dizia «Timers e units: `deploy/instalar-loja.sh`, via sudoers»; o código (M2-C) usa o helper `ativar-sincronizar` só para `sincronizar@` | Linha «Timers e units» da §7.2 corrigida a 2026-10-05 (o código manda): Fase 1 = só `sincronizar@<loja>.timer`, pelo helper root-owned com regra sudoers fixa (`HELPER_SINCRONIZAR` e E.6 em `provisionador.py`, `deploy/ativar-sincronizar.sh`, `deploy/preparar-host.sh`); Fase 2 = `deploy/instalar-loja.sh`. Coerente com o parágrafo «Duas fases». Verificado por leitura do código, sem execução |
| L9 | Resposta de claim perdida — risco aceite (~35 min) | Risco aceite, sem ação; não ocorreu no ensaio (claim e conclusão em 3 s) |
| L10 | `ProtectSystem=strict` + `sudo` + `systemctl enable` nunca exercitados juntos | O passo `sincronizar_timer` correu pelo helper via `sudo` e o G10 deu os dois timers `enabled`/`active`, sem units falhadas (também depois de reboot) |
| L11 | Tudo o que é Pass 2 por revalidar contra o código congelado | R1–R7 PASS contra o freeze `8ca1760` ([decisão](../decisoes/2026-09-29-freeze-m2-e.md)); a R8 continua aberta (abaixo) |
| L12 | O `nucleo/livro.py` não tinha acessor read-only (ao contrário do `nucleo/registo.py` e do `descoberta/registo.py`) | Fechada a 2026-10-05: `abrir_para_leitura()` em `nucleo/livro.py` (`mode=ro`; nunca cria, migra nem escreve; recusa com `ErroLivro` base inexistente, não-SQLite, de outra estrutura, sem versão do esquema ou vazia, pelo mesmo pré-exame do `abrir()`) e os testes `test_leitura_*` em `test_provisionador.py` (classes `Livro` e `LivroCaminhoComCaracteresDeUri`). Verificada por leitura do código e dos testes, sem execução; o procedimento G5 não foi alterado (continua o validado no host real) |

### Abertas

| # | Lacuna | Porque importa | Decisão necessária |
|---|---|---|---|
| **R8** | G15 ao vivo com uma segunda loja de teste (o token da loja A recebe `404`/`403` sobre dados da B) | Não bloqueia o M2-D (opcional pelos critérios H), mas **bloqueia pôr uma segunda loja no mesmo host** | Correr a R8 antes da segunda loja num host |
| L6 | O job `desprovisionar` (§7.2) não está implementado | O rollback K é manual | Aceitar o rollback manual para a beta (no ensaio o rollback não foi preciso; a aceitação não está registada) |
| L7 | Revogar `AGENT_TOKEN`, apagar hosts e limpar a loja/job de teste em D1 só por SQL manual | Ações sobre a base de produção | Quem aprova e executa; destino da loja de teste em D1. No ensaio, cada SQL manual (revogar um `HOST_TOKEN` pré-GO; passar o job M1 vencido a `expired`, com audit) teve aprovação humana caso a caso |
| L8 | Pool `beta` partilhado: o host reclama qualquer job `pending` | Um host de ensaio podia provisionar uma loja real | C6 obrigatório (aplicado no ensaio); ou pool dedicado ao ensaio (implica criar o job nesse pool — hoje só `POOL_PADRAO`) |
| L13 | Não há forma suportada de atualizar o runtime de um host depois do GO: o `preparar-host.sh` é só pré-GO (D.3) | O runtime corre de uma árvore gravável pelo `assistente`, que nenhuma sequência de verificações prova estável; um host em produção fica no código do seu bootstrap. O E2E real do M2-F no `beta-1` só foi possível por exceção única, a 2026-10-01 (secção O); **a lacuna geral continua aberta** | Pós-beta: releases imutáveis root-owned (uma pasta por release, só leitura para o `assistente`), com publicação e troca controladas (ex.: symlink `current` trocado por root com o runtime parado) — desenho à parte, não aprovado |

## Related

- [Como acrescentar uma loja](como-acrescentar-uma-loja.md) — a Fase 2
  (instalar-loja.sh) e a operação corrente
- [BETA-ARCHITECTURE §7.2](../architecture/BETA-ARCHITECTURE.md) — o
  provisionamento em duas fases
- [`app/CONTRATO-API.md`](../../app/CONTRATO-API.md) — claim, passos,
  resultado, leases e retry
- [`app/README.md`](../../app/README.md) — migrations e ordem de deploy do
  control plane
