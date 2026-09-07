# Corre uma passagem do assistente e acrescenta a saída ao log.
#
# É este o ficheiro que o Agendador de Tarefas executa, e não o Python
# diretamente, por duas razões: o pythonw.exe descarta o stdout (perdia-se o
# log) e o python.exe faz piscar uma janela de consola de dois em dois minutos,
# o que é insuportável numa máquina de trabalho.
#
# O log vai para estado/<loja>/logs/, pela mesma razão que a base de dados:
# duas lojas na mesma máquina não podem escrever para o mesmo sítio. Uma
# pasta logs/ partilhada não perdia emails como a base partilhada perdia, mas
# tornava impossível ler o que aconteceu a uma loja sem o que aconteceu à
# outra pelo meio.

$ErrorActionPreference = "Stop"

# A pasta do projeto é a que está acima desta.
$projeto = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projeto ".venv\Scripts\python.exe"
$script = Join-Path $projeto "assistente.py"

# Qual é a loja: a variável de ambiente ganha, senão lê-se o .env, que é onde
# uma instalação a põe. Sem nenhuma das duas, corre-se na mesma e deixa-se o
# Python falhar com a mensagem dele, que explica o problema melhor do que
# qualquer coisa que se escrevesse aqui.
$lojaDir = $env:LOJA_DIR
if (-not $lojaDir) {
    $env_file = Join-Path $projeto ".env"
    if (Test-Path $env_file) {
        $linha = Select-String -Path $env_file -Pattern '^\s*LOJA_DIR\s*=\s*(.+?)\s*$' |
            Select-Object -First 1
        if ($linha) { $lojaDir = $linha.Matches[0].Groups[1].Value.Trim('"').Trim("'") }
    }
}
if ($lojaDir) { $nomeLoja = Split-Path -Leaf $lojaDir } else { $nomeLoja = "_sem-loja" }

$pastaLogs = Join-Path $projeto (Join-Path "estado" (Join-Path $nomeLoja "logs"))
$log = Join-Path $pastaLogs ("assistente-" + (Get-Date -Format "yyyy-MM") + ".log")

if (-not (Test-Path $pastaLogs)) {
    New-Item -ItemType Directory -Path $pastaLogs -Force | Out-Null
}

if (-not (Test-Path $python)) {
    "$(Get-Date -Format s) | erro | .venv nao encontrado em $python" |
        Out-File -FilePath $log -Append -Encoding utf8
    exit 1
}

Set-Location $projeto
& $python $script 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
exit $LASTEXITCODE
