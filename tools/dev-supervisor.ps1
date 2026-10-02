# MRA Dev Supervisor (V0): ponto de entrada em PowerShell.
#
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa"
#   .\tools\dev-supervisor.ps1 -FicheiroTarefa .\tarefa.md
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa" -DryRun
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa" -Complexa   # Claude com Opus
#   .\tools\dev-supervisor.ps1 -Smoke
#
# Corre a partir da raiz de uma worktree dedicada. Este ficheiro só entrega a
# tarefa ao Python: escreve-a num ficheiro UTF-8 temporário em vez de a passar
# como argumento, porque o PowerShell 5.1 parte aspas dentro de argumentos de
# programas nativos e troca acentos por '?' num pipe. Guardas, agentes, testes
# e relatório vivem em dev_supervisor.py, que se testa com o unittest do
# repositório.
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
    [int]$TimeoutClaude
)

$ErrorActionPreference = "Stop"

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

$argumentos = @((Join-Path $PSScriptRoot "dev_supervisor.py"))
$temporario = $null
try {
    if ($Smoke) {
        $argumentos += "--smoke"
    } elseif ($FicheiroTarefa) {
        $argumentos += @("--ficheiro-tarefa", (Resolve-Path $FicheiroTarefa).Path)
    } elseif ($Tarefa) {
        $temporario = [System.IO.Path]::GetTempFileName()
        [System.IO.File]::WriteAllText($temporario, $Tarefa, (New-Object System.Text.UTF8Encoding $false))
        $argumentos += @("--ficheiro-tarefa", $temporario)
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
    # herdam-no e têm de correr como correriam à mão.
    & $python @argumentos
    $codigo = $LASTEXITCODE
} finally {
    if ($temporario) { Remove-Item -LiteralPath $temporario -Force -ErrorAction SilentlyContinue }
}
exit $codigo
