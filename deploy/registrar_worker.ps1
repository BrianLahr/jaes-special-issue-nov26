# Registra o worker da GpuQueue no Agendador de Tarefas, igual a RTX-A (GpuQueueWorker_certo):
# dispara na inicializacao, sem limite de tempo, uma instancia so, roda com ou sem usuario logado.
# PowerShell como Administrador:
#   powershell -ExecutionPolicy Bypass -File deploy\registrar_worker.ps1 -RunAs alunos
# A senha do Windows desse usuario e pedida numa janela (ela fica so no Agendador).
param(
    [Parameter(Mandatory = $true)][string]$RunAs,
    [string]$Queue = "D:\brian\Python\GpuQueue",
    [string]$Name = "GpuQueueWorker_certo",
    [switch]$Interactive   # RTX-B: politica do laboratorio nao executa tarefa com senha; roda na sessao logada do usuario
)
$ErrorActionPreference = "Stop"
$exe = if ($Interactive) { "pythonw.exe" } else { "python.exe" }   # pythonw: sem janela para fechar sem querer
$action = New-ScheduledTaskAction -Execute "$Queue\.venv\Scripts\$exe" `
    -Argument "-u `"$Queue\gpuqueue.py`" worker" -WorkingDirectory $Queue
$trigger = if ($Interactive) { New-ScheduledTaskTrigger -AtLogOn -User "$env:COMPUTERNAME\$RunAs" } else { New-ScheduledTaskTrigger -AtStartup }
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -DontStopOnIdleEnd -StartWhenAvailable
if ($Interactive) {
    $principal = New-ScheduledTaskPrincipal -UserId "$env:COMPUTERNAME\$RunAs" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
} else {
$cred = Get-Credential -UserName "$env:COMPUTERNAME\$RunAs" -Message "Senha do Windows de $RunAs (para o worker rodar sem login)"
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings `
    -User $cred.UserName -Password $cred.GetNetworkCredential().Password -RunLevel Limited -Force | Out-Null
}
Start-ScheduledTask -TaskName $Name
Start-Sleep 5
Get-ScheduledTask -TaskName $Name | Get-ScheduledTaskInfo | Format-List LastRunTime, LastTaskResult   # 267009 = rodando
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'gpuqueue.py" worker' } | Select-Object ProcessId, CommandLine
