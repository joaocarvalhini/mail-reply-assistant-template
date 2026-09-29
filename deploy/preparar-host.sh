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
# De ONDE corre, e porquê: de uma referência root-owned, posta pelo operador
# fora da árvore da aplicação com deploy/enviar-referencia.sh — o payload
# inteiro que o enviar.sh envia (a COMUNS dele), do mesmo commit, em
# /root/mra-bootstrap. A /opt/assistente pertence ao `assistente` — o
# enviar.sh faz `chown -R` — e root nunca executa nem copia para sítios
# privilegiados um ficheiro que esse utilizador possa reescrever: um runtime
# comprometido que editasse deploy/provisionador.service (User=root) ou este
# script ganhava root no bootstrap seguinte. Por isso o helper, o sudoers e
# as units saem da referência, e a árvore só é lida, para provar que é
# byte a byte o mesmo payload (comparar_payload).
#
# `base`     — SO, systemd, pacotes, Python >= 3.12, utilizador/grupo
#              `assistente` (conta exatamente como o useradd a cria),
#              /opt/assistente. É o que o enviar.sh precisa para conseguir
#              fazer o `chown -R`.
# `instalar` — tudo o de `base`, e depois: a árvore é o payload da
#              referência, env/ estado/ estado/.host, venv e requirements, helper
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
# CONTRATO DA BETA: só PRÉ-GO (host novo, antes do passo F.3 do runbook). Um
# host que já passou o GO — o provisionador já correu, há lojas
# provisionadas, ou há units do produto ativadas — é recusado antes de
# qualquer mutação (verificar_pre_go): atualizar o runtime de um host em
# produção fica fora do M2-D. A árvore /opt/assistente é gravável pelo
# `assistente`, e nenhuma sequência de verificações prova que ela fica
# estável enquanto o runtime pode correr; isso pede um mecanismo de releases
# imutáveis root-owned com publicação/troca controlada (pós-beta).
#
# Idempotente dentro do contrato: reexecutar antes do GO converge (instala o
# que falta, atualiza o que o commit mudou) e não mexe no que já está certo.
#
# Alvo: Debian-like com systemd (na prática Debian 13 ou Ubuntu 24.04 LTS);
# /bin/bash e /bin/systemctl têm de existir (é o que o helper usa).

set -euo pipefail
# Antes do `cd /`: um caminho relativo na invocação resolve-se a partir daqui.
AQUI="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

# ── O que o host deve ter (paridade com verificar_host.py, provada nos testes)
RAIZ=/opt/assistente
UTILIZADOR=assistente
# A conta como o useradd a cria — e exatamente como tem de estar se já existir.
CASA_CONTA="$RAIZ"
SHELL_CONTA=/usr/sbin/nologin
HELPER=/usr/local/libexec/mail-reply-assistant/ativar-sincronizar
SUDOERS=/etc/sudoers.d/mail-reply-assistant
REGRA_SUDOERS='assistente ALL=(root) NOPASSWD: /usr/local/libexec/mail-reply-assistant/ativar-sincronizar'
DIR_UNIDADES=/etc/systemd/system
UNIDADES=(provisionador.service provisionador.timer sincronizar@.service sincronizar@.timer)
PACOTES=(python3 python3-venv sudo ca-certificates curl tar procps)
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

