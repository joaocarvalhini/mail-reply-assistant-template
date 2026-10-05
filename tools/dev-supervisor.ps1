# MRA Dev Supervisor (V0): ponto de entrada em PowerShell.
#
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa"
#   .\tools\dev-supervisor.ps1 -FicheiroTarefa .\tarefa.md
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa" -DryRun
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa" -Complexa   # Claude com Opus
#   .\tools\dev-supervisor.ps1 -Smoke
#
# Corre a partir da raiz de uma worktree dedicada. Este ficheiro só entrega a
# tarefa ao Python, e nunca a escreve em disco: vai pelo stdin do processo, em
# memória e em UTF-8 (--tarefa-stdin). Não vai como argumento, porque o
# PowerShell 5.1 parte aspas dentro de argumentos de programas nativos, nem
# por um pipe do PowerShell (`$Tarefa | & python ...`): com um pipe, o
# PowerShell mata o Python ao primeiro Ctrl+C, a meio da limpeza (o trinco
# ficava órfão e o relatório por escrever); sem pipe, espera por ele, como
# aqui. Guardas, agentes, testes e relatório vivem em dev_supervisor.py, que
# se testa com o unittest do repositório.
#
# Códigos de saída: 0 APPROVE, 10 REVISE, 20 HUMAN, 30 ABORT, 130 cancelado.

[CmdletBinding()]
param(
    [Parameter(Position = 0)][string]$Tarefa,
    [string]$FicheiroTarefa,
    [switch]$DryRun,
    [switch]$Smoke,
    [switch]$Complexa,
    [string]$ModeloClaude,
    [string]$EsforcoClaude,
    [string]$ModeloCodex,
    [string]$EsforcoCodex,
    [string]$TimeoutClaude,
    # O que sobrar (uma tarefa sem aspas, partida em palavras) recusa-se sem
    # se mostrar: sem isto, o PowerShell citava-o no erro de argumentos.
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Resto
)

$ErrorActionPreference = "Stop"

if ($Resto) {
    Write-Host "Argumentos a mais: poe a tarefa entre aspas (os valores nao se mostram)."
    exit 2
}

# O mesmo Python que o deploy\correr.ps1 usaria: o .venv do projeto, se
# existir; senão o do PATH. O supervisor só precisa da biblioteca padrão, mas
# as suites que ele corre precisam das dependências do requirements.txt.
$projeto = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $projeto ".venv\Scripts\python.exe"
if (Test-Path $venv) {
    $python = $venv
} else {
    $comando = Get-Command python -ErrorAction SilentlyContinue
    if (-not $comando) {
        Write-Host "Python nao encontrado (nem .venv nem PATH)."
        exit 2
    }
    $python = $comando.Source
}

# Um argumento para a linha de comando de um processo Windows (as regras do
# CommandLineToArgvW). Nenhum argumento legítimo leva aspas: caminhos e
# nomes de modelo não as têm, e a tarefa nunca vai por aqui. Este ficheiro
# nunca mostra um valor recebido: a consola é um sink, e só o Python a
# sanitiza (os valores seguem para ele, que valida e explica).
function Citar([string]$Argumento) {
    if ($Argumento.Contains('"')) {
        throw "Um argumento tem aspas e foi recusado (o valor nao se mostra)."
    }
    if ($Argumento -eq "" -or $Argumento -match '\s') {
        return '"' + ($Argumento -replace '(\\+)$', '$1$1') + '"'
    }
    return $Argumento
}

$argumentos = @((Join-Path $PSScriptRoot "dev_supervisor.py"))
$entrada = $null
if ($Smoke) {
    $argumentos += "--smoke"
} elseif ($FicheiroTarefa) {
    # Absoluto (o Python não corre na pasta atual do PowerShell), sem o
    # Resolve-Path: esse falhava num ficheiro que não existe e mostrava o
    # caminho. Quem lê o ficheiro, e diz o que falhou, é o Python.
    $caminho = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($FicheiroTarefa)
    $argumentos += @("--ficheiro-tarefa", $caminho)
} elseif ($Tarefa) {
    $argumentos += "--tarefa-stdin"
    $entrada = $Tarefa
} else {
    Write-Host 'Uso: .\tools\dev-supervisor.ps1 "Descricao da tarefa"   (ou -FicheiroTarefa, -Smoke)'
    exit 2
}
if ($DryRun) { $argumentos += "--dry-run" }
if ($Complexa) { $argumentos += "--complexa" }
if ($ModeloClaude) { $argumentos += @("--modelo-claude", $ModeloClaude) }
if ($EsforcoClaude) { $argumentos += @("--esforco-claude", $EsforcoClaude) }
if ($ModeloCodex) { $argumentos += @("--modelo-codex", $ModeloCodex) }
if ($EsforcoCodex) { $argumentos += @("--esforco-codex", $EsforcoCodex) }
if ($TimeoutClaude) { $argumentos += @("--timeout-claude", $TimeoutClaude) }

# Sem mexer no ambiente (nem PYTHONUTF8): as suites que o supervisor corre
# herdam-no e têm de correr como correriam à mão. O stdout e o stderr ficam
# na consola, como com o operador &: o Python vê um terminal.
$info = New-Object System.Diagnostics.ProcessStartInfo
$info.FileName = $python
$info.Arguments = ($argumentos | ForEach-Object { Citar ([string]$_) }) -join " "
$info.UseShellExecute = $false
$info.RedirectStandardInput = ($null -ne $entrada)
$processo = [System.Diagnostics.Process]::Start($info)
try {
    if ($null -ne $entrada) {
        $bytes = (New-Object System.Text.UTF8Encoding $false).GetBytes($entrada)
        $processo.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length)
        $processo.StandardInput.Close()
    }
    $processo.WaitForExit()
} finally {
    # Um Ctrl+C chega também ao Python, que mata os filhos, fecha o run e
    # sai: espera-se por ele, para a consola não voltar a meio da limpeza.
    if (-not $processo.HasExited) { $processo.WaitForExit() }
}
exit $processo.ExitCode
