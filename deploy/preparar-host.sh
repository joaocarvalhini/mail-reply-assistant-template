#!/bin/bash
# Bootstrap único de um host de provisionamento novo (M2-D). Corre NO host,
# como root, e prepara-o até ao ponto em que falta só o env/.host.env e o
# preflight — sem nunca disparar provisioning.
#
#   bash /root/mra-bootstrap/deploy/preparar-host.sh base       # antes do 1.º enviar.sh
#   bash /root/mra-bootstrap/deploy/preparar-host.sh instalar   # depois do enviar.sh
#
# O caminho completo está em docs/template/como-preparar-um-host.md (D.3).
#
# De ONDE corre, e porquê: de uma cópia root-owned, posta pelo operador fora
# da árvore da aplicação (/root/mra-bootstrap, a partir do `git archive` do
# mesmo commit que o enviar.sh envia). A /opt/assistente pertence ao
# `assistente` — o enviar.sh faz `chown -R` — e root nunca executa nem copia
# para sítios privilegiados um ficheiro que esse utilizador possa reescrever:
# um runtime comprometido que editasse deploy/provisionador.service (User=root)
# ou este script ganhava root no bootstrap seguinte. Por isso o helper, o
# sudoers e as units saem da cópia root-owned, e a árvore só serve para
# confirmar que as duas vêm do mesmo commit.
#
# `base`     — SO, systemd, pacotes, Python >= 3.12, utilizador/grupo
#              `assistente`, /opt/assistente. É o que o enviar.sh precisa para
#              conseguir fazer o `chown -R`.
# `instalar` — tudo o de `base`, e depois: código presente e do mesmo commit,
#              env/ estado/ estado/.host, venv e requirements, helper
#              privilegiado, sudoers mínimo, as 4 units, daemon-reload e a
#              verificação do estado final.
#
# O que isto NUNCA faz, por construção:
#
#   - ativar o provisionador.timer (nem o serviço, nem nenhuma instância
#     sincronizar@). O GO é o passo F.3 do runbook, depois do control plane;
#     o systemctl passa por uma allowlist sem enable/start/restart;
#   - ler, escrever ou receber segredos: não aceita argumentos além do modo;
#     o env/.host.env é escrito à mão (E.2) e aqui só se olha para dono e
#     modo, nunca para o conteúdo;
#   - escrever como root dentro de /opt/assistente: o que lá se cria ou
#     corrige corre como `assistente` (runuser), exceto a própria pasta, que
#     nasce num /opt root-owned;
#   - apagar: nem dados, nem estado, nem bases, nem o ledger, nem utilizadores.
#     Uma divergência perigosa (symlink, dono errado, venv partido, sudoers
#     editado à mão) pára com a correção por escrito, e nada mais é feito.
#
# Idempotente: reexecutar converge (instala o que falta, atualiza o que o
# commit mudou) e não mexe no que já está certo. Num host já em produção —
# provisionador.timer enabled por um GO anterior — também não desliga nada.
#
# Alvo: Debian-like com systemd (na prática Debian 13 ou Ubuntu 24.04 LTS);
# /bin/bash e /bin/systemctl têm de existir (é o que o helper usa).

set -euo pipefail
umask 022
# Antes do `cd /`: um caminho relativo na invocação resolve-se a partir daqui.
AQUI="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd /
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH LC_ALL=C

# ── O que o host deve ter (paridade com verificar_host.py, provada nos testes)
RAIZ=/opt/assistente
UTILIZADOR=assistente
HELPER=/usr/local/libexec/mail-reply-assistant/ativar-sincronizar
SUDOERS=/etc/sudoers.d/mail-reply-assistant
REGRA_SUDOERS='assistente ALL=(root) NOPASSWD: /usr/local/libexec/mail-reply-assistant/ativar-sincronizar'
DIR_UNIDADES=/etc/systemd/system
UNIDADES=(provisionador.service provisionador.timer sincronizar@.service sincronizar@.timer)
PACOTES=(python3 python3-venv sudo ca-certificates curl tar)
PYTHON_MINIMO=3.12
SYSTEMD_MINIMO=244

