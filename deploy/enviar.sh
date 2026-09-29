#!/usr/bin/env bash
# Envia o código para o servidor, mas só depois de confirmar que passa nos
# testes. Substitui o "git archive | ssh" feito à mão, que não tinha nenhum
# gate antes de escrever em produção -- ver Finding M-5.
#
#   SERVIDOR=root@1.2.3.4 LOJA_DIR=lojas/a-sua-loja deploy/enviar.sh
#   SERVIDOR=root@1.2.3.4 LOJA_DIR="lojas/a lojas/b" deploy/enviar.sh
#
# O LOJA_DIR aceita mais do que uma loja, separadas por espacos. Num
# servidor que sirva varias, enviar todas de uma vez evita tres arquivos,
# tres ligacoes e tres momentos diferentes em que o servidor esta a meio.
#
# O SERVIDOR não tem omissão, de propósito. Este ficheiro vive num template
# que é copiado de loja para loja: uma omissão codificada aqui era o endereço
# da instalação anterior, e um `deploy/enviar.sh` distraído escrevia o código
# de uma loja por cima da de outra. Sem a variável, o script pára.
#
# Corre a partir da raiz do repositório (onde está o .git). As duas
# verificações são gratuitas e demoram menos de um segundo -- não há razão
# de custo para as saltar, e é precisamente a ausência delas que o finding
# aponta.
#
# Não substitui o eval.py completo (esse gasta créditos e corre-se à parte,
# quando há alteração ao prompt ou à base de conhecimento -- ver
# docs/case-study/tripat3s/05-reliability/qa.md). Isto é só o mínimo que devia impedir sempre um
# deploy: o código corre, e a triagem determinística não regrediu.

set -euo pipefail

SERVIDOR="${SERVIDOR:-}"
DESTINO="${DESTINO:-/opt/assistente}"
UTILIZADOR_REMOTO="${UTILIZADOR_REMOTO:-assistente}"
PYTHON="${PYTHON:-.venv/Scripts/python.exe}"
LOJA_DIR="${LOJA_DIR:-}"
# O bootstrap M2-D: a árvore que o deploy/preparar-host.sh prova (RAIZ) e a
# referência root-owned contra a qual a prova (enviar-referencia.sh). Fixos
# como lá, e não configuráveis: só servem para reconhecer um host por instalar.
RAIZ_DO_BOOTSTRAP=/opt/assistente
REFERENCIA_DO_BOOTSTRAP=/root/mra-bootstrap

if [ -z "$LOJA_DIR" ]; then
  echo "Falta LOJA_DIR (ex.: LOJA_DIR=lojas/a-sua-loja). Nada foi enviado." >&2
  exit 1
fi
# Uma ou varias, separadas por espacos. A validacao e por loja: enviar
# metade das lojas porque a terceira estava mal escrita deixava o servidor
# a meio.
read -ra LOJAS <<< "$LOJA_DIR"
for loja in "${LOJAS[@]}"; do
  if [ ! -d "$loja" ]; then
    echo "LOJA_DIR nomeia '$loja', que não é uma pasta. Nada foi enviado." >&2
    exit 1
  fi
done

# O envio leva o que está no git, e não o que está no disco: uma loja ainda
# por comitar sairia do `git archive` em silêncio e o servidor arrancava sem
# prompt nenhum.
for loja in "${LOJAS[@]}"; do
  if [ -z "$(git ls-tree --name-only HEAD -- "$loja")" ]; then
    echo "'$loja' não está comitado em HEAD. Faz commit da loja primeiro." >&2
    echo "Nada foi enviado." >&2
    exit 1
  fi
done

if [ -z "$SERVIDOR" ]; then
  cat >&2 <<'FIM'
Falta SERVIDOR. Nada foi enviado.

  SERVIDOR=root@1.2.3.4 deploy/enviar.sh

Não há omissão: um endereço codificado neste ficheiro seria o do servidor da
loja anterior, e este ficheiro é copiado de loja para loja.
FIM
  exit 1
fi

if [ ! -f "assistente.py" ]; then
  echo "Corre isto a partir da raiz do repositório (onde está o assistente.py)." >&2
  exit 1
fi

if [ ! -x "$PYTHON" ] && ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Não encontrei o Python em '$PYTHON'. Define PYTHON=... se o venv estiver noutro sítio." >&2
  exit 1
fi

echo "== 1/3 · testes unitários =="
if ! "$PYTHON" -m unittest test_assistente -q; then
  echo
  echo "ABORTADO: os testes unitários falharam. Nada foi enviado para $SERVIDOR." >&2
  exit 1
fi

echo
echo "== 2/3 · triagem determinística (eval.py --triagem, grátis) =="
for loja in "${LOJAS[@]}"; do
  echo "-- $loja"
  if ! LOJA_DIR="$loja" "$PYTHON" eval.py --triagem; then
    echo
    echo "ABORTADO: a triagem de '$loja' regrediu. Nada foi enviado." >&2
    exit 1
  fi
