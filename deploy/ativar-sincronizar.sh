#!/bin/bash
# Helper privilegiado do provisionador (M2-C, passo sincronizar_timer).
#
# Instalado UMA VEZ por host, no bootstrap humano, como root — fora da árvore
# mutável, nunca a partir de código a correr como `assistente`:
#
#   install -D -m 0755 -o root -g root deploy/ativar-sincronizar.sh \
#       /usr/local/libexec/mail-reply-assistant/ativar-sincronizar
#
# e autorizado no sudoers, sem password e apenas este ficheiro:
#
#   assistente ALL=(root) NOPASSWD: /usr/local/libexec/mail-reply-assistant/ativar-sincronizar
#
# Faz UMA coisa: `systemctl enable --now sincronizar@<slug>.timer`.
# Idempotente: reexecutar não duplica nem quebra nada.
#
# Sem paths arbitrários, sem flags, sem cópia de ficheiros, sem leitura de
# conteúdo do utilizador `assistente`: a única entrada é o slug, validado
# aqui, e o alvo é sempre a mesma unit template fixa. Antes de invocar o
# sudo, o provisionador verifica por lstat que este ficheiro e a cadeia de
# diretórios são root-owned e não escritos por mais ninguém — um helper
# adulterado nem chega ao sudo.
#
# A fronteira privilegiada não depende do PATH (HIGH 3 da revisão do M2-C):
# interpretador e systemctl por caminho absoluto — um PATH controlável pelo
# chamador não pode desviar nenhum dos dois para um executável falso. O
# alvo é o host Debian-like do M2 (usrmerge: /bin/bash e /bin/systemctl são
# os caminhos reais); os únicos outros comandos são builtins do bash.

set -eu

if [ "$#" -ne 1 ]; then
  echo "uso: ativar-sincronizar <slug-da-loja>" >&2
  exit 1
fi

# O mesmo alfabeto de nucleo/config.py (SLUG_TECNICO), escrito em case porque
# este script corre antes de haver Python garantido: minúsculas, dígitos,
# '-', '_' e '.', a começar e acabar em letra ou dígito, 2 a 32 caracteres.
case "$1" in
  "" | *[!a-z0-9._-]* | -* | .* | _* | *- | *. | *_ )
    echo "Nome de loja invalido: '$1'." >&2
    exit 1 ;;
esac
if [ "${#1}" -lt 2 ] || [ "${#1}" -gt 32 ]; then
  echo "Nome de loja invalido: '$1'." >&2
  exit 1
fi

/bin/systemctl enable --now "sincronizar@${1}.timer"
