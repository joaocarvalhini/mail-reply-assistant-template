#!/usr/bin/env bash
# Põe uma loja a correr neste servidor. Corre NO servidor, como root.
#
#   sudo deploy/instalar-loja.sh a-sua-loja
#   sudo deploy/instalar-loja.sh a-sua-loja --simular
#
# Substitui o passo que crescia por cliente: copiar quatro unidades do systemd,
# renomeá-las à mão, acertar o Unit= de cada timer e o OnFailure= do serviço, e
# acrescentar uma linha ao crontab. Com três clientes eram doze ficheiros
# editados à mão, e cada um deles uma oportunidade de apontar uma loja para o
# estado de outra.
#
# O que este script NÃO faz, de propósito:
#
#   - não escreve segredos. O ficheiro de ambiente da loja é criado à mão por
#     quem instala. Uma ferramenta que escreva credenciais é uma questão de
#     tempo até as commitar;
#   - não envia código. Quem envia é o deploy/enviar.sh, da máquina da agência;
#   - não apaga nada;
#   - não toca em nenhuma loja além da que lhe for dada.
#
# A sequência que isto fecha é: criar (criar_loja.py) -> configurar (o ficheiro
# de ambiente) -> validar (verificar.py) -> executar (isto).

set -euo pipefail

LOJA="${1:-}"
SIMULAR=""
[ "${2:-}" = "--simular" ] && SIMULAR="sim"
[ "${1:-}" = "--simular" ] && { SIMULAR="sim"; LOJA="${2:-}"; }

# O nome da loja da o nome a uma instancia do systemd, a uma pasta e a um
# comando remoto. Um nome com um espaco la dentro nao e um nome dificil: e um
# nome que parte essas tres coisas, cada uma a sua maneira. A regra e a mesma
# do nucleo/config.py, escrita aqui porque este script corre antes de haver
# Python garantido.
case "$LOJA" in
  "" ) ;;  # tratado a seguir, com a mensagem de uso
  *[!a-z0-9._-]* | -* | *- )
    echo "Nome de loja invalido: '$LOJA'." >&2
    echo "Minusculas, digitos, '-', '_' e '.', a comecar e acabar em letra ou" >&2
    echo "digito. Ex.: ceramica-do-norte" >&2
    echo "O nome comercial da loja e outra coisa, e vive no loja.toml." >&2
    exit 1 ;;
esac

# ── Onde e com que utilizador, lido das unidades ────────────────────────────
#
# Isto aceitava DESTINO, UTILIZADOR e PYTHON como variaveis de ambiente, e as
# unidades ignoravam-nas: continuavam com /opt/assistente e User=assistente
# escritos la dentro. Uma instalacao com DESTINO=/srv/assistente punha os
# ficheiros num sitio e o systemd ia buscar o codigo a outro -- e o erro so
# aparecia dois minutos depois, na primeira passagem.
#
# Passam a ser LIDOS da unidade, que e quem manda. Editar a unidade muda os
# tres de uma vez, e nao ha forma de ficarem em desacordo.
DESTINO_PEDIDO="${DESTINO:-}"
UTILIZADOR_PEDIDO="${UTILIZADOR:-}"
PYTHON_PEDIDO="${PYTHON:-}"

AQUI="$(cd "$(dirname "$0")" && pwd)"
MODELO_PRINCIPAL="$AQUI/assistente@.service"

if [ ! -f "$MODELO_PRINCIPAL" ]; then
  echo "Nao encontrei $MODELO_PRINCIPAL." >&2
  echo "Corre isto a partir do deploy/ da instalacao." >&2
  exit 1
fi

DESTINO="$(sed -n 's/^WorkingDirectory=//p' "$MODELO_PRINCIPAL" | head -1)"
UTILIZADOR="$(sed -n 's/^User=//p' "$MODELO_PRINCIPAL" | head -1)"
PYTHON="$(sed -n 's/^ExecStart=//p' "$MODELO_PRINCIPAL" | head -1 | cut -d" " -f1)"
UNIDADES="${UNIDADES:-/etc/systemd/system}"

if [ -z "$DESTINO" ] || [ -z "$UTILIZADOR" ] || [ -z "$PYTHON" ]; then
  echo "Nao consegui ler WorkingDirectory/User/ExecStart de $MODELO_PRINCIPAL." >&2
  exit 1
fi

# O --simular corre fora do servidor, so para se ver o plano. So ai o destino
# pode ser outro: numa instalacao a serio, quem manda e a unidade.
if [ -n "$SIMULAR" ] && [ -n "$DESTINO_PEDIDO" ]; then
  DESTINO="$DESTINO_PEDIDO"
  PYTHON="$DESTINO/.venv/bin/python"
  DESTINO_PEDIDO=""
  PYTHON_PEDIDO=""
fi