done

echo
echo "== 3/4 · impacto na cache da Anthropic =="
# Só o molde do prompt, os fragmentos da loja e a knowledge/ entram no prefixo
# em cache. Um deploy que mexa em
# docs, testes ou ferramentas satélite não invalida nada e é gratuito; um que
# mexa no prompt obriga a reescrever o prefixo inteiro. Eram duas entradas
# (núcleo e dossiê) até 01/09/2026, quando a segunda chamada foi removida;
# hoje é uma só, de ~36K tokens. A 2x o preço de entrada do Sonnet 5 ($3,00
# por milhão desde 01/09, o lançamento a $2,00 acabou a 31/08), dá ~0,21 $ de
# cada vez. Ver docs/case-study/tripat3s/06-engineering/cost-optimization.md.
#
# O \r\n é normalizado: o checkout no Windows tem CRLF e o servidor recebe LF
# via git archive, e sem isto a impressão digital nunca batia certo.
impressao() {
  LOJA="${LOJAS[*]}" "$1" -c "
import hashlib, os, pathlib
import assistente
h = hashlib.sha256(assistente._NUCLEO.encode())
for loja in sorted(os.environ['LOJA'].split()):
    for sub in ('prompt', 'knowledge'):
        for f in sorted((pathlib.Path(loja) / sub).glob('*.md')):
            h.update(f.read_bytes().replace(b'\r\n', b'\n'))
print(h.hexdigest()[:12])
" 2>/dev/null
}

# A mesma verificação, mas no servidor -- reaproveitada depois do envio (ver
# 4/4) para confirmar que o conteúdo chegou de facto, e não só que o `tar`
# saiu com código zero. Encontrado a 02/09/2026: um envio imprimiu "Enviado"
# sem o ficheiro ter mudado no servidor -- o `set -e`/`pipefail` não apanhou
# a falha, e só se notou porque um segundo deploy, com o mesmo conteúdo,
# voltou a reportar "ALTERADO" em vez de "inalterado".
impressao_remota() {
  ssh "$SERVIDOR" "cd '$DESTINO' 2>/dev/null && LOJA='${LOJAS[*]}' sudo -u '$UTILIZADOR_REMOTO' .venv/bin/python -c \"
import hashlib, os, pathlib
import assistente
h = hashlib.sha256(assistente._NUCLEO.encode())
for loja in sorted(os.environ['LOJA'].split()):
    for sub in ('prompt', 'knowledge'):
        for f in sorted((pathlib.Path(loja) / sub).glob('*.md')):
            h.update(f.read_bytes().replace(b'\r\n', b'\n'))
print(h.hexdigest()[:12])
\"" 2>/dev/null
}

local_impressao="$(impressao "$PYTHON" || true)"
remota_impressao="$(impressao_remota || true)"

if [ -z "$local_impressao" ] || [ -z "$remota_impressao" ]; then
  echo "Não consegui comparar o prompt (local='$local_impressao' remoto='$remota_impressao')."
  echo "Segue na mesma -- isto é informativo, não é um gate."
elif [ "$local_impressao" = "$remota_impressao" ]; then
  echo "Prompt inalterado ($local_impressao) -- a cache continua quente, este deploy é grátis."
else
  echo "Prompt ALTERADO ($remota_impressao -> $local_impressao)."
  echo "A cache vai ser reescrita nas próximas passagens: ~0,21 \$ (uma entrada de ~36K)."
  echo
  echo "Se tiveres mais alterações à base de conhecimento para hoje, agrupa-as num"
  echo "só deploy em vez de uma de cada vez -- cada deploy separado paga isto outra"
  echo "vez. A 31/08/2026, 6 deploys espalhados pelo dia custaram 0,77 \$, um quarto"
  echo "da fatura desse dia."
fi