# ── Saída ────────────────────────────────────────────────────────────────────
passo() { echo; echo "== $* =="; }
ok() { echo "  ok     $*"; }
feito() { echo "  feito  $*"; }
aviso() { echo "  AVISO  $*"; }
falhar() {
  echo >&2
  echo "FALHOU: $*" >&2
  echo "Nada mais foi feito. Corrigir e voltar a correr: o bootstrap é idempotente." >&2
  exit 1
}

uso() {
  echo "uso: bash <cópia root-owned>/deploy/preparar-host.sh base|instalar" >&2
  exit 2
}

# Um só argumento, e só um destes dois. Nada de flags nem valores: um segredo
# em argv fica no `ps` e no histórico da shell.
[ "$#" -eq 1 ] || uso
case "$1" in
  base|instalar) MODO="$1" ;;
  *) uso ;;
esac

# ── Primitivas ───────────────────────────────────────────────────────────────

# lstat de um componente que só root pode escrever: não é symlink, é do tipo
# pedido, pertence a root e não é escrito por group/other. O mesmo pre-check
# que o provisionador faz ao helper antes de qualquer sudo.
componente_root() {  # <caminho> <f|d>
  local c="$1" tipo="$2" dono modo
  if [ -L "$c" ]; then falhar "$c é um symlink"; fi
  case "$tipo" in
    f) [ -f "$c" ] || falhar "$c não é um ficheiro regular" ;;
    d) [ -d "$c" ] || falhar "$c não é um diretório" ;;
  esac
  dono="$(stat -c %u -- "$c")"
  modo="$(stat -c %a -- "$c")"
  [ "$dono" = 0 ] || falhar "$c não pertence a root"
  if (( 8#$modo & 8#022 )); then
    falhar "$c é escrito por group/other (modo $modo)"
  fi
}

# Uma escrita root num diretório root-only, atómica: quem lê o destino (o
# sudo, o systemd) nunca vê um ficheiro a meio. O temporário começa por '.',
# que o sudo e o systemd ignoram.
instalar_root() {  # <origem> <destino> <modo>
  local origem="$1" destino="$2" modo="$3" tmp
  tmp="$(dirname -- "$destino")/.$(basename -- "$destino").novo"
  rm -f -- "$tmp"
  install -m "$modo" -o root -g root -- "$origem" "$tmp"
  mv -f -- "$tmp" "$destino"
}

# Tudo o que se escreve dentro da árvore da aplicação corre como o dono dela.
como_app() { runuser -u "$UTILIZADOR" -- "$@"; }

# Uma pasta da aplicação: criada como `assistente` se faltar; se existir, tem
# de ser um diretório verdadeiro desse utilizador. Com impor=sim, o modo
# converge (apertar um modo nunca estraga nada).
pasta_da_app() {  # <caminho> <modo> <sim|nao>
  local c="$1" modo="$2" impor="$3" atual
  if [ -L "$c" ]; then falhar "$c é um symlink"; fi
  if [ ! -e "$c" ]; then
    como_app mkdir -m "$modo" -- "$c"
    feito "$c criada ($modo)"
  fi
  [ -d "$c" ] || falhar "$c não é um diretório"
  [ "$(stat -c %U -- "$c")" = "$UTILIZADOR" ] \
    || falhar "$c não pertence a $UTILIZADOR. Rever à mão: não se muda o dono de estado que já existe."
  atual="$(stat -c %a -- "$c")"
  if [ "$impor" = sim ] && [ "$atual" != "$modo" ]; then
    como_app chmod "$modo" -- "$c"
    feito "$c: modo $atual -> $modo"
  else
    ok "$c ($atual)"
  fi
}

# Um ficheiro com segredos ou estado do provisionador: nunca criado nem
# corrigido aqui (não é deste script), só verificado. 1 = ainda não existe.
verificar_secreto() {  # <caminho>
  local c="$1" modo
  if [ ! -e "$c" ] && [ ! -L "$c" ]; then return 1; fi
  if [ -L "$c" ] || [ ! -f "$c" ]; then
    falhar "$c não é um ficheiro regular (ou é symlink). Rever à mão."
  fi
  [ "$(stat -c %U -- "$c")" = "$UTILIZADOR" ] || falhar "$c não pertence a $UTILIZADOR"
  modo="$(stat -c %a -- "$c")"
  [ "$modo" = 600 ] \
    || falhar "$c com modo $modo. Corrigir com: chmod 600 $c — e avaliar se o conteúdo foi exposto (runbook K.7)."
  ok "$c (600)"
  return 0
}

# O único caminho para o systemctl: só leitura e daemon-reload. Nada que
# ative, arranque, pare ou reinicie — o GO não é deste script.
sc() {
  case "${1:-}" in
    daemon-reload|is-enabled|is-active|show|list-units) ;;
    *) falhar "interno: 'systemctl ${1:-}' está fora da allowlist do bootstrap" ;;
  esac
  /bin/systemctl "$@"
}

