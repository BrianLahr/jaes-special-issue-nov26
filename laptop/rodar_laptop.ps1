# diagnostic-013, laptop: retoma SMALL-RAW (58->60) e SMALL-RAW-JIT4 (26->60) ate 60 epocas,
# e tenta a NET-RAW (42->60) so se a GPU tiver VRAM suficiente. Cada rede terminada vai para o
# GitHub (branch exp/diagnostic-013-laptop); a inferencia e o escore rodam depois na RTX.
# Idempotente: pode ser rodado de novo; retoma do ultimo checkpoint e pula o que ja terminou.
#
#   powershell -ExecutionPolicy Bypass -File laptop\rodar_laptop.ps1
#   powershell -ExecutionPolicy Bypass -File laptop\rodar_laptop.ps1 -EarsRoot D:\EARS -DryRun
param(
    [string]$EarsRoot = "C:\datasets\EARS",
    [string]$Sofa = "C:\datasets\MMHR-HRIR\KEMAR_s.sofa",
    [string]$Py = "",
    [string[]]$Nets = @("SMALL-RAW", "SMALL-RAW-JIT4", "NET-RAW"),
    [int]$Workers = 0,
    [double]$NetRawMinVramGB = 7.8,   # abaixo disso a NET-RAW (7,2 GB na 3060, lote 8) treina com --grad-checkpoint
    [string]$Cache = "C:\datasets\ears-npy",   # "" desliga o cache
    [switch]$DryRun                    # confere tudo e mostra os comandos, sem instalar nem treinar
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Init = Join-Path $Repo "runs\diagnostic-013\laptop\init"
$Out = Join-Path $Repo "runs\diagnostic-013\laptop"
$Venv = Join-Path $Repo ".venv-laptop"
$VPy = Join-Path $Venv "Scripts\python.exe"
$Epochs = 60
$Spec = @{
    "SMALL-RAW"      = @{ variant = "small-raw"; jitter = "0" }
    "SMALL-RAW-JIT4" = @{ variant = "small-raw"; jitter = "4" }
    "NET-RAW"        = @{ variant = "raw";       jitter = "0" }
}
function Say($m) { Write-Host "[$(Get-Date -Format 'HH:mm:ss')] $m" }

# ---------------------------------------------------------------- 1. ambiente
if (-not $Py) {
    $ErrorActionPreference = "Continue"
    foreach ($v in @("-3.11", "-3.12", "-3")) {
        if (Get-Command py -ErrorAction SilentlyContinue) { $Py = (& py $v -c "import sys;print(sys.executable)" 2>$null) | Select-Object -First 1 }
        if ($Py) { break }
    }
    if (-not $Py) { $Py = (Get-Command python -ErrorAction SilentlyContinue).Source }
    $ErrorActionPreference = "Stop"
}
if (-not $Py) { throw "Python 3.11 nao encontrado: passe -Py C:\caminho\python.exe" }
Say "Python base: $Py"
if (-not (Test-Path $VPy)) {
    if ($DryRun) { Say "[dry-run] criaria $Venv e instalaria torch (cu126), numpy, scipy, soundfile, h5py, numba, pandas" }
    else {
        Say "criando $Venv"
        & $Py -m venv $Venv
        & $VPy -m pip install --upgrade pip
        & $VPy -m pip install torch --index-url https://download.pytorch.org/whl/cu126
        & $VPy -m pip install numpy scipy soundfile h5py numba pandas
    }
}

# ---------------------------------------------------------------- 2. conferencias
try { nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader } catch { Say "nvidia-smi nao encontrado" }
$gpu = if (Test-Path $VPy) { & $VPy -c "import torch;p=torch.cuda.get_device_properties(0) if torch.cuda.is_available() else None;print(f'{p.name}|{p.total_memory/2**30:.2f}' if p else 'none|0')" } else { "none|0" }
$gpuName, $vram = $gpu.Split("|"); $vram = [double]$vram
Say "GPU para o torch: $gpuName, $vram GB"
if ($gpuName -eq "none" -and -not $DryRun) { throw "o torch nao enxerga a GPU (CUDA). Confira o driver NVIDIA." }
foreach ($p in @($EarsRoot, $Sofa)) {
    if (-not (Test-Path $p)) { if ($DryRun) { Say "[dry-run] FALTA: $p" } else { throw "nao encontrado: $p" } }
}
Say "conferindo SHA256 dos checkpoints iniciais"
foreach ($line in Get-Content (Join-Path $Init "SHA256SUMS")) {
    $hash, $rel = $line -split " \*", 2
    $got = (Get-FileHash (Join-Path $Init $rel) -Algorithm SHA256).Hash.ToLower()
    if ($got -ne $hash) { throw "SHA256 diferente em $rel (o git trouxe o arquivo inteiro?)" }
}
Say "SHA256 ok"
if ($Workers -le 0) { $Workers = [Math]::Max(2, [Math]::Min(12, [Environment]::ProcessorCount - 2)) }
Say "workers do DataLoader: $Workers"
if ($Cache) {
    $cmd = @((Join-Path $Repo "tools\cache_ears.py"), "--ears", $EarsRoot, "--out", $Cache)
    if ($DryRun) { Say "[dry-run] cache do EARS: $VPy $($cmd -join ' ')" }
    else { Say "gerando/completando o cache do EARS em $Cache (so na primeira vez demora)"; & $VPy @cmd; if ($LASTEXITCODE -ne 0) { throw "cache do EARS falhou" } }
}

# ---------------------------------------------------------------- 3. treinos
foreach ($net in $Nets) {
    $s = $Spec[$net]; if (-not $s) { throw "rede desconhecida: $net" }
    $dir = Join-Path $Out $net
    $sumf = Join-Path $dir "train_summary.json"
    if ((Test-Path $sumf) -and ((Get-Content $sumf -Raw | ConvertFrom-Json).state.epoch -eq $Epochs)) { Say "$net ja tem $Epochs epocas: pulando"; continue }
    $targs = @((Join-Path $Repo "aar_pilot\train_tasnet.py"), "--variant", $s.variant,
        "--ears", $EarsRoot, "--sofa", $Sofa,
        "--scenes-manifest", (Join-Path $Init "meta\scenes.json"),
        "--validation-run-manifest", (Join-Path $Init "meta\validation-lowlat-64-manifest.json"),
        "--output", $dir, "--target-jitter-deg", $s.jitter, "--max-epochs", "$Epochs",
        "--no-early-stop", "--max-hours", "0", "--workers", "$Workers")
    if ($Cache) { $targs += @("--ears-cache", $Cache) }
    if ($net -eq "NET-RAW" -and $vram -lt $NetRawMinVramGB) {
        Say "NET-RAW com --grad-checkpoint (GPU com $vram GB): mesmo lote 8, mesma matematica, menos VRAM, ~30% mais lenta"
        $targs += "--grad-checkpoint"
    }
    Say "$net : $VPy $($targs -join ' ')"
    if ($DryRun) { continue }
    if (-not (Test-Path (Join-Path $dir "last.pt"))) {
        New-Item -ItemType Directory -Force $dir | Out-Null
        Copy-Item (Join-Path $Init "$net\*") $dir
    }
    $t0 = Get-Date
    $logf = Join-Path $dir "train_laptop.out"
    $ErrorActionPreference = "Continue"
    & $VPy @targs 2>&1 | Tee-Object -FilePath $logf -Append
    $code = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($code -ne 0) {
        if ($net -eq "NET-RAW" -and (Select-String -Path $logf -Pattern "out of memory" -Quiet)) {
            Say "NET-RAW nao coube na VRAM (OOM) mesmo com --grad-checkpoint: pulando; avise o Claude"; continue
        }
        throw "$net terminou com erro $code (veja $logf; rode o script de novo para retomar)"
    }
    $summary = Get-Content $sumf -Raw | ConvertFrom-Json
    if ($summary.state.epoch -ne $Epochs) { throw "$net parou na epoca $($summary.state.epoch)" }
    $steps = Import-Csv (Join-Path $dir "log.csv") | Select-Object -Last 5
    @{ machine = $env:COMPUTERNAME; gpu = $gpuName; vram_gb = $vram; workers = $Workers
       started = $t0.ToString("o"); ended = (Get-Date).ToString("o")
       step_s_last5 = @($steps | ForEach-Object { [double]$_.step_s }) } |
        ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $dir "laptop_run.json")
    Push-Location $Repo
    git add -f -- "$dir\best.pt" "$dir\last.pt" "$dir\log.csv" "$dir\config.json" "$dir\train_summary.json" "$dir\laptop_run.json"
    git commit -m "diagnostic-013 laptop: $net trained to $Epochs epochs on $gpuName"
    git push origin HEAD:exp/diagnostic-013-laptop
    Pop-Location
    Say "$net pronto e enviado ao GitHub"
}
Say "fim. Avise o Claude para rodar inferencia e escore na RTX."