echo
echo "== 4/4 · a enviar para $SERVIDOR:$DESTINO =="
# O que o servidor precisa para correr, escrito por extenso, mais a loja deste
# servidor. Uma allowlist e não uma exclusão: "tudo menos `lojas/`" parecia
# resolver o problema e não resolvia -- continuava a mandar `docs/`, e lá
# dentro vai o case-study da primeira instalação, com as políticas, os custos
# medidos e as decisões dessa loja. O servidor do cliente B recebia 41
# ficheiros sobre o cliente A.
#
# A regra que fica: **a raiz do repositório não é conteúdo de produção.** É
# uma bancada de trabalho da agência -- documentação, website, ficha de
# admissão, testes, notas. O que corre em produção é isto e mais nada:
#
#   os pontos de entrada     o que os units do systemd chamam, mais as
#                            ferramentas que o guião manda correr no servidor
#   os pacotes               o fecho de imports desses pontos de entrada
#   lojas/exemplo            o molde que o admissao/gerar.py lê em disco --
#                            precisa de lá estar para o provisionador (M2-C)
#   deploy/                  as units, o alertar.py do OnFailure=
#   requirements.txt         o pip install do venv do servidor
#
# Fora ficam, de propósito: docs/ (case-study de um cliente), documentos/ e
# entregas/ (material comercial), website/, .agents/, .github/, README.md,
# criar_loja.py (a ficha do cliente, que se preenche cá), e o
# test_assistente.py (o gate corre aqui antes de enviar, e no CI).
#
# admissao/ e descoberta/ passaram a ir com o M2-C: o provisionador.py precisa
# delas para criar o esqueleto da loja e as bases no primeiro provisioning.
# sincronizar.py entrou com o M2-E Pass 2 — é o que o sincronizar@.service
# corre; o canal partilhado (nucleo/agente_http.py) e o ledger de comandos
# (nucleo/livro_comandos.py) vão dentro de nucleo/.
#
# Acrescentar um módulo novo à raiz obriga a acrescentá-lo aqui. É o custo
# desta forma, e é deliberado: o esquecimento dá um ImportError no primeiro
# arranque, alto e imediato, em vez de uma fuga silenciosa de dados de outro
# cliente. O teste EnvioPorLoja verifica que a lista está fechada nos imports.
COMUNS=(
  assistente.py
  provisionador.py
  sincronizar.py
  passagem.py
  aprender.py
  aquecer.py
  casos_antigos.py
  eval.py
  exportar.py
  lacunas.py
  manutencao.py
  medir_deriva.py
  metricas.py
  reprocessar.py
  situacao.py
  verificar.py
  verificar_kb.py
  admissao
  comercio
  correio
  descoberta
  ia
  nucleo
  deploy
  lojas/exemplo
  requirements.txt
)

# Um nome mal escrito, ou um ficheiro que mudou de nome, sairia do arquivo em
# silêncio -- e o servidor arrancava sem ele. O `git archive` não se queixa de
# um pathspec que não casa com nada quando outros casam.
for caminho in "${COMUNS[@]}"; do
  if [ -z "$(git ls-tree --name-only HEAD -- "$caminho")" ]; then
    echo "A allowlist do deploy nomeia '$caminho', que não está em HEAD." >&2
    echo "Corrigir a lista COMUNS em deploy/enviar.sh. Nada foi enviado." >&2
    exit 1
  fi
done

git archive HEAD -- "${COMUNS[@]}" "${LOJAS[@]}" | ssh "$SERVIDOR" "
  set -e
  tar -x -C '$DESTINO'
  chown -R '$UTILIZADOR_REMOTO:$UTILIZADOR_REMOTO' '$DESTINO'
"

# Confirma que o conteúdo chegou de facto -- "o tar saiu sem erro" não é o
# mesmo que "o servidor tem o ficheiro certo" (ver nota em impressao_remota).
# Só faz sentido quando o prompt/base mudou: se já estava inalterado antes do
# envio, o local e o remoto batem por definição e esta verificação não diz nada.
#
# A exceção é um host novo entre o `preparar-host.sh base` e o `instalar`
# (runbook D.3.2): ainda não tem .venv, e a impressão digital não tem com que
# correr -- não é o conteúdo que falta. Aí, e só aí, quem confirma o envio é o
# passo seguinte, que é obrigatório: o `instalar` prova, antes de qualquer
# escrita privilegiada, que a árvore é byte a byte o payload da referência
# root-owned (comparar_payload), e pára se não for. Essa prova cobre a COMUNS
# inteira mas só a COMUNS, por isso o caso só vale com LOJA_DIR=lojas/exemplo,
# que já lá vai. Encontrado a 29/09/2026, no primeiro bootstrap numa VPS limpa.
#
# "Por instalar" = a árvore é a do bootstrap, a referência já lá está, e não
# há nada do que o `instalar` cria (.venv, env/, estado/). Qualquer outro
# estado sem impressão digital -- venv partido, `instalar` a meio, referência
# em falta, outra loja, ssh que falhou -- continua a ser erro.
SONDA_POR_INSTALAR='
[ -d "$REFERENCIA_REMOTA" ] && [ ! -L "$REFERENCIA_REMOTA" ] || exit 0
for caminho in .venv env estado; do
  if [ -e "$DESTINO_REMOTO/$caminho" ] || [ -L "$DESTINO_REMOTO/$caminho" ]; then exit 0; fi
