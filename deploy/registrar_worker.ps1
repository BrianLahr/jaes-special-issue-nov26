# Registra o worker da GpuQueue no Agendador de Tarefas, igual a RTX-A (GpuQueueWorker_certo):
# dispara na inicializacao, sem limite de tempo, uma instancia so, roda com ou sem usuario logado.
# PowerShell como Administrador:
#   powershell -ExecutionPolicy Bypass -File deploy\registrar_worker.ps1 -RunAs alunos
# A senha do Windows desse usuario e pedida numa janela (ela fica so no Agendador).
param(
    [Parameter(Mandatory = $true)][string]$RunAs,
    [string]$Queue = "D:\brian\Python\GpuQueue",
    [string]$Name = "GpuQueueWorker_certo"
)
$ErrorActionPreference = "Stop"
$action = New-ScheduledTaskAction -Execute "$Queue\.venv\Scripts\python.exe" `
    -Argument "-u `"$Queue\gpuqueue.py`" worker" -WorkingDirectory $Queue
$trigger = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -DontStopOnIdleEnd -StartWhenAvailable
$cred = Get-Credential -UserName "$env:COMPUTERNAME\$RunAs" -Message "Senha do Windows de $RunAs (para o worker rodar sem login)"
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings `
    -User $cred.UserName -Password $cred.GetNetworkCredential().Password -RunLevel Limited -Force | Out-Null
Start-ScheduledTask -TaskName $Name
Start-Sleep 5
Get-ScheduledTask -TaskName $Name | Select-Object TaskName, State
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'gpuqueue.py" worker' } | Select-Object ProcessId, CommandLine