# A conta de serviço: exatamente como o useradd deste script a cria. Uma
# conta pré-existente diferente não é corrigida aqui (nada de usermod
# automático): recebe os segredos do host, o estado e o sudo do helper, e
# quem decide o que ela é é o operador.
validar_conta() {  # <linha de `getent passwd`> <gid do grupo> <`id -nG`>
  local linha="$1" gid_grupo="$2" grupos="$3" nome uid gid casa shell
  IFS=: read -r nome _ uid gid _ casa shell <<< "$linha"
  [ "$nome" = "$UTILIZADOR" ] || falhar "interno: entrada de passwd de '$nome'"
  case "$uid" in ''|*[!0-9]*) falhar "o $UTILIZADOR tem um UID inválido ('$uid')" ;; esac
  [ "$((10#$uid))" -ne 0 ] || falhar "o $UTILIZADOR tem UID 0"
  [ -n "$gid_grupo" ] && [ "$gid" = "$gid_grupo" ] \
    || falhar "o grupo primário do $UTILIZADOR não é o grupo $UTILIZADOR"
  # Um grupo a mais (sudo, adm, docker…) dava ao runtime da loja mais do que
  # o helper. O sudoers mínimo só é mínimo se não houver outra porta.
  [ "$grupos" = "$UTILIZADOR" ] \
    || falhar "o $UTILIZADOR pertence a mais grupos do que o seu ($grupos). Rever: gpasswd -d $UTILIZADOR <grupo>"
  [ "$casa" = "$CASA_CONTA" ] \
    || falhar "a home do $UTILIZADOR é '$casa', não $CASA_CONTA. A conta não é alterada aqui: rever conscientemente (usermod -d $CASA_CONTA $UTILIZADOR) e voltar a correr."
  [ "$shell" = "$SHELL_CONTA" ] \
    || falhar "a shell do $UTILIZADOR é '$shell', não $SHELL_CONTA. A conta não é alterada aqui: rever conscientemente (usermod -s $SHELL_CONTA $UTILIZADOR) e voltar a correr."
}

# A lista do que o enviar.sh envia (a COMUNS dele), lida do próprio enviar.sh
# e nunca repetida: é a única definição do payload. Uma entrada por linha.
# O enviar-referencia.sh usa esta mesma função para montar a referência.
ler_comuns() {  # <enviar.sh>
  local e n=0
  while IFS= read -r e; do
    case "$e" in
      /*|..|../*|*/..|*/../*|*[!A-Za-z0-9._/@-]*)
        falhar "entrada inválida na COMUNS de $1: '$e'" ;;
    esac
    printf '%s\n' "$e"
    n=$((n + 1))
  done < <(sed -n '/^COMUNS=($/,/^)$/p' -- "$1" \
             | sed '1d; $d; s/^[[:space:]]*//; s/[[:space:]]*$//; /^$/d')
  [ "$n" -gt 0 ] || falhar "não consegui ler a lista COMUNS de $1"
}

# As caches de bytecode do Python (__pycache__/*.pyc) são derivadas e
# descartáveis — e perigosas numa prova de payload: um __pycache__/x.pyc com
# o mtime e o tamanho do x.py no cabeçalho é carregado EM VEZ do x.py, mesmo
# com -B (que só impede escrever). Não se comparam com nada (não vêm no
# `git archive`); apagam-se, antes da prova, e a prova exige que não reste
# nenhuma. Antes do GO só o enviar.sh as cria (a impressão digital remota
# importa o assistente como $UTILIZADOR), e um rerun pré-GO volta a apagá-las.
# Um scan não apanha o que aparece numa pasta que já percorreu: isto só vale
# num host pré-GO, sem runtime (verificar_pre_go), nunca num host em produção.
#
# Só nas pastas da COMUNS e no __pycache__ da raiz (dos .py soltos); nunca em
# env/, estado/, lojas/<loja> nem .venv/. Cada __pycache__ tem de ser uma
# pasta verdadeira só com ficheiros .pyc regulares — um symlink, uma
# subpasta ou outro ficheiro não é uma cache do Python, e pára sem seguir
# nada nem apagar nada. O apagar corre como $UTILIZADOR (a árvore é dele):
# se alguém trocar uma pasta depois da verificação, o pior que acontece é o
# $UTILIZADOR apagar o que já podia apagar. Bytecode fora de um __pycache__
# (um x.pyc legado, importável sem fonte) não é cache: não se apaga, e a
# prova recusa-o.
limpar_bytecode() {  # <raiz> <lista COMUNS, uma por linha>
  local raiz="$1" e p n=0
  local -a comuns caches=()
  [ -n "$2" ] || falhar "interno: lista COMUNS vazia"
  mapfile -t comuns <<< "$2"

  for e in "${comuns[@]}"; do
    [ ! -L "$raiz/$e" ] || falhar "$raiz/$e é um symlink"
    [ -d "$raiz/$e" ] || continue
    while IFS= read -r -d '' p; do
      caches+=("$p")
    done < <(find "$raiz/$e" -name __pycache__ -print0)
  done
  if [ -e "$raiz/__pycache__" ] || [ -L "$raiz/__pycache__" ]; then
    caches+=("$raiz/__pycache__")
  fi

  # Tudo verificado antes de apagar o que quer que seja.
  for p in "${caches[@]}"; do
    [ ! -L "$p" ] \
      || falhar "$p é um symlink apresentado como __pycache__: não é seguido nem apagado. Rever à mão."
    [ -d "$p" ] || falhar "$p não é uma pasta de cache do Python. Rever à mão."
    [ -z "$(find "$p" -mindepth 1 ! \( -type f -name '*.pyc' \) -print -quit)" ] \
      || falhar "$p tem mais do que ficheiros .pyc (symlink, subpasta ou outro ficheiro): não é uma cache do Python. Rever à mão."
  done
  for p in "${caches[@]}"; do
    { como_app find "$p" -mindepth 1 -maxdepth 1 -type f -name '*.pyc' -delete \
        && como_app rmdir -- "$p"; } \
      || falhar "não consegui apagar a cache $p como $UTILIZADOR"
    n=$((n + 1))
  done
  ok "caches de bytecode do payload apagadas como $UTILIZADOR ($n pasta(s) __pycache__)"
}

