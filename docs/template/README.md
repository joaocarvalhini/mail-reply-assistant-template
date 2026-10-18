---
title: Mail Reply Assistant — arquitetura
type: reference
status: implemented
tags:
  - template
  - architecture
---

# Mail Reply Assistant — arquitetura

> **Pergunta que este documento responde:** como está isto organizado, e
> onde é que se mexe para cada tipo de alteração?

Um assistente que lê a caixa de apoio ao cliente de uma loja online, decide
entre rascunhar, escalar ou descartar, e escreve o rascunho no Outlook.
**Nunca envia.**

## A regra que decide todo o resto

A aplicação nunca pediu a permissão `Mail.Send` ao Microsoft Graph. Não é uma
regra no código que alguém possa contornar: é uma permissão que não existe. O
pior resultado possível de qualquer falha — um bug, uma alucinação, um prompt
injetado por um cliente — é um rascunho errado que uma pessoa lê e apaga.

Isto está reforçado em três sítios, de propósito:

1. `nucleo/protocolos.py` não declara nenhuma operação de envio, **nem um stub
   que levante `NotImplementedError`** — um método com esse nome apareceria em
   qualquer autocompletar e convidava alguém a implementá-lo.
2. `correio/outlook.py` não tem código de envio nenhum.
3. Um teste (`ConformidadeDoCorreio`) falha se aparecer no protocolo um método
   cujo nome contenha "enviar", "send" ou "responder".

Ao pedir as permissões no Azure, peça **`Mail.ReadWrite` e mais nada**.

## As camadas

Os imports entre camadas apontam para baixo. O teste `Camadas` verifica com
`ast` os pacotes `nucleo/`, `correio/`, `comercio/` e `admissao/`;
`ia/` ainda não está incluído nessa verificação. A tabela descreve a
organização do código, não uma garantia de cobertura integral por esse teste.

| Camada | Pasta | O que é |
|---|---|---|
| 0 | `nucleo/protocolos.py` | Os contratos: `Correio`, `Comercio` e `Modelo`. Não importa nada do projeto |
| 1 | `nucleo/{texto,http,taxonomia,esquemas,custo}.py` | Folhas. Não importam nada do projeto |
| 1 | `nucleo/ficheiros.py` | Folha. Escrita atómica e durável de ficheiros (temp, fsync, `os.replace`), a primitiva partilhada do host. Não importa nada do projeto |
| 1 | `nucleo/uri_sqlite.py` | Folha. O URI de leitura de uma base SQLite, com o caminho escrito (`quote`). Não importa nada do projeto |
| 2 | `nucleo/{config,triagem,prompt,registo,anexos,modelo}.py` | O motor. Usa os contratos, sem conhecer os fornecedores |
| 2 | `nucleo/agente_http.py` | O motor. As primitivas neutras de quem fala com o plano de agente: forma do token e do UUID, validação da `AGENTE_URL` e canal HTTP com retentativa partilhada (`nucleo/http.py`) |
| 2 | `nucleo/livro.py` | O motor. O ledger local canónico de provisioning do host (`estado/.host/provisionador.db`), em SQLite |
| 2 | `nucleo/livro_comandos.py` | O motor. O ledger local de comandos de uma loja (`estado/<slug>/comandos.db`), à parte do de provisioning |
| 2 | `nucleo/credito.py` | O motor. O crédito de IA do runtime (BR-02): dinheiro em micros, teto por chamada, reserva atómica na cópia local da lease (`lease_local` na `assistente.db`, via `nucleo/registo.py`) e o contrato do fio. Importa só `custo` e `registo` |
| 2 | `nucleo/pausa.py` | O motor. A pausa de uma loja: a marca `estado/<loja>/pausada`, o efeito dos comandos `pausar`/`retomar` |
| 3 | `correio/`, `comercio/`, `ia/` | Adaptadores, fábricas e dublês. Irmãos: nenhum importa o outro |
| 4 | `passagem.py` | A raiz de composição: reúne correio, comércio e IA |
| 5 | `assistente.py` | A fachada. ~200 linhas de reexport |
| 3 | `admissao/` | A admissão de uma loja. Importa o `nucleo` e nada mais; **nunca o `assistente`**, porque corre antes de haver `.env` |

