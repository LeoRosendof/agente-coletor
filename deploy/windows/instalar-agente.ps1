<#
.SYNOPSIS
    Registra o agente coletor para iniciar com o Windows e reiniciar se falhar.
.DESCRIPTION
    Cria uma Tarefa Agendada (Task Scheduler) que roda como SYSTEM no boot, sem
    precisar de usuario logado. Execute em um PowerShell como Administrador.
.EXAMPLE
    .\instalar-agente.ps1 -Servidor 192.168.0.10:9000
#>
[CmdletBinding()]
param(
    [string]$Servidor   = "127.0.0.1:9000",
    [int]$Intervalo     = 5,
    [string]$Instalacao = "C:\agente-coletor",
    [string]$Tarefa     = "AgenteColetor"
)

$ErrorActionPreference = "Stop"

# Precisa ser Administrador para registrar tarefa como SYSTEM
$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Execute este script em um PowerShell como Administrador."
}

$python = Join-Path $Instalacao ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python do ambiente virtual nao encontrado em $python. Veja deploy/README.md."
}

$dados = Join-Path $Instalacao "dados"
New-Item -ItemType Directory -Force -Path $dados | Out-Null
$fila = Join-Path $dados "fila.db"

$argumentos = "-m agente.cliente --servidor $Servidor --intervalo $Intervalo --fila `"$fila`""
$acao = New-ScheduledTaskAction -Execute $python -Argument $argumentos -WorkingDirectory $Instalacao
$gatilho = New-ScheduledTaskTrigger -AtStartup
$principalTarefa = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$config = New-ScheduledTaskSettingsSet `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

# -Force substitui uma tarefa anterior com o mesmo nome (reinstalacao idempotente)
Register-ScheduledTask -TaskName $Tarefa -Action $acao -Trigger $gatilho `
    -Principal $principalTarefa -Settings $config -Force | Out-Null
Start-ScheduledTask -TaskName $Tarefa

Write-Host "Tarefa '$Tarefa' registrada e iniciada."
Get-ScheduledTask -TaskName $Tarefa | Get-ScheduledTaskInfo | Format-List TaskName, LastRunTime, LastTaskResult