# A prova de consistência do runtime: a árvore da aplicação tem, byte a byte,
# o payload da referência root-owned — o `git archive` da COMUNS do mesmo
# commit (enviar-referencia.sh). Tudo o que o enviar.sh instala e os
# serviços executam ou importam: os .py da raiz, os pacotes, deploy/ (units,
# helper, este script), requirements.txt e o molde lojas/exemplo.
#
# Pára se na árvore faltar um ficheiro, se um diferir, se houver um symlink
# onde se espera um ficheiro, ou se houver a mais algo que o runtime pode
# carregar: um ficheiro dentro de uma entrada da lista, um .py/.pyc/.so solto
# na raiz, uma pasta na raiz que o envio não conhece — e qualquer bytecode
# (__pycache__, .pyc, .pyo) que a referência não tenha: corre depois do
# limpar_bytecode, e o que ainda aparecer não é uma cache que se possa
# ignorar. Não compara nem olha para o que é mutável: env/, estado/,
# lojas/<loja>, .venv/.
#
# O que isto prova é o estado no momento em que corre: o `assistente` pode
# mudar a árvore depois, o que só afeta código que corre como ele. As
# escritas root que se seguem saem sempre da referência, nunca da árvore.
comparar_payload() {  # <referência> <raiz> <lista COMUNS, uma por linha>
  local ref="$1" raiz="$2" e f rel nome n=0
  local -a comuns
  local -A topo=([lojas]=1 [estado]=1 [env]=1 [.venv]=1)
  [ -n "$3" ] || falhar "interno: lista COMUNS vazia"
  mapfile -t comuns <<< "$3"

  dentro_da_lista() {
    local x
    for x in "${comuns[@]}"; do
      if [ "$1" = "$x" ] || [ "${1#"$x"/}" != "$1" ]; then return 0; fi
    done
    return 1
  }

  for e in "${comuns[@]}"; do
    [ -e "$ref/$e" ] || falhar "a referência não tem '$e' — refazer D.3.0 (enviar-referencia.sh)"
    topo[${e%%/*}]=1
  done
  [ -z "$(find "$ref" ! -type f ! -type d -print -quit)" ] \
    || falhar "a referência $ref tem entradas que não são ficheiros nem pastas (symlinks?)"

  # 1. Cada ficheiro da referência existe na árvore, regular, e igual.
  while IFS= read -r -d '' f; do
    rel="${f#"$ref"/}"
    dentro_da_lista "$rel" \
      || falhar "a referência tem '$rel', que a COMUNS do enviar.sh não envia — refazer D.3.0"
    [ ! -L "$raiz/$rel" ] && [ -f "$raiz/$rel" ] \
      || falhar "$raiz/$rel em falta, symlink ou não regular — reenviar (D.3.2) do mesmo checkout da referência"
    cmp -s -- "$f" "$raiz/$rel" \
      || falhar "$rel difere entre a referência e $raiz: não são o mesmo commit. Refazer D.3.0 e D.3.2 do mesmo checkout."
    n=$((n + 1))
  done < <(find "$ref" -type f -print0)
  [ "$n" -gt 0 ] || falhar "a referência $ref está vazia"

  # 2. Dentro das entradas da lista, nada a mais que o runtime possa carregar
  #    — __pycache__ incluídos: nenhuma cache fica de fora da prova.
  for e in "${comuns[@]}"; do
    [ -d "$ref/$e" ] || continue
    [ ! -L "$raiz/$e" ] || falhar "$raiz/$e é um symlink"
    while IFS= read -r -d '' f; do
      rel="${f#"$raiz"/}"
      [ ! -L "$f" ] && [ -f "$f" ] || falhar "$f é um symlink ou não é um ficheiro regular"
      [ -f "$ref/$rel" ] && continue
      case "$rel" in
        */__pycache__/*|*.pyc|*.pyo)
          falhar "$f é bytecode Python que a referência não tem e que o runtime pode carregar em vez do código provado. Rever à mão." ;;
      esac
      falhar "$f não faz parte do envio deste commit (resto de um envio anterior?) e pode mudar o runtime. Rever e retirar à mão."
    done < <(find "$raiz/$e" ! -type d -print0)
  done

  # 3. Na raiz: nenhum symlink, nenhum módulo solto, nenhuma pasta estranha.
  while IFS= read -r -d '' f; do
    nome="${f##*/}"
    if [ -L "$f" ]; then
      falhar "$f é um symlink na raiz da aplicação. Rever à mão."
    elif [ -d "$f" ]; then
      case "$nome" in .*) continue ;; esac
      [ "$nome" != __pycache__ ] \
        || falhar "$f: bytecode Python que a referência não tem e que o runtime pode carregar em vez do código provado. Rever à mão."
      [ -n "${topo[$nome]:-}" ] \
        || falhar "$f é uma pasta que o envio não conhece e o runtime pode importar. Rever à mão."
    else
      case "$nome" in
        *.py|*.pyc|*.pyo|*.so)
          [ -f "$ref/$nome" ] \
            || falhar "$f não faz parte do envio deste commit e pode ser importado pelo runtime. Rever à mão." ;;
      esac
    fi
  done < <(find "$raiz" -mindepth 1 -maxdepth 1 -print0)

  ok "$raiz = referência, byte a byte ($n ficheiros do payload do enviar.sh)"
}

