# MRA Dev Supervisor (V0): ponto de entrada em PowerShell.
#
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa"
#   .\tools\dev-supervisor.ps1 -FicheiroTarefa .\tarefa.md
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa" -DryRun
#   .\tools\dev-supervisor.ps1 "Descricao da tarefa" -Complexa   # Claude com Opus
#   .\tools\dev-supervisor.ps1 -Smoke
#   .\tools\dev-supervisor.ps1 -Ledger                            # métricas dos runs (V0.5)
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

# Os argumentos chegam crus em $args e leem-se aqui, dentro do try. Com
# param(), o PowerShell fazia o binding antes de o script correr e, num
# argumento que nao conseguisse ligar (um interruptor com valor, um nome
# desconhecido ou ambiguo, um caminho com um drive que nao existe), mostrava-o
# no erro. Nenhuma mensagem deste ficheiro mostra um valor recebido: a consola
# e um sink, e so o Python a sanitiza; as mensagens daqui sao fixas, e os
# valores seguem para o Python, que os valida e explica.
$ErrorActionPreference = "Stop"

function Recusar([string]$Mensagem) {
    Write-Host "$Mensagem (os valores nao se mostram)."
    Write-Host 'Uso: .\tools\dev-supervisor.ps1 "Descricao da tarefa" [-DryRun] [-Complexa]   (ou -FicheiroTarefa <caminho>, -Smoke, -Ledger)'
    exit 2
}

# Um argumento para a linha de comando de um processo Windows (as regras do
# CommandLineToArgvW). Nenhum argumento legitimo leva aspas: caminhos e
# nomes de modelo nao as tem, e a tarefa nunca vai por aqui.
function Citar([string]$Argumento) {
    if ($Argumento.Contains('"')) {
        Recusar "Um argumento tem aspas e foi recusado"
    }
    if ($Argumento -eq "" -or $Argumento -match '\s') {
        return '"' + ($Argumento -replace '(\\+)$', '$1$1') + '"'
    }
    return $Argumento
}

$etapa = "ler os argumentos"
try {
    $comValor = @{ "tarefa" = "Tarefa"; "ficheirotarefa" = "FicheiroTarefa";
                   "modeloclaude" = "ModeloClaude"; "esforcoclaude" = "EsforcoClaude";
                   "modelocodex" = "ModeloCodex"; "esforcocodex" = "EsforcoCodex";
                   "timeoutclaude" = "TimeoutClaude"; "classe" = "Classe";
                   "idtarefa" = "IdTarefa" }
    $interruptores = @{ "dryrun" = "DryRun"; "smoke" = "Smoke"; "complexa" = "Complexa";
                        "ledger" = "Ledger" }
    $opcoes = @{}
    $i = 0
    while ($i -lt $args.Count) {
        $argumento = [string]$args[$i]
        $i += 1
        # Um nome de opcao: um hifen e so letras, com `:` se o valor vier
        # colado (-DryRun:$false). O resto e a tarefa, que so ha uma.
        if ($argumento -notmatch '^-([A-Za-z]+)(:?)$') {
            if ($opcoes.ContainsKey("Tarefa")) { Recusar "Argumentos a mais: poe a tarefa entre aspas" }
            $opcoes["Tarefa"] = $argumento
            continue
        }
        $nome = $Matches[1].ToLowerInvariant()
        $colado = $Matches[2] -eq ":"
        if ($interruptores.ContainsKey($nome)) {
            $ligado = $true
            if ($colado) {
                if ($i -ge $args.Count -or $args[$i] -isnot [bool]) { Recusar "Um interruptor so aceita `$true ou `$false" }
                $ligado = $args[$i]
                $i += 1
            }
            $opcoes[$interruptores[$nome]] = $ligado
        } elseif ($comValor.ContainsKey($nome)) {
            if ($i -ge $args.Count) { Recusar "Falta o valor de uma opcao" }
            if ($opcoes.ContainsKey($comValor[$nome])) { Recusar "Uma opcao repetida" }
            $opcoes[$comValor[$nome]] = [string]$args[$i]
            $i += 1
        } else {
            Recusar "Uma opcao que o supervisor nao conhece"
        }
    }

    # O mesmo Python que o deploy\correr.ps1 usaria: o .venv do projeto, se
    # existir; senao o do PATH. O supervisor so precisa da biblioteca padrao,
    # mas as suites que ele corre precisam das dependencias do requirements.txt.
    $etapa = "encontrar o Python"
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

    $etapa = "preparar os argumentos do Python"
    $argumentos = @((Join-Path $PSScriptRoot "dev_supervisor.py"))
    $entrada = $null
    if ($opcoes["Smoke"]) {
        $argumentos += "--smoke"
    } elseif ($opcoes["Ledger"]) {
        $argumentos += "--ledger"
    } elseif ($opcoes["FicheiroTarefa"]) {
        # Absoluto (o Python nao corre na pasta atual do PowerShell); um
        # caminho que nao se resolva cai no catch, sem se mostrar. Quem le o
        # ficheiro, e diz o que falhou, e o Python.
        $etapa = "resolver o caminho da tarefa"
        $caminho = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($opcoes["FicheiroTarefa"])
        $argumentos += @("--ficheiro-tarefa", $caminho)
    } elseif ($opcoes["Tarefa"]) {
        $argumentos += "--tarefa-stdin"
        $entrada = $opcoes["Tarefa"]
    } else {
        Recusar "Falta a tarefa"
    }
    if ($opcoes["DryRun"]) { $argumentos += "--dry-run" }
    if ($opcoes["Complexa"]) { $argumentos += "--complexa" }
    if ($opcoes["Classe"]) { $argumentos += @("--classe", $opcoes["Classe"]) }
    if ($opcoes["IdTarefa"]) { $argumentos += @("--id-tarefa", $opcoes["IdTarefa"]) }
    if ($opcoes["ModeloClaude"]) { $argumentos += @("--modelo-claude", $opcoes["ModeloClaude"]) }
    if ($opcoes["EsforcoClaude"]) { $argumentos += @("--esforco-claude", $opcoes["EsforcoClaude"]) }
    if ($opcoes["ModeloCodex"]) { $argumentos += @("--modelo-codex", $opcoes["ModeloCodex"]) }
    if ($opcoes["EsforcoCodex"]) { $argumentos += @("--esforco-codex", $opcoes["EsforcoCodex"]) }
    if ($opcoes["TimeoutClaude"]) { $argumentos += @("--timeout-claude", $opcoes["TimeoutClaude"]) }
    $linha = ($argumentos | ForEach-Object { Citar ([string]$_) }) -join " "
} catch {
    # Nunca o erro em si: a mensagem do PowerShell podia trazer o valor.
    Write-Host "O dev-supervisor.ps1 falhou a $etapa (os valores nao se mostram)."
    exit 2
}

# Sem mexer no ambiente (nem PYTHONUTF8): as suites que o supervisor corre
# herdam-no e têm de correr como correriam à mão. O stdout e o stderr ficam
# na consola, como com o operador &: o Python vê um terminal.
$info = New-Object System.Diagnostics.ProcessStartInfo
$info.FileName = $python
$info.Arguments = $linha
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
