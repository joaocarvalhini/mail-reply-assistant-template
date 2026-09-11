"""Admissão de uma loja: do sim do cliente até aos ficheiros de `lojas/<nome>/`.

Camada 3. Importa `nucleo` e mais nada do projeto.

**Não importa o `assistente`**, de propósito: a admissão corre antes de existir
um `.env`, e o `carregar_config` sai com erro sem `ANTHROPIC_API_KEY`. É a única
ferramenta do repositório que não lê o ambiente — a loja entra por `--loja`.

    campos.py       a tabela. Fonte única do formulário, do mapa, da validação,
                    do seguimento e dos moldes
    ficha.py        ler e escrever a ficha, com histórico e cópias
    validacao.py    o estado de cada campo e a coerência entre campos
    guardas.py      as invariantes verificadas antes de escrever
    moldes.py       a prosa controlada
    formulario.py   os Markdown que o cliente lê
    onboarding.py   a ponte do onboarding.json do website para a ficha
"""