versao_ok() {  # <atual> <mínima>  (x.y)
  [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -1)" = "$2" ]
}

# ── 0 · quem, e de onde ──────────────────────────────────────────────────────
passo "0 · root e cópia root-owned"
[ "$(id -u)" -eq 0 ] || falhar "correr como root (sudo bash .../preparar-host.sh $MODO)"
case "$AQUI/" in
  "$RAIZ"/*)
    falhar "este script está dentro de $RAIZ, que o $UTILIZADOR pode reescrever. Correr a partir da cópia root-owned (runbook D.3.0)." ;;
esac
componente_root "$AQUI/preparar-host.sh" f
c="$AQUI"
while :; do
  componente_root "$c" d
  [ "$c" = / ] && break
  c="$(dirname -- "$c")"
done
ok "a correr de $AQUI (root-owned, sem symlinks, sem escrita g/o)"

# ── 1 · SO e systemd ─────────────────────────────────────────────────────────
passo "1 · SO e systemd"
[ -r /etc/os-release ] || falhar "/etc/os-release em falta"
familia=" $(sed -n 's/^ID=//p; s/^ID_LIKE=//p' /etc/os-release | tr -d '"' | tr '\n' ' ') "
case "$familia" in
  *" debian "*|*" ubuntu "*) ok "SO Debian-like:$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release | tr -d '"' | sed 's/^/ /')" ;;
  *) falhar "SO não é Debian-like (ID/ID_LIKE:$familia)" ;;
esac
[ -x /bin/bash ] && [ -x /bin/systemctl ] \
  || falhar "/bin/bash e /bin/systemctl têm de existir (o helper usa esses caminhos absolutos)"
[ -d /run/systemd/system ] || falhar "o systemd não é o init deste host"
versao_systemd="$(/bin/systemctl --version | awk 'NR==1 {print $2}')"
[ -n "$versao_systemd" ] && [ "$versao_systemd" -ge "$SYSTEMD_MINIMO" ] 2>/dev/null \
  || falhar "systemd ${versao_systemd:-?} < $SYSTEMD_MINIMO"
ok "systemd $versao_systemd"

# ── 2 · pacotes ──────────────────────────────────────────────────────────────
passo "2 · pacotes"
faltam=()
for p in "${PACOTES[@]}"; do
  if [ "$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null || true)" != "install ok installed" ]; then
    faltam+=("$p")
  fi
done
if [ "${#faltam[@]}" -gt 0 ]; then
  DEBIAN_FRONTEND=noninteractive apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${faltam[@]}"
  feito "instalados: ${faltam[*]}"
else
  ok "${PACOTES[*]}"
fi
for cmd in runuser useradd visudo sudo install stat cmp; do
  command -v "$cmd" >/dev/null || falhar "comando '$cmd' em falta"
done

# ── 3 · Python ───────────────────────────────────────────────────────────────
passo "3 · Python"
PYTHON_SISTEMA="$(command -v python3)" || falhar "python3 em falta"
versao_python="$("$PYTHON_SISTEMA" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
versao_ok "$versao_python" "$PYTHON_MINIMO" \
  || falhar "python3 $versao_python < $PYTHON_MINIMO (o Debian 12 traz 3.11 e não serve)"
"$PYTHON_SISTEMA" -c 'import ensurepip, venv' 2>/dev/null \
  || falhar "o python3 não tem venv/ensurepip (pacote python3-venv)"
ok "$PYTHON_SISTEMA $versao_python com venv"

# ── 4 · utilizador e grupo ───────────────────────────────────────────────────
passo "4 · utilizador $UTILIZADOR"
if linha="$(getent passwd "$UTILIZADOR")"; then
  IFS=: read -r _ _ uid gid _ casa shell <<< "$linha"
  [ "$uid" != 0 ] || falhar "o $UTILIZADOR tem UID 0"
  gid_grupo="$(getent group "$UTILIZADOR" | cut -d: -f3 || true)"
  [ -n "$gid_grupo" ] && [ "$gid" = "$gid_grupo" ] \
    || falhar "o grupo primário do $UTILIZADOR não é o grupo $UTILIZADOR"
  ok "$UTILIZADOR existe (uid $uid)"
  case "$shell" in
    */nologin|*/false) ;;
    *) aviso "o $UTILIZADOR tem shell de login ($shell); o esperado é /usr/sbin/nologin" ;;
  esac
  [ "$casa" = "$RAIZ" ] || aviso "a home do $UTILIZADOR é $casa, não $RAIZ"