done
echo por-instalar
'
host_por_instalar() {
  local loja
  [ "$DESTINO" = "$RAIZ_DO_BOOTSTRAP" ] || return 1
  for loja in "${LOJAS[@]}"; do
    [ "${loja%/}" = lojas/exemplo ] || return 1
  done
  [ "$(ssh "$SERVIDOR" \
    "DESTINO_REMOTO='$DESTINO' REFERENCIA_REMOTA='$REFERENCIA_DO_BOOTSTRAP' sh -c '$SONDA_POR_INSTALAR'" \
    2>/dev/null)" = por-instalar ]
}

confirmado=sim
if [ -n "$local_impressao" ] && [ "$local_impressao" != "$remota_impressao" ]; then
  impressao_pos_envio="$(impressao_remota || true)"
  if [ "$impressao_pos_envio" = "$local_impressao" ]; then
    :
  elif [ -z "$impressao_pos_envio" ] && host_por_instalar; then
    confirmado=pelo-instalar
  else
    echo
    echo "ERRO: o envio terminou sem erro, mas o servidor continua com" >&2
    echo "'$impressao_pos_envio', não com '$local_impressao'. Corre o deploy outra vez." >&2
    if [ -z "$impressao_pos_envio" ]; then
      echo "Sem impressão digital: o python do venv do servidor falhou ou falta, e" >&2
      echo "isto não é um host novo por instalar (runbook D.3.2). Rever o venv." >&2
    fi
    exit 1
  fi
fi

echo
if [ "$confirmado" = pelo-instalar ]; then
  cat <<FIM
Enviado, mas NÃO confirmado aqui: host novo por instalar (sem .venv, env/ nem
estado/; referência em $REFERENCIA_DO_BOOTSTRAP), e a impressão digital precisa
do venv, que só o instalar cria. A confirmação é o passo seguinte, obrigatório:
prova byte a byte que $DESTINO é o payload da referência antes de qualquer
escrita privilegiada, e pára se não for.

  ssh $SERVIDOR 'bash $REFERENCIA_DO_BOOTSTRAP/deploy/preparar-host.sh instalar'
FIM
else
  echo "Enviado e confirmado no servidor. O .env e o assistente.db não fazem parte do"
  echo "git archive e ficaram intocados. Se requirements.txt mudou, falta correr o"
  echo "pip install no venv do servidor."
fi

# `tar -x` escreve por cima e nunca apaga. Um servidor que tenha recebido
# deploys anteriores a esta allowlist continua a ter em disco o que já lá foi
# posto -- incluindo docs/ com o case-study de outro cliente. Este script não
# apaga nada em máquinas de clientes: quem apaga é uma pessoa que olhou
# primeiro. O que está aqui só olha.
ANTIGOS="docs documentos website .agents .github criar_loja.py test_assistente.py README.md"

# Um caminho de cada vez, e sai sempre com zero quando conseguiu olhar.
#
# Era `ls -d` sobre a lista toda: o `ls` imprime os que existem mas sai com
# não-zero se *algum* não existir, e com `pipefail` o `if` lia isso como "não
# há nada". O aviso desaparecia exatamente no caso normal -- um servidor que
# tenha só o `docs/` a mais. Encontrado na segunda revisão.
#
# O 9 é "não cheguei a olhar": separa a pasta que não existe de uma falha de
# ligação, que o ssh reporta com 255. Sem essa separação, um servidor
# inacessível ficava indistinguível de um servidor limpo.
SONDA_DE_RESTOS='
cd "$DESTINO_REMOTO" 2>/dev/null || exit 9
for caminho in $ANTIGOS_REMOTOS; do
  if [ -e "$caminho" ]; then echo "$caminho"; fi
done
exit 0
'

restos=""
estado_sonda=0
restos="$(ssh "$SERVIDOR" \
  "DESTINO_REMOTO='$DESTINO' ANTIGOS_REMOTOS='$ANTIGOS' sh -c '$SONDA_DE_RESTOS'")" \
  || estado_sonda=$?

if [ "$estado_sonda" -eq 9 ]; then
  echo
  echo "Não consegui entrar em $DESTINO para verificar restos de deploys"
  echo "anteriores. Nada foi alterado por causa disto."
elif [ "$estado_sonda" -ne 0 ]; then
  echo
  echo "AVISO: não consegui verificar restos de deploys anteriores (ssh saiu"
  echo "com $estado_sonda). Não quer dizer que o servidor esteja limpo -- quer"
  echo "dizer que ninguém olhou."
elif [ -n "$restos" ]; then
  echo
  echo "AVISO: este servidor tem ficheiros de deploys anteriores que a allowlist"
  echo "já não envia:"
  echo "$restos" | sed 's/^/  /'
  echo "Se algum for de outro cliente (docs/case-study/), tem de sair."
  echo "Para ver o que lá está:"
  echo "  ssh $SERVIDOR 'ls -la $DESTINO'"
  echo "A remoção é manual e é uma decisão sua -- este script nunca apaga nada"
  echo "na máquina do cliente."
fi
