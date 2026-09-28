#!/usr/bin/env bash
# Põe no host a referência root-owned do bootstrap (runbook D.3.0): o mesmo
# payload que o deploy/enviar.sh envia — a lista COMUNS dele, lida pelo
# mesmo leitor que o host usa, nunca repetida aqui —, do commit HEAD, numa
# pasta que só root escreve.
#
#   SERVIDOR=root@1.2.3.4 deploy/enviar-referencia.sh
#
# Corre na máquina da agência, na raiz do checkout, e do MESMO checkout que o
# enviar.sh: o deploy/preparar-host.sh compara a árvore /opt/assistente com
# esta referência byte a byte, e pára se não coincidirem. É dela que o
# bootstrap e o preflight correm como root, e dela que saem o helper, o
# sudoers e as units.
#
# Não corre os testes: a referência só serve para comparar e para o root
# correr o bootstrap; o gate dos testes é o do enviar.sh, que envia o código
# que corre de facto.
#
# A pasta é substituída inteira a cada envio (nova ao lado, depois a troca):
# um ficheiro que o commit novo já não tem não pode ficar na referência a
# fingir que faz parte do envio. É a única coisa que isto apaga, e é uma
# cópia de trabalho do root no host, não dados.

set -euo pipefail

SERVIDOR="${SERVIDOR:-}"

if [ ! -f assistente.py ] || [ ! -f deploy/enviar.sh ]; then
  echo "Corre isto a partir da raiz do repositório (onde está o assistente.py)." >&2
  exit 1
fi
# Só root escreve a referência: um SERVIDOR com outro utilizador punha-a num
# sítio que esse utilizador controla.
case "$SERVIDOR" in
  root@?*) ;;
  *)
    echo "SERVIDOR tem de ser root@<host> (a referência é root-owned). Nada foi enviado." >&2
    exit 1 ;;
esac

# O leitor da COMUNS é o do preparar-host.sh: carregado com `source`, só
# define funções e constantes.
# shellcheck source=deploy/preparar-host.sh
source deploy/preparar-host.sh
comuns="$(ler_comuns deploy/enviar.sh)"
mapfile -t COMUNS <<< "$comuns"

for caminho in "${COMUNS[@]}"; do
  if [ -z "$(git ls-tree --name-only HEAD -- "$caminho")" ]; then
    echo "A allowlist do enviar.sh nomeia '$caminho', que não está em HEAD. Nada foi enviado." >&2
    exit 1
  fi
done

commit="$(git rev-parse --short HEAD)"
echo "== referência do commit $commit (${#COMUNS[@]} entradas da COMUNS) para $SERVIDOR:/root/mra-bootstrap =="

git archive HEAD -- "${COMUNS[@]}" | ssh "$SERVIDOR" '
  set -eu
  umask 077
  R=/root/mra-bootstrap
  rm -rf -- "$R.nova" "$R.antiga"
  mkdir -- "$R.nova"
  tar -x --no-same-owner --no-same-permissions -C "$R.nova"
  if [ -e "$R" ] || [ -L "$R" ]; then mv -- "$R" "$R.antiga"; fi
  mv -- "$R.nova" "$R"
  rm -rf -- "$R.antiga"
'

cat <<FIM
Referência $commit posta. A seguir (runbook D.3):

  ssh $SERVIDOR 'bash /root/mra-bootstrap/deploy/preparar-host.sh base'
  SERVIDOR=$SERVIDOR LOJA_DIR=lojas/exemplo deploy/enviar.sh
  ssh $SERVIDOR 'bash /root/mra-bootstrap/deploy/preparar-host.sh instalar'
FIM