else
  if getent group "$UTILIZADOR" >/dev/null; then
    falhar "o grupo $UTILIZADOR existe sem o utilizador. Rever à mão antes de criar o utilizador."
  fi
  useradd --system --user-group --home-dir "$RAIZ" --no-create-home \
          --shell /usr/sbin/nologin "$UTILIZADOR"
  feito "utilizador e grupo $UTILIZADOR criados (sistema, sem login)"
fi
# Um grupo a mais (sudo, adm, docker…) dava ao runtime da loja mais do que o
# helper. O sudoers mínimo só é mínimo se não houver outra porta.
grupos="$(id -nG "$UTILIZADOR")"
[ "$grupos" = "$UTILIZADOR" ] \
  || falhar "o $UTILIZADOR pertence a mais grupos do que o seu ($grupos). Rever: gpasswd -d $UTILIZADOR <grupo>"

# ── 5 · a árvore da aplicação ────────────────────────────────────────────────
passo "5 · $RAIZ"
componente_root "$(dirname -- "$RAIZ")" d
if [ -L "$RAIZ" ]; then falhar "$RAIZ é um symlink"; fi
if [ ! -e "$RAIZ" ]; then
  install -d -o "$UTILIZADOR" -g "$UTILIZADOR" -m 0750 -- "$RAIZ"
  feito "$RAIZ criada (750)"
fi
[ -d "$RAIZ" ] || falhar "$RAIZ não é um diretório"
[ "$(stat -c %U -- "$RAIZ")" = "$UTILIZADOR" ] \
  || falhar "$RAIZ existe e não pertence a $UTILIZADOR — pode ser outra instalação. Rever à mão."