`nucleo/modelo.py` prepara o pedido e valida a decisão; `ia/` trata a API do
fornecedor. O contrato `Modelo` expõe `modelo`, `responder()` e
`contar_tokens()`. `ia.criar(cfg)` seleciona por `FORNECEDOR_IA`: `anthropic`
é o adaptador real, `falso` é um dublê de ensaio. `responder()` devolve texto
e uso normalizado, com contadores de entrada, saída, escrita e leitura de
cache separados. As assinaturas completas vivem em
[`nucleo/protocolos.py`](../../nucleo/protocolos.py).

Nenhum módulo de `nucleo/` conhece uma loja. `ConfiguracaoDaLoja` percorre
todas as lojas de `lojas/` e falha se o nome comercial de alguma aparecer
dentro de `config.py`, `prompt.py` ou `modelo.py`.

**`assistente.py` não é um pacote de propósito.** Um pacote com o mesmo nome
colidia com o ficheiro e obrigava a `python -m assistente` no `correr.ps1`, no
`enviar.sh` e no `.service`. Assim os doze satélites, os testes e o deploy
continuam a importar de um sítio só.

## A loja

Tudo o que é de uma loja vive numa pasta, e é essa pasta que se copia:

```
lojas/                          CONFIGURAÇÃO — versionada
  exemplo/                      o esqueleto genérico, de onde se copia
  a-sua-loja/
    loja.toml                   o que a loja é e diz
    knowledge/                  a única fonte que o modelo pode citar
    prompt/voz.md               como esta loja escreve
    prompt/exemplos.md
    blocklist.txt
    casos.json                  o banco de ensaio desta loja
    fixtures/                   imagens usadas por casos de ensaio
    shopify-app/                o manifesto da app desta loja

estado/                         ESTADO — nunca versionado
  a-sua-loja/
    assistente.db               cursor da caixa e registo de decisões
    backups/                    cópias da base, feitas pelo manutencao.py
    logs/                       só no Windows; no Linux vai para o journal

.env                            segredos e ambiente da instalação — nunca versionado
```

As duas primeiras são pastas irmãs de propósito. Uma é lida e revista por
pessoas e vai para o git; a outra é escrita pela máquina e nunca lá deve
chegar. Uma só pasta por loja, com as duas coisas lá dentro, foi como uma
base de dados partilhada passou despercebida.

A divisão entre o `loja.toml` e o `.env` é semântica, não técnica. O `.env`
muda de máquina para máquina; o `loja.toml` é igual em todas as máquinas dessa
loja. O `.env` continua a poder sobrepor qualquer valor.

### Várias lojas na mesma máquina

Cada loja tem o seu estado, e a separação é por convenção e não por
configuração: `lojas/x` dá `estado/x`. Não há nome de base de dados para
escolher, e por isso não há forma de o escolher mal.

Isto foi uma correção. `DB_FILE` tinha a omissão fixa `assistente.db`: duas
lojas na mesma máquina escreviam para o mesmo ficheiro e partilhavam o cursor
da caixa — uma chave só, `meta.chave = 'cursor'`. A loja cuja passagem
corresse a seguir empurrava a da outra para diante, e essa passava a **saltar
emails de clientes em silêncio**. A classe `EstadoPorLoja` fixa isto em nove
testes; `EstadoForaDoGit` garante que nada de estado pode ser comitado.

Se dois `LOJA_DIR` diferentes acabarem no mesmo nome de pasta, o assistente
pára no arranque com uma marca de dono em `estado/<nome>/loja.txt`, em vez de
os deixar partilhar o cursor sem se ver.

