# RTX-B: deixa os ambientes Python identicos aos da RTX-A (mesmos caminhos, mesmas versoes).
# Rode no PowerShell (nao precisa ser Administrador), dentro do clone do repositorio:
#   powershell -ExecutionPolicy Bypass -File deploy\setup_rtx_b.ps1
# Idempotente: pode rodar de novo; so instala o que falta.
param(
    [string]$Py = "",                                   # python 3.11.9; descoberto via "py -3.11" se vazio
    [string]$TorchVenv = "D:\brian\Python\.venv",
    [string]$MbstoiVenv = "D:\brian\Python\jaes\mbstoi-venv",
    [string]$Queue = "D:\brian\Python\GpuQueue",
    [string]$Ears = "F:\EARS",
    [string]$Sofa = "F:\MMHR-HRIR\KEMAR_s.sofa",
    [switch]$NoQueue                                    # treino direto, sem GpuQueue/Agendador
)
$ErrorActionPreference = "Stop"
$Here = $PSScriptRoot
function Say($m) { Write-Host "[$(Get-Date -Format 'HH:mm:ss')] $m" }
if (-not $Py) {
    $ErrorActionPreference = "Continue"
    $Py = (& py -3.11 -c "import sys;print(sys.executable)" 2>$null) | Select-Object -First 1
    $ErrorActionPreference = "Stop"
}
if (-not $Py) { throw "Python 3.11 nao encontrado (instale o 3.11.9 da python.org, como na RTX-A)" }
$v = & $Py -c "import sys;print('%d.%d.%d'%sys.version_info[:3])"
Say "Python base: $Py ($v)"; if ($v -ne "3.11.9") { Write-Warning "a RTX-A usa 3.11.9; aqui e $v" }

# 0. driver e dados
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
foreach ($p in @($Ears, $Sofa)) { if (-not (Test-Path $p)) { throw "falta $p (copie igual a RTX-A)" } }
$n = (Get-ChildItem $Ears -Directory | Measure-Object).Count
Say "EARS: $n pastas de locutor (a RTX-A tem 107)"
$md5 = (Get-FileHash $Sofa -Algorithm MD5).Hash.ToLower(); Say "KEMAR_s.sofa md5 $md5"

# 3. venv do torch (treino): torch 2.14.1+cu126 + as mesmas versoes da RTX-A
if (-not (Test-Path "$TorchVenv\Scripts\python.exe")) { Say "criando $TorchVenv"; & $Py -m venv $TorchVenv }
$T = "$TorchVenv\Scripts\python.exe"
& $T -m pip install --disable-pip-version-check -q --upgrade pip
& $T -m pip install --disable-pip-version-check -q "torch==2.14.1" --index-url https://download.pytorch.org/whl/cu126
& $T -m pip install --disable-pip-version-check -q -r "$Here\requirements-torch-venv.txt"
& $T -c "import torch,numba,scipy;print('torch',torch.__version__,'cuda',torch.cuda.is_available(),torch.cuda.get_device_name(0) if torch.cuda.is_available() else '-');print('numba',numba.__version__,'scipy',scipy.__version__)"

# 4. venv do MBSTOI (escore; opcional na RTX-B, mas deixa as maquinas iguais)
if (-not (Test-Path "$MbstoiVenv\Scripts\python.exe")) { Say "criando $MbstoiVenv"; New-Item -ItemType Directory -Force (Split-Path $MbstoiVenv) | Out-Null; & $Py -m venv $MbstoiVenv }
$M = "$MbstoiVenv\Scripts\python.exe"
& $M -m pip install --disable-pip-version-check -q --upgrade pip
& $M -m pip install --disable-pip-version-check -q -r "$Here\requirements-mbstoi-venv.txt"
& $M -c "import clarity,numba;print('pyclarity ok, numba',numba.__version__)"

# 5. venv da fila (so biblioteca padrao)
if ($NoQueue) { Say "pronto (sem fila). Treine direto com tools/train_and_push.py."; exit 0 }
if (-not (Test-Path "$Queue\gpuqueue.py")) { throw "copie antes o GpuQueue (codigo, sem data\) para $Queue" }
if (-not (Test-Path "$Queue\.venv\Scripts\python.exe")) { Say "criando $Queue\.venv"; & $Py -m venv "$Queue\.venv" }
& "$Queue\.venv\Scripts\python.exe" "$Queue\gpuqueue.py" status
Say "pronto. Proximo passo: deploy\registrar_worker.ps1 (PowerShell como Administrador)."