# ── O contrato: só pré-GO ────────────────────────────────────────────────────
#
# A árvore é do $UTILIZADOR. Enquanto um processo dele puder correr, um .pyc
# (ou um .py) pode aparecer numa pasta que a prova já percorreu — e nenhuma
# sequência de verificações (duas leituras de processos, um scan final) prova
# que a árvore ficou estável: um escritor transitório escreve numa parte já
# percorrida, acaba, e deixa tudo verde. Por isso o bootstrap não tenta
# provar a árvore de um host que já corre o produto: é só PRÉ-GO, e um host
# com evidência de ter passado o GO é recusado antes de qualquer mutação.
#
# A evidência é o estado durável que o próprio runtime deixa — não há um
# marcador novo para manter em sincronia:
#   - estado/.host/provisionador.{lock,db}: o provisionador já correu (cria-os
#     na primeira invocação com config válida);
#   - estado/<loja>/loja.txt: a marca de dono de uma loja provisionada;
#   - env/<loja>.env: o env de uma loja (o .host.env não conta);
#   - lojas/<loja> além do molde lojas/exemplo;
#   - units do produto ativadas (symlinks em *.wants/: o `enable --now` do GO,
#     as instâncias sincronizar@ que o provisionador ativa, a Fase 2).
#
# Atualizar o runtime de um host depois do GO fica fora do M2-D beta: pede
# releases imutáveis root-owned com publicação/troca controlada, não mais
# verificações sobre uma árvore gravável.
UNIDADES_DO_PRODUTO=('provisionador.*' 'sincronizar@*' 'assistente*')

