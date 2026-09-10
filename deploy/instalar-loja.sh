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

DESTINO="${DESTINO:-/opt/assistente}"
UTILIZADOR="${UTILIZADOR:-assistente}"
UNIDADES="${UNIDADES:-/etc/systemd/system}"
PYTHON="${PYTHON:-$DESTINO/.venv/bin/python}"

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

# ── 1/4 · o que tem de existir antes ─────────────────────────────────────────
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

# ── 2/4 · o plano ────────────────────────────────────────────────────────────
echo "== o que vai ser feito =="
echo "  cp deploy/assistente*@.* $UNIDADES/"
echo "  systemctl daemon-reload"
for t in "${TIMERS[@]}"; do
  nome="assistente@$LOJA.timer"
  [ "$t" != "assistente" ] && nome="assistente-$t@$LOJA.timer"
  echo "  systemctl enable --now $nome"
done
echo "  $PYTHON verificar.py --json   (LOJA_DIR=lojas/$LOJA)"
echo

if [ -n "$SIMULAR" ]; then
  echo "--simular: nada foi escrito nem ativado."
  exit 0
fi

# ── 3/4 · instalar ───────────────────────────────────────────────────────────
for modelo in "${MODELOS[@]}"; do
  cp "$DESTINO/deploy/$modelo" "$UNIDADES/$modelo"
done
systemctl daemon-reload

for t in "${TIMERS[@]}"; do
  nome="assistente@$LOJA.timer"
  [ "$t" != "assistente" ] && nome="assistente-$t@$LOJA.timer"
  systemctl enable --now "$nome"
done
echo
systemctl list-timers "assistente*@$LOJA*" --no-pager || true

# ── 4/4 · validar ────────────────────────────────────────────────────────────
echo
echo "== verificação =="
# Corre como o utilizador do serviço e com o ambiente da loja: verificar como
# root, com outro ambiente, responderia a uma pergunta diferente da que
# interessa.
if sudo -u "$UTILIZADOR" env LOJA_DIR="lojas/$LOJA" ENV_FILE="$AMBIENTE" \
     "$PYTHON" "$DESTINO/verificar.py"; then
  echo
  echo "Loja $LOJA instalada e a correr."
else
  echo >&2
  echo "A loja está instalada e os temporizadores estão ativos, mas a" >&2
  echo "verificação reprovou. Ver acima o que falhou, corrigir o" >&2
  echo "$AMBIENTE, e correr outra vez:" >&2
  echo "  sudo -u $UTILIZADOR env LOJA_DIR=lojas/$LOJA ENV_FILE=$AMBIENTE $PYTHON verificar.py" >&2
  echo >&2
  echo "Para parar entretanto:" >&2
  echo "  systemctl disable --now assistente@$LOJA.timer" >&2
  exit 1
fi

cat <<FIM

A seguir, e por esta ordem:

  1. Confirmar que o DRY_RUN está a true no $AMBIENTE. Uma loja nova corre
     dias em simulação, com o lojista a ler os rascunhos.
  2. Ver como está:  LOJA_DIR=lojas/$LOJA ENV_FILE=$AMBIENTE $PYTHON situacao.py
  3. Acrescentar a loja ao frota.toml da agência.

  journalctl -u assistente@$LOJA -f
FIM
