"""Knowledge Discovery V1 — camada paralela de candidatos a conhecimento.

Decisão: docs/decisoes/2026-09-16-knowledge-discovery-v1.md. Os candidatos
vivem em `estado/<loja>/descoberta.db`, são revistos por humanos, e só depois
(numa macro posterior) podem ser materializados na KB Markdown, que este
pacote nunca toca.

- `candidatos` — o contrato: tipos, estados, dedupe, força de evidência.
- `registo`    — a persistência SQLite por loja (candidatos, corridas,
                 evidências; esquema v3).
- `revisao`    — as decisões humanas, sempre com quem e quando.
- `web`        — a fronteira de rede, e a única: todo o HTTP da descoberta,
                 `robots.txt` incluído, passa por `web.buscar()`.
- `paginas`    — que páginas ler: sementes da ficha, ligações da homepage,
                 política de domínio, robots e um limite. Escolhe, não lê.
- `texto`      — do HTML obtido ao texto limpo (KD-3): determinístico, sem
                 rede e sem modelo. Lê o corpo que a fronteira já trouxe;
                 nunca volta a pedir nada.
- `recolha`    — da seleção aos documentos (KD-4): cada página vira
                 `Documento` ou `Falha`, e as falhas contam para a corrida.
- `extracao`   — a leitura com modelo (KD-4): uma chamada por página (ou por
                 pedaço da mesma página), saída validada contra o vocabulário
                 fechado, uso de tokens somado. O modelo é injetado; o
                 módulo não sabe quem o serve.
- `agregacao`  — dos achados aos candidatos (KD-4): agrupamento, dedupe com
                 ids canónicos, conflitos determinísticos, e as perguntas ao
                 lojista por template do catálogo -- só com corrida completa.

O domínio -- candidatos, registo, revisao -- continua sem rede e sem modelo
de IA. A extracao e a agregacao recebem o modelo por injeção e nunca o
constroem: quem o cria é a CLI (`criar_loja.py --descobrir`), via
`ia.criar(cfg)`. O `web` é infraestrutura: importa o domínio, nunca o
contrário, e a guarda `SemRedeSemModelo` em test_descoberta.py impõe que ele
seja o único ficheiro do pacote a saber o que é um socket.
"""