evidencia_pos_go() {  # <raiz> <pasta das units> — uma linha por evidência
  local raiz="$1" unidades="$2" f padrao
  for f in "$raiz/estado/.host/provisionador.lock" "$raiz/estado/.host/provisionador.db"; do
    if [ -e "$f" ] || [ -L "$f" ]; then printf 'o provisionador já correu: %s\n' "$f"; fi
  done
  # Os globs não apanham nomes com '.' à frente: estado/.host e env/.host.env
  # ficam de fora, como devem.
  for f in "$raiz"/estado/*/loja.txt; do
    if [ -e "$f" ] || [ -L "$f" ]; then printf 'loja provisionada (marca de dono): %s\n' "$f"; fi
  done
  for f in "$raiz"/env/*.env; do
    if [ -e "$f" ] || [ -L "$f" ]; then printf 'env de uma loja: %s\n' "$f"; fi
  done
  for f in "$raiz"/lojas/*; do
    [ "${f##*/}" != exemplo ] || continue
    if [ -e "$f" ] || [ -L "$f" ]; then printf 'loja: %s\n' "$f"; fi
  done
  for padrao in "${UNIDADES_DO_PRODUTO[@]}"; do
    for f in "$unidades"/*.wants/$padrao; do
      if [ -e "$f" ] || [ -L "$f" ]; then printf 'unit do produto ativada: %s\n' "${f#"$unidades"/}"; fi
    done
  done
}

verificar_pre_go() {  # <raiz> <pasta das units>
  local evidencia
  evidencia="$(evidencia_pos_go "$1" "$2")" \
    || falhar "não consegui verificar se este host já passou o GO: sem essa leitura, nada se altera."
  [ -z "$evidencia" ] || falhar "este host já passou o GO (runbook F.3):
$(sed 's/^/    /' <<< "$evidencia")
O bootstrap da beta é só PRÉ-GO: não atualiza nem reinstala o runtime de um
host em produção (a árvore $1 é gravável pelo $UTILIZADOR, e não há forma de
a provar estável enquanto o runtime pode correr). Nada foi alterado. Atualizar
um host pós-GO fica para o mecanismo de releases imutáveis (pós-beta); para
o ensaio, usar um host novo."
  ok "host pré-GO: nenhum sinal de o provisionador ter corrido, de lojas provisionadas nem de units do produto ativadas"
}

# ── Defesa adicional: nenhum runtime conhecido ativo ─────────────────────────
#
# Num host pré-GO, nenhum runtime devia estar a correr. Verifica-se na mesma,
# antes da limpeza e outra vez depois da prova: nenhum processo com UID
# efetivo ou real do $UTILIZADOR, nenhuma unit do produto a correr nem armada,
# nenhum cron dele. Uma leitura que falhe ou venha num formato inesperado
# conta como ativo. É um gate operacional que deteta runtime CONHECIDO ativo
# — não prova que ninguém escreveu na árvore entre as duas leituras. Essa
# garantia vem do contrato pré-GO, não daqui. O bootstrap nunca para,
# desativa nem mata nada.

processos_da_conta() {  # "pid nome" de cada processo do $UTILIZADOR (UID efetivo e real)
  local opcao rc
  for opcao in -u -U; do
    rc=0
    pgrep "$opcao" "$UTILIZADOR" -l || rc=$?
    [ "$rc" -le 1 ] || return 2  # 1 = nenhum; mais do que isso é erro
  done
}

unidades_do_produto() {  # o `systemctl list-units` das units do produto
  sc list-units --all --plain --no-legend --full "${UNIDADES_DO_PRODUTO[@]}"
}

agendamentos_da_conta() {  # crontabs e linhas de cron que correm como $UTILIZADOR
  local f rc
  for f in "/var/spool/cron/crontabs/$UTILIZADOR" "/var/spool/cron/$UTILIZADOR"; do
    if [ -e "$f" ] || [ -L "$f" ]; then printf 'crontab %s\n' "$f"; fi
  done
  for f in /etc/crontab /etc/cron.d/*; do
    [ -f "$f" ] || continue
    rc=0
    grep -Eq "^[[:space:]]*[^#[:space:]].*[[:space:]]$UTILIZADOR[[:space:]]" -- "$f" || rc=$?
    case "$rc" in
      0) printf 'cron %s\n' "$f" ;;
      1) ;;
      *) return 2 ;;  # não se leu: não se declara quiescente
    esac
  done
}

# Do `list-units --plain --no-legend` (UNIT LOAD ACTIVE SUB …), as units que
# não estão paradas. Só `inactive` e `failed` contam como paradas; um estado
# que não se conhece, ou uma linha que não se entende, é erro (exit 2) — não
# se declara quiescente o que não se leu.
unidades_nao_paradas() {  # stdin
  local linha unidade ativo
  local -a campos
  while IFS= read -r linha; do
    read -ra campos <<< "$linha"
    [ "${#campos[@]}" -gt 0 ] || continue
    # Algumas versões marcam as units falhadas com um círculo à esquerda.
    if [ "${campos[0]}" = "●" ] || [ "${campos[0]}" = "*" ]; then campos=("${campos[@]:1}"); fi
    [ "${#campos[@]}" -ge 4 ] || return 2
    unidade="${campos[0]}" ativo="${campos[2]}"
    case "$unidade" in *.service|*.timer|*.socket|*.path) ;; *) return 2 ;; esac
    case "$ativo" in
      inactive|failed) ;;
      active|activating|deactivating|reloading|refreshing|maintenance)
        printf '%s (%s)\n' "$unidade" "$ativo" ;;
      *) return 2 ;;
    esac
  done
}

verificar_quiescencia() {  # <antes|depois>
  local fase="$1" processos unidades agendas
  processos="$(processos_da_conta)" \
    || falhar "não consegui listar os processos do $UTILIZADOR ($fase da prova): sem essa leitura não há prova."
  unidades="$(unidades_do_produto | unidades_nao_paradas)" \
    || falhar "não consegui ler o estado das units do produto ($fase da prova), ou veio num formato inesperado: sem essa leitura não há prova."
  agendas="$(agendamentos_da_conta)" \
    || falhar "não consegui ler os agendamentos do $UTILIZADOR ($fase da prova): sem essa leitura não há prova."
  if [ -n "$processos$unidades$agendas" ]; then
    falhar "há runtime do produto ativo ($fase da prova do payload).
${processos:+  processos do $UTILIZADOR:
$(sed 's/^/    /' <<< "$processos")
}${unidades:+  units do produto a correr ou armadas:
$(sed 's/^/    /' <<< "$unidades")
}${agendas:+  agendamentos do $UTILIZADOR:
$(sed 's/^/    /' <<< "$agendas")
}Num host pré-GO não devia haver nenhum. O bootstrap não para nada por si:
ver o que é (um enviar.sh ainda a correr? uma shell como $UTILIZADOR?),
deixá-lo acabar e voltar a correr. Um host que já corre o produto está fora
do contrato da beta (pré-GO só)."
  fi
  ok "nenhum runtime conhecido ativo ($fase da prova): nenhum processo do $UTILIZADOR, nenhuma unit do produto ativa, nenhum cron"
}

bytecode_por_provar() {  # <referência> <raiz> <lista COMUNS> — cada bytecode que a referência não tem
  local ref="$1" raiz="$2" e f nome
  local -a comuns
  mapfile -t comuns <<< "$3"
  for e in "${comuns[@]}"; do
    [ -d "$raiz/$e" ] || continue
    while IFS= read -r -d '' f; do
      [ -f "$ref/${f#"$raiz"/}" ] || printf '%s\n' "$f"
    done < <(find "$raiz/$e" \( -name __pycache__ -o -name '*.pyc' -o -name '*.pyo' \) -print0)
  done
  while IFS= read -r -d '' f; do
    nome="${f##*/}"
    [ -f "$ref/$nome" ] || printf '%s\n' "$f"
  done < <(find "$raiz" -mindepth 1 -maxdepth 1 \( -name __pycache__ -o -name '*.pyc' -o -name '*.pyo' \) -print0)
}