modo_raiz="$(stat -c %a -- "$RAIZ")"
if (( 8#$modo_raiz & 8#002 )); then falhar "$RAIZ é escrita por other (modo $modo_raiz)"; fi
# A allowlist do enviar.sh nunca os envia: se estão cá, vieram de deploys
# antigos e podem ser de outro cliente. Um host assim não é um host novo.
for resto in docs website documentos; do
  if [ -e "$RAIZ/$resto" ] || [ -L "$RAIZ/$resto" ]; then
    falhar "$RAIZ/$resto existe: isto não é um host novo (restos de deploys antigos, possivelmente de outro cliente). Rever à mão."
  fi
done
ok "$RAIZ ($UTILIZADOR, $modo_raiz)"

if [ "$MODO" = base ]; then
  cat <<FIM

Base pronta. A seguir, da máquina da agência, na raiz do checkout do commit
que foi posto em $AQUI:

  SERVIDOR=root@<ip-do-host> LOJA_DIR=lojas/exemplo deploy/enviar.sh

e depois, aqui:

  bash $AQUI/preparar-host.sh instalar
FIM
  exit 0
fi

# ── 6 · o código enviado, e do mesmo commit ─────────────────────────────────
passo "6 · código em $RAIZ"
for f in provisionador.py requirements.txt nucleo/livro.py lojas/exemplo/loja.toml \
         deploy/verificar_host.py; do
  [ -f "$RAIZ/$f" ] && [ ! -L "$RAIZ/$f" ] \
    || falhar "$RAIZ/$f em falta — o enviar.sh ainda não correu (ver o fim de 'base')"
done
ok "código presente"
# A cópia root-owned e a árvore têm de ser o mesmo commit: o verificar_host.py
# compara as units e o helper instalados com os de $RAIZ/deploy.
for f in "${UNIDADES[@]}" ativar-sincronizar.sh preparar-host.sh; do
  componente_root "$AQUI/$f" f
  arvore="$RAIZ/deploy/$f"
  [ -f "$arvore" ] && [ ! -L "$arvore" ] || falhar "$arvore em falta ou symlink"
  cmp -s -- "$AQUI/$f" "$arvore" \
    || falhar "deploy/$f difere entre $AQUI e $RAIZ: a cópia e o envio são de commits diferentes (ou alguém mexeu). Repor os dois a partir do mesmo commit."
done
ok "$AQUI e $RAIZ/deploy são o mesmo commit"

# ── 7 · pastas da aplicação e o que o provisionador já lá deixou ─────────────
passo "7 · env/, estado/, estado/.host"
pasta_da_app "$RAIZ/env" 700 sim
pasta_da_app "$RAIZ/estado" 750 nao
pasta_da_app "$RAIZ/estado/.host" 700 sim
# O ledger nasce pelo provisionador (nucleo/livro.py); o .host.env é escrito à
# mão (E.2). Aqui só se confirma que, se existirem, estão como devem.
verificar_secreto "$RAIZ/estado/.host/provisionador.db" \
  || ok "estado/.host/provisionador.db ainda não existe (nasce na 1.ª invocação)"
if verificar_secreto "$RAIZ/env/.host.env"; then
  HOST_ENV=sim
else
  HOST_ENV=nao
  ok "env/.host.env ainda não existe (passo manual E.2)"
fi

# ── 8 · venv e requirements ─────────────────────────────────────────────────
passo "8 · venv"
VENV="$RAIZ/.venv"
PY="$VENV/bin/python"
if [ -L "$VENV" ]; then falhar "$VENV é um symlink"; fi
if [ ! -e "$VENV" ]; then
  como_app "$PYTHON_SISTEMA" -m venv "$VENV"
  feito "$VENV criado"
elif [ ! -x "$PY" ]; then
  falhar "$VENV existe mas sem bin/python (venv partido). Não é apagado aqui: mv $VENV $VENV.partido e voltar a correr."
fi
[ "$(stat -c %U -- "$VENV")" = "$UTILIZADOR" ] || falhar "$VENV não pertence a $UTILIZADOR"
versao_venv="$(como_app "$PY" -I -B -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
versao_ok "$versao_venv" "$PYTHON_MINIMO" || falhar "o python do venv é $versao_venv < $PYTHON_MINIMO"
como_app "$PY" -I -m pip install --no-cache-dir --disable-pip-version-check --no-input --quiet \
  -r "$RAIZ/requirements.txt"
como_app "$PY" -I -B -c 'import httpx, dotenv, anthropic, msal, sqlite3' \
  || falhar "os requirements não importam no venv"
ok "venv $versao_venv com os requirements"

# ── 9 · helper privilegiado ─────────────────────────────────────────────────
passo "9 · helper $HELPER"
for c in /usr /usr/local /usr/local/libexec "$(dirname -- "$HELPER")"; do
  if [ -e "$c" ] || [ -L "$c" ]; then
    componente_root "$c" d
  else
    install -d -o root -g root -m 0755 -- "$c"
    feito "$c criado"
  fi
done
if [ -e "$HELPER" ] || [ -L "$HELPER" ]; then
  componente_root "$HELPER" f
  if cmp -s -- "$AQUI/ativar-sincronizar.sh" "$HELPER"; then
    ok "helper instalado e igual a deploy/ativar-sincronizar.sh"
  else
    instalar_root "$AQUI/ativar-sincronizar.sh" "$HELPER" 0755
    feito "helper atualizado para o deste commit"
  fi
else
  instalar_root "$AQUI/ativar-sincronizar.sh" "$HELPER" 0755
  feito "helper instalado"
fi
componente_root "$HELPER" f
# Prova de que arranca (um CRLF no shebang dava 126/127) sem chegar ao
# systemctl: um slug inválido pára na validação, com exit 1.
set +e
"$HELPER" "NAO E UM SLUG" >/dev/null 2>&1
rc=$?
set -e
[ "$rc" -eq 1 ] || falhar "o helper não arranca como devia (exit $rc; fim de linha CRLF?)"
ok "helper root:root 755, arranca e recusa um slug inválido"

# ── 10 · sudoers ─────────────────────────────────────────────────────────────
passo "10 · sudoers"
grep -Eq '^[#@]includedir[[:space:]]+/etc/sudoers\.d[[:space:]]*$' /etc/sudoers \
  || falhar "/etc/sudoers não inclui /etc/sudoers.d"
componente_root /etc/sudoers.d d
if [ -e "$SUDOERS" ] || [ -L "$SUDOERS" ]; then
  componente_root "$SUDOERS" f
  regras="$( { grep -v '^[[:space:]]*#' -- "$SUDOERS" || true; } \
    | tr -s ' \t' ' ' | sed 's/^ //; s/ $//; /^$/d')"
  [ "$regras" = "$REGRA_SUDOERS" ] \
    || falhar "$SUDOERS existe e não é só a regra do helper. Não é reescrito: rever à mão (visudo -f $SUDOERS)."
  ok "$SUDOERS já tem só a regra do helper"
else
  tmp="/etc/sudoers.d/.mail-reply-assistant.novo"
  rm -f -- "$tmp"
  (umask 0337; printf '%s\n%s\n' \
    "# Mail Reply Assistant (deploy/preparar-host.sh): o assistente só corre o helper." \
    "$REGRA_SUDOERS" > "$tmp")
  chown root:root -- "$tmp"
  chmod 0440 -- "$tmp"
  visudo -cqf "$tmp" || { rm -f -- "$tmp"; falhar "a regra do sudoers não valida"; }
  mv -f -- "$tmp" "$SUDOERS"
  feito "$SUDOERS criado (440)"
fi
[ "$(stat -c %a -- "$SUDOERS")" = 440 ] || falhar "$SUDOERS não está a 440"
visudo -cq || falhar "a configuração do sudo não valida"
# O que o sudo diz, e não o que os ficheiros parecem dizer: apanha regras de
# grupo e includes que um grep não vê.
concedido="$( { sudo -l -U "$UTILIZADOR" 2>/dev/null || true; } \
  | sed -n '/may run the following commands/,$p' | sed '1d; s/^[[:space:]]*//; /^$/d')"
[ "$concedido" = "(root) NOPASSWD: $HELPER" ] \
  || falhar "o sudo concede ao $UTILIZADOR mais (ou menos) do que o helper:
$concedido"
ok "o $UTILIZADOR só pode correr o helper"

# ── 11 · units ───────────────────────────────────────────────────────────────
passo "11 · units em $DIR_UNIDADES"
componente_root "$DIR_UNIDADES" d
for u in "${UNIDADES[@]}"; do
  destino="$DIR_UNIDADES/$u"
  if [ -L "$destino" ]; then
    falhar "$destino é um symlink (unit mascarada ou ligada à mão). Rever à mão."
  fi
  if [ -e "$destino" ]; then
    componente_root "$destino" f
    if cmp -s -- "$AQUI/$u" "$destino"; then ok "$u"; continue; fi
    instalar_root "$AQUI/$u" "$destino" 0644
    feito "$u atualizada para a deste commit"
  else
    instalar_root "$AQUI/$u" "$destino" 0644
    feito "$u instalada"
  fi
done
sc daemon-reload
feito "daemon-reload"
# Carregar não é ativar: o template carrega-se por uma instância que não é de
# loja nenhuma e que nunca é enabled nem started.
for u in provisionador.service provisionador.timer sincronizar@verificacao-bootstrap.timer; do
  [ "$(sc show -p LoadState --value "$u")" = loaded ] || falhar "$u não carrega (systemctl status $u)"
done
ok "as 4 units carregam"
if ! systemd-analyze verify "$DIR_UNIDADES/provisionador.service" "$DIR_UNIDADES/provisionador.timer" 2>&1; then
  aviso "systemd-analyze verify reportou avisos (acima) — rever antes do GO"
fi

# ── 12 · estado final: preparado, não ativado ───────────────────────────────
passo "12 · estado final"
estado_timer="$(sc is-enabled provisionador.timer 2>/dev/null || true)"
case "$estado_timer" in
  disabled) ok "provisionador.timer disabled — o GO é o passo F.3, à parte" ;;
  enabled) aviso "provisionador.timer já estava enabled (GO anterior): este script não o toca" ;;
  *) falhar "provisionador.timer em estado '$estado_timer' (mascarado?). Rever à mão." ;;
