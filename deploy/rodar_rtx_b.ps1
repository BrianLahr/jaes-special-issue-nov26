# RTX-B: treina, uma depois da outra, as redes do diagnostic-013 que a RTX-A nao roda,
# e manda os pesos de cada uma para o GitHub (branch exp/diagnostic-013-rtxb) ao terminar.
#   SMALL-RAW (58->60), SMALL-RAW-JIT4 (26->60), NET-RAW (42->60), SMALL-RAW-L16 (0->60)
# Idempotente: rode de novo e ele pula as prontas e retoma a que parou.
#   powershell -ExecutionPolicy Bypass -File deploy\rodar_rtx_b.ps1
param(
    [string]$Ears = "D:\brian\EARS",
    [string]$Sofa = "D:\brian\MMHR-HRIR\KEMAR_s.sofa",
    [string]$Out = "D:\brian\Python\jaes\brian-causal-aar-validation\diagnostic-013",
    [string]$Py = "D:\brian\Python\.venv\Scripts\python.exe",
    [string[]]$Nets = @("SMALL-RAW", "SMALL-RAW-JIT4", "NET-RAW", "SMALL-RAW-L16")
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Init = Join-Path $Repo "runs\diagnostic-013\laptop\init"
foreach ($net in $Nets) {
    $a = @((Join-Path $Repo "tools\train_and_push.py"), "--net", $net, "--branch", "exp/diagnostic-013-rtxb",
           "--output", (Join-Path $Out $net), "--ears", $Ears, "--sofa", $Sofa)
    if (Test-Path (Join-Path $Init "$net\last.pt")) { $a += @("--init-from", (Join-Path $Init $net)) }
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] === $net ==="
    & $Py @a
    if ($LASTEXITCODE -ne 0) { throw "$net falhou (rode o script de novo para retomar)" }
}
Write-Host "[$(Get-Date -Format 'HH:mm:ss')] todas prontas e enviadas. Avise o Claude."