O reverso da mesma moeda: o estado está amarrado ao nome da pasta, e
**renomear uma loja não move o estado**. É uma operação com procedimento
próprio — mover as duas pastas e corrigir a marca — descrito em
[[como-acrescentar-uma-loja#renomear-uma-loja|Renomear uma loja]]. Feita a
meio, custa os emails que chegaram na janela da mudança.

> [!IMPORTANT] Não há loja por omissão
> Uma variável, `LOJA_DIR`, diz qual é a loja; a `knowledge/`, o `prompt/`, a
> blocklist e os casos derivam dela. Sem ela o assistente não arranca.
>
> Isto foi uma correção, não um desenho inicial. A pasta era `loja/` codificada
> no `config.py`, com a base de conhecimento de um cliente a sério lá dentro:
> uma instalação nova que se esquecesse de a apontar não falhava — respondia a
> clientes com a assinatura e as políticas da loja anterior, e o primeiro sinal
> era um email já enviado. A classe `SemLojaPorOmissao` fixa isto em seis
> testes.

## O prompt

O prompt de sistema é montado assim; a representação de cache pertence ao
adaptador de IA. O tamanho depende da voz, exemplos e conhecimento da loja:

```
_NUCLEO (nucleo/prompt.py, genérico)
  + {voz}      -> <LOJA_DIR>/prompt/voz.md
  + {exemplos} -> <LOJA_DIR>/prompt/exemplos.md
  + {base}     -> <LOJA_DIR>/knowledge/*.md
```

Os fragmentos entram por `str.replace()` e só depois corre **um** `.format()`
sobre o todo. A ordem não é estética: o `replace` é cego a chavetas, e é assim
que as chavetas duplicadas dos exemplos chegam intactas ao `format` e colapsam
lá, uma vez só.

> [!CAUTION] Um carácter de deriva no prompt custa dinheiro, e em silêncio
> O prefixo é um bloco em cache. Se mudar um byte, a cache é invalidada e
> **todos** os emails passam a pagar escrita (2× o preço de entrada) em vez de
> leitura (0,1×). Não há erro, não há alerta: só a fatura sobe.
>
> Por isso `PromptByteIdentico` fixa dois `sha256` — do molde montado com a
> loja de exemplo e uma base fixa, e dos primeiros 4096 caracteres. Não os
> regenere para "pôr o teste verde": se ficaram vermelhos, ou a alteração era
> intencional (e aí sim, regenera-se e escreve-se porquê no commit) ou
> partiu-se alguma coisa.
>
> **Os hashes atuais foram regenerados uma vez, a 06/09/2026.** Os anteriores
> tinham sido calculados com o nome e os fragmentos de prompt da primeira loja
> lá dentro: fixavam o prompt *dessa loja*, e mantê-los verdes obrigava o
> template a arrastar consigo a identidade de um cliente. Os de hoje são os do
> template. A regra de não os regenerar volta a valer inteira a partir daqui.
>
> Estes hashes **não** protegem a cache de uma instalação — cada loja tem a sua
> voz e a sua base, e o prefixo dela é outro. Quem faz isso em produção é a
> impressão digital do `deploy/enviar.sh`, que compara o prompt local com o do
> servidor antes de enviar.

## O que fica fora do modelo, de propósito

Provar a identidade de quem escreve, somar prazos, triar ruído e validar a
decisão vivem em código determinístico. Cada uma foi para lá porque o modelo
mostrou, em produção, que a executava mal. A fronteira foi movida com
evidência, não desenhada à partida.

O caso mais importante é `comercio/shopify.py`:

```python
@property
def pode_revelar(self) -> bool:
    return self.encomenda is not None and self.confianca in ("exata", "alta")
```

São quatro níveis de confiança e só dois libertam os dados para o prompt. O
nível intermédio está excluído de propósito: é onde há indícios mas não há
prova, e é exatamente aí que um engano mostra a encomenda de outra pessoa.

## Testes

```bash
python -m unittest test_assistente               # sem rede nem credenciais; total no resultado
LOJA_DIR=lojas/exemplo python eval.py --triagem  # a triagem determinística, grátis
```

Zero dependências de desenvolvimento — nem `pytest`, nem linter, nem
verificador de tipos. É uma característica, não uma omissão: faz parte do que
torna isto entregável a um cliente que o tem de manter sozinho.

## Related

- [[admissao-de-uma-loja|Admissão de uma loja]]
- [[como-acrescentar-uma-loja|Como acrescentar uma loja]]
- [[guiao-de-onboarding|Guião de onboarding de uma loja nova]]
- [[como-acrescentar-um-fornecedor|Como acrescentar um fornecedor de correio]]
- [[como-acrescentar-uma-plataforma-de-comercio|Como acrescentar uma plataforma de comércio]]