esac
if [ "$(sc is-enabled provisionador.service 2>/dev/null || true)" = enabled ]; then
  falhar "provisionador.service está enabled: quem o agenda é o timer. Corrigir com: systemctl disable provisionador.service"
fi
# Uma instância sincronizar@ só pode estar ativa para uma loja que o
# provisionador criou de facto (pasta e marca de dono).
for ligacao in "$DIR_UNIDADES"/timers.target.wants/sincronizar@*.timer; do
  [ -e "$ligacao" ] || [ -L "$ligacao" ] || continue
  nome="${ligacao##*/}"
  slug="${nome#sincronizar@}"
  slug="${slug%.timer}"
  if [ -d "$RAIZ/lojas/$slug" ] && [ -f "$RAIZ/estado/$slug/loja.txt" ]; then
    ok "sincronizar@$slug.timer enabled (loja provisionada)"
  else
    falhar "sincronizar@$slug.timer está enabled sem lojas/$slug e estado/$slug/loja.txt. Rever: systemctl disable --now sincronizar@$slug.timer"
  fi
done
falhadas="$(sc list-units --failed --plain --no-legend 'provisionador*' 'sincronizar@*' | awk '{print $1}')" \
  || falhar "não consegui listar as units falhadas"
[ -z "$falhadas" ] || falhar "units falhadas: $falhadas (journalctl -u <unit>)"
ok "nenhuma unit do provisionador ou do sincronizar@ falhada"

echo
echo "HOST PREPARADO. Nada foi ativado."
echo
if [ "$HOST_ENV" = nao ]; then
  cat <<FIM
Falta, por esta ordem (runbook E.2 e D.3.9):

  1. env/.host.env — o HOST_TOKEN colado no stdin, nunca em argv:
       sudo -u $UTILIZADOR sh -c 'umask 077; set -C; cat > $RAIZ/env/.host.env'
  2. python3 -I $AQUI/verificar_host.py pre
FIM
else
  cat <<FIM
A seguir (runbook D.3.9):

  python3 -I $AQUI/verificar_host.py pre
FIM
fi