# Uma opcao que a unidade ignora e pior do que nenhuma opcao: da a instalar com
# a conviccao de se ter configurado alguma coisa.
for par in "DESTINO:$DESTINO_PEDIDO:$DESTINO"            "UTILIZADOR:$UTILIZADOR_PEDIDO:$UTILIZADOR"            "PYTHON:$PYTHON_PEDIDO:$PYTHON"; do
  nome="${par%%:*}"
  resto="${par#*:}"
  pedido="${resto%%:*}"
  lido="${resto#*:}"
  if [ -n "$pedido" ] && [ "$pedido" != "$lido" ]; then
    echo "$nome=$pedido nao e suportado: a unidade diz '$lido'." >&2
    echo "Estes valores vem de deploy/assistente@.service. Para mudar o" >&2
    echo "caminho ou o utilizador, edite as unidades -- se so mudar aqui, o" >&2
    echo "systemd continua a ir buscar o codigo ao sitio antigo." >&2
    exit 1
  fi
done

if [ -z "$LOJA" ]; then
  cat >&2 <<'FIM'
Falta o nome da loja.

  sudo deploy/instalar-loja.sh a-sua-loja
  sudo deploy/instalar-loja.sh a-sua-loja --simular

O nome é o da pasta em lojas/, e é ele que dá o nome às unidades
(assistente@a-sua-loja.timer) e à pasta de estado (estado/a-sua-loja/).
FIM
  exit 1
fi

# Os cinco temporizadores e as duas unidades sem temporizador. Escrito por
# extenso: um ficheiro novo em deploy/ não é instalado por engano, e um que
# desapareça dá erro aqui em vez de deixar a loja meia instalada.
TIMERS=(assistente aquecer perguntas ciclo manutencao)
MODELOS=(
  "assistente@.service" "assistente@.timer"
  "assistente-aquecer@.service" "assistente-aquecer@.timer"
  "assistente-perguntas@.service" "assistente-perguntas@.timer"
  "assistente-ciclo@.service" "assistente-ciclo@.timer"
  "assistente-manutencao@.service" "assistente-manutencao@.timer"
  "assistente-alerta@.service"
)

AMBIENTE="$DESTINO/env/$LOJA.env"
PASTA_DA_LOJA="$DESTINO/lojas/$LOJA"

echo "== loja $LOJA em $DESTINO =="
echo

# ── 1/5 · o que tem de existir antes ─────────────────────────────────────────
faltou=""

if [ ! -d "$PASTA_DA_LOJA" ]; then
  echo "FALTA  $PASTA_DA_LOJA" >&2
  echo "       A loja ainda não chegou a este servidor. Da máquina da agência:" >&2
  echo "       SERVIDOR=... LOJA_DIR=lojas/$LOJA deploy/enviar.sh" >&2
  faltou="sim"
else
  echo "  ok   $PASTA_DA_LOJA"
fi

if [ ! -f "$AMBIENTE" ]; then
  echo "FALTA  $AMBIENTE" >&2
  echo "       O ficheiro de ambiente desta loja. Este script não o escreve:" >&2
  echo "       leva credenciais, e quem as escreve é uma pessoa." >&2
  echo "       Ponto de partida: python criar_loja.py --env --loja $LOJA" >&2
  echo "       Depois: chown $UTILIZADOR: $AMBIENTE && chmod 600 $AMBIENTE" >&2
  faltou="sim"
else
  echo "  ok   $AMBIENTE"
  # Um ficheiro de segredos legível por toda a gente numa máquina com várias
  # lojas é a mesma fuga que o ENV_FILE veio fechar, por outra porta.
  modo="$(stat -c '%a' "$AMBIENTE" 2>/dev/null || echo '?')"
  case "$modo" in
    600|400) ;;
    *) echo "AVISO  $AMBIENTE está a $modo. Devia ser 600." >&2 ;;
  esac
fi