# O passo 6 do `instalar`, num host pré-GO (verificar_pre_go já passou). O
# que isto prova é o payload no momento da instalação de um host novo; as
# verificações de runtime e a última procura de bytecode são defesas a mais,
# não uma prova de que a árvore ficou estável.
provar_payload() {  # <referência> <raiz> <lista COMUNS>
  local restos
  verificar_quiescencia antes
  limpar_bytecode "$2" "$3"
  comparar_payload "$1" "$2" "$3"
  verificar_quiescencia depois
  restos="$(bytecode_por_provar "$1" "$2" "$3")"
  [ -z "$restos" ] \
    || falhar "apareceu bytecode durante a prova — alguém escreveu na árvore:
$(sed 's/^/    /' <<< "$restos")
Rever quem escreveu na árvore antes de voltar a correr."
  ok "payload provado no host pré-GO (sem runtime conhecido ativo antes nem depois)"
}

# Carregado com `source` (os testes, o enviar-referencia.sh): só as
# definições acima; nada do que se segue corre.
if [ "${BASH_SOURCE[0]}" != "$0" ]; then return 0; fi

# Um só argumento, e só um destes dois. Nada de flags nem valores: um segredo
# em argv fica no `ps` e no histórico da shell.
[ "$#" -eq 1 ] || uso
case "$1" in
  base|instalar) MODO="$1" ;;
  *) uso ;;
