<#
.SYNOPSIS
    Para e remove a tarefa do agente coletor.
#>
[CmdletBinding()]
param([string]$Tarefa = "AgenteColetor")

$ErrorActionPreference = "Stop"
if (Get-ScheduledTask -TaskName $Tarefa -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $Tarefa -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $Tarefa -Confirm:$false
    Write-Host "Tarefa '$Tarefa' removida."
} else {
    Write-Host "Tarefa '$Tarefa' nao existe."
}