# ── a guarda da primeira ativação ────────────────────────────────────────────
#
# Uma loja nunca arranca pela primeira vez em produção: o ensaio em
# DRY_RUN=true é onde o lojista revê rascunhos. Sair de simulação é uma
# decisão humana, tomada dias depois — edita-se este ficheiro, sem reinstalar
# nada, e os timers relêem-no a cada disparo.
#
# O marcador de «já foi ativada» é o timer estar enabled: é o estado que este
# script controla, e nenhum outro passo o cria. O estado/<loja>/assistente.db
# não serve para isto: o passagem.py abre-o mesmo num --dry-run manual, e o
# aquecer.py e o aprender.py também o criam antes de haver produção.
if [ -f "$AMBIENTE" ]; then
  SYSTEMCTL="${SYSTEMCTL:-systemctl}"
  if "$SYSTEMCTL" is-enabled --quiet "assistente@$LOJA.timer" 2>/dev/null; then
    echo "  ok   loja já ativada antes — sair de dry-run é decisão humana"
  else
    dry="$(sed -n 's/^DRY_RUN=//p' "$AMBIENTE" | tail -1 | cut -d'#' -f1 | tr -d ' \r' | tr '[:upper:]' '[:lower:]')"
    regime="$(sed -n 's/^REGIME=//p' "$AMBIENTE" | tail -1 | cut -d'#' -f1 | tr -d ' \r' | tr '[:upper:]' '[:lower:]')"
    lojadir="$(sed -n 's/^LOJA_DIR=//p' "$AMBIENTE" | tail -1 | cut -d'#' -f1 | tr -d ' \r\"')"
    case "$dry" in
      true|1|yes|sim) ;;
      *) echo "ABORTADO: a primeira ativação de $LOJA exige DRY_RUN=true no $AMBIENTE." >&2
         faltou="sim" ;;
    esac
    if [ "$regime" != "ensaio" ]; then
      echo "ABORTADO: a primeira ativação exige REGIME=ensaio explícito (a omissão é producao)." >&2
      faltou="sim"
    fi
    if [ -n "$lojadir" ] && [ "$lojadir" != "lojas/$LOJA" ]; then
      echo "ABORTADO: LOJA_DIR=$lojadir no $AMBIENTE não é lojas/$LOJA — ambiente de outra loja." >&2
      faltou="sim"
    fi
  fi
fi

for modelo in "${MODELOS[@]}"; do
  if [ ! -f "$DESTINO/deploy/$modelo" ]; then
    echo "FALTA  deploy/$modelo" >&2
    faltou="sim"
  fi
done

if [ -n "$faltou" ]; then
  echo >&2
  echo "Nada foi instalado." >&2
  exit 1
fi
echo "  ok   as ${#MODELOS[@]} unidades modelo"
echo

# ── 2/5 · o plano ────────────────────────────────────────────────────────────
echo "== o que vai ser feito =="
echo "  $PYTHON verificar.py   (LOJA_DIR=lojas/$LOJA, como $UTILIZADOR)"
echo "  cp deploy/assistente*@.* $UNIDADES/"
echo "  systemctl daemon-reload"
for t in "${TIMERS[@]}"; do
  nome="assistente@$LOJA.timer"
  [ "$t" != "assistente" ] && nome="assistente-$t@$LOJA.timer"
  echo "  systemctl enable --now $nome"
done
echo

if [ -n "$SIMULAR" ]; then
  echo "--simular: nada foi verificado, escrito nem ativado."
  exit 0
fi

# ── 3/5 · verificar ANTES de ativar ──────────────────────────────────────────
#
# A ordem era a inversa: instalava, ativava os cinco temporizadores, e so
# depois verificava. Uma verificacao falhada deixava a loja a correr de dois em
# dois minutos contra uma configuracao que se acabara de descobrir errada --
# com a caixa de um cliente do outro lado.
#
# Nada e ativado sem isto passar. Uma loja que nao verifica nao entra ao
# servico, e o servidor fica como estava.
echo "== verificação =="
# Como o utilizador do servico e com o ambiente da loja: verificar como root,
# com outro ambiente, responderia a uma pergunta diferente da que interessa.
if ! sudo -u "$UTILIZADOR" env LOJA_DIR="lojas/$LOJA" ENV_FILE="$AMBIENTE"      "$PYTHON" "$DESTINO/verificar.py"; then
  echo >&2
  echo "ABORTADO: a verificação falhou. Nada foi instalado nem ativado." >&2
  echo "Corrigir o $AMBIENTE e correr outra vez." >&2
  exit 1
fi

# ── 4/5 · instalar ───────────────────────────────────────────────────────────
for modelo in "${MODELOS[@]}"; do
  cp "$DESTINO/deploy/$modelo" "$UNIDADES/$modelo"
done
systemctl daemon-reload

# ── 5/5 · ativar ─────────────────────────────────────────────────────────────
for t in "${TIMERS[@]}"; do
  nome="assistente@$LOJA.timer"
  [ "$t" != "assistente" ] && nome="assistente-$t@$LOJA.timer"
  systemctl enable --now "$nome"
done
echo
systemctl list-timers "assistente*@$LOJA*" --no-pager || true

cat <<FIM

Loja $LOJA verificada, instalada e a correr.

A seguir, e por esta ordem:

  1. Na primeira ativação, o DRY_RUN=true e o REGIME=ensaio foram exigidos à
     entrada — a loja corre dias em simulação, com o lojista a ler os
     rascunhos. Sair deles é uma decisão humana: edita-se o $AMBIENTE e mais
     nada (os timers relêem-no a cada disparo).
  2. Ver como está:  LOJA_DIR=lojas/$LOJA ENV_FILE=$AMBIENTE $PYTHON situacao.py
  3. Acrescentar a loja ao frota.toml da agência.

  journalctl -u assistente@$LOJA -f
FIM