esac

umask 022
cd /
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH LC_ALL=C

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

# ── 1b · só pré-GO ───────────────────────────────────────────────────────────
# Antes da primeira mutação (o apt do passo 2): um host que já passou o GO
# sai daqui sem nada alterado.
passo "1b · host pré-GO"
verificar_pre_go "$RAIZ" "$DIR_UNIDADES"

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
for cmd in runuser useradd visudo sudo install stat cmp pgrep; do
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
if getent passwd "$UTILIZADOR" >/dev/null; then
  ok "$UTILIZADOR já existe"
else
  if getent group "$UTILIZADOR" >/dev/null; then
    falhar "o grupo $UTILIZADOR existe sem o utilizador. Rever à mão antes de criar o utilizador."
  fi
  useradd --system --user-group --home-dir "$CASA_CONTA" --no-create-home \
          --shell "$SHELL_CONTA" "$UTILIZADOR"
  feito "utilizador e grupo $UTILIZADOR criados (sistema, sem login)"
fi
# A mesma validação para a conta acabada de criar e para uma que já existia.
validar_conta "$(getent passwd "$UTILIZADOR")" \
  "$(getent group "$UTILIZADOR" | cut -d: -f3 || true)" \
  "$(id -nG "$UTILIZADOR")"
ok "$UTILIZADOR: UID não-root, só o grupo $UTILIZADOR, home $CASA_CONTA, shell $SHELL_CONTA"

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

# ── 6 · o envio é, byte a byte, o payload da referência ─────────────────────
passo "6 · $RAIZ = payload da referência"
[ -f "$RAIZ/provisionador.py" ] \
  || falhar "$RAIZ/provisionador.py em falta — o enviar.sh ainda não correu (ver o fim de 'base')"
REFERENCIA="$(dirname -- "$AQUI")"
# A referência inteira é de root e ninguém mais a escreve (os pais até / já
# foram vistos no passo 0).
[ -z "$(find "$REFERENCIA" \( ! -user root -o -perm /022 \) -print -quit)" ] \
  || falhar "a referência $REFERENCIA tem entradas que não são de root ou são escritas por group/other"
comuns="$(ler_comuns "$AQUI/enviar.sh")"
provar_payload "$REFERENCIA" "$RAIZ" "$comuns"
# O helper, o sudoers e as units que se seguem saem de $AQUI (a referência),
# nunca de $RAIZ: o que a comparação provou vale para AGORA, e o $UTILIZADOR
# pode mudar a árvore a seguir.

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
  *) falhar "provisionador.timer em estado '$estado_timer': um host pré-GO tem-no disabled. Rever à mão." ;;
esac
if [ "$(sc is-enabled provisionador.service 2>/dev/null || true)" = enabled ]; then
  falhar "provisionador.service está enabled: quem o agenda é o timer. Corrigir com: systemctl disable provisionador.service"
fi
# Pré-GO não há lojas: nenhuma instância sincronizar@ pode estar ativada
# (o passo 1b já o exigia; isto confirma no fim).
for ligacao in "$DIR_UNIDADES"/*.wants/sincronizar@*; do
  [ -e "$ligacao" ] || [ -L "$ligacao" ] || continue
  falhar "${ligacao#"$DIR_UNIDADES"/} está ativada: um host pré-GO não tem lojas. Rever à mão."
done
ok "nenhuma instância sincronizar@ ativada"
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
