# RTX-B: segunda RTX 3060, igual à RTX-A, treinando a SMALL-RAW-L16

## Divisão do trabalho (diagnostic-013)

| Máquina | Redes | Tempo estimado |
|---|---|---|
| RTX-A (telecom15-novo) | SMALL-REF-L16, depois SMALL-REF-JIT4-L16, mais o escore de todas as redes | ~11 h por rede L16 |
| RTX-B (esta) | SMALL-RAW-L16 | ~11 h |
| Laptop 3050 | SMALL-RAW (58→60), depois SMALL-RAW-JIT4 (26→60), depois NET-RAW (42→60) | ~8–10 h |

A RTX-B só treina. Os pesos voltam pelo GitHub (branch `exp/diagnostic-013-rtxb`), e a RTX-A faz a inferência e o escore. Se a RTX-A acabar a primeira L16 antes de a RTX-B ficar pronta, a SMALL-RAW-L16 roda na RTX-A e a RTX-B não é mais necessária.

## O que o João deixa igual à RTX-A

- Windows, o driver NVIDIA (560.94 na RTX-A), um disco `D:`, Python **3.11.9** (python.org, com o launcher `py`) e Git (2.47).
- Os dados, **nos mesmos caminhos**:

| Dado | Caminho | Observação |
|---|---|---|
| EARS | `F:\EARS\p001` … `F:\EARS\p107` | os WAVs originais a 48 kHz |
| KEMAR | `F:\MMHR-HRIR\KEMAR_s.sofa` | — |

  Sem disco `F:`, use outro caminho e troque `--ears` e `--sofa` no passo 6.
- O treino não lê mais nada de fora do repositório. Os manifestos de cena e de validação vão dentro dele, em `runs/diagnostic-013/laptop/init/meta/`.

**Recomendado, mas opcional:** pôr a RTX-B no tailnet com o OpenSSH Server, como a RTX-A (seção 6 do README da GpuQueue). Assim eu controlo a RTX-B do seu PC, como já faço com a RTX-A, e o passo 7 deixa de ser necessário.

## Passo a passo (você, via AnyDesk)

### 1. GpuQueue
Pela transferência de arquivos do AnyDesk, copie `F:\Brian\Documentos\Mestrado\nova-maquina-ref\GpuQueue\` (`gpuqueue.py`, `README.md`, `examples`, `tests`) para `D:\brian\Python\GpuQueue\` na RTX-B. Não copie nenhuma pasta `data\`: a fila da RTX-B começa vazia.

### 2. Repositório
Num PowerShell normal:

```powershell
New-Item -ItemType Directory -Force D:\brian\Python\jaes\brian-causal-aar-validation | Out-Null
```
```powershell
git clone https://github.com/BrianLahr/jaes-special-issue-nov26.git D:\brian\Python\jaes\brian-causal-aar-validation\repo
```

O login do GitHub abre no navegador; ele é necessário para o push dos pesos no fim. Depois, configure o autor dos commits:

```powershell
cd D:\brian\Python\jaes\brian-causal-aar-validation\repo
git config user.name "Brian Lahr"
git config user.email "<seu e-mail do GitHub>"
```

### 3. Pasta do código, fixada por SHA (como na RTX-A)
O SHA está no relatório do Claude. Ele é o commit da branch `exp/diagnostic-013-final-nets` que tem este arquivo.

```powershell
$SHA = "<sha>"; $R = "D:\brian\Python\jaes\brian-causal-aar-validation"
git -C $R\repo fetch origin
git -C $R\repo worktree add --detach "$R\$SHA" $SHA
git -C "$R\$SHA" rev-parse HEAD
```

A última linha precisa imprimir o mesmo SHA.

### 4. Ambientes Python (versões iguais às da RTX-A)

```powershell
powershell -ExecutionPolicy Bypass -File "$R\$SHA\deploy\setup_rtx_b.ps1"
```

O script cria três venvs:
- `D:\brian\Python\.venv`: torch 2.14.1+cu126, numba 0.68.1, triton-windows, scipy e o restante do `pip freeze` da RTX-A;
- `D:\brian\Python\jaes\mbstoi-venv`: pyclarity 0.9.0 e numba;
- `D:\brian\Python\GpuQueue\.venv`.

No fim ele precisa mostrar `cuda True NVIDIA GeForce RTX 3060`.

### 5. Worker no Agendador de Tarefas
Abra o PowerShell **como Administrador**:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\brian\Python\jaes\brian-causal-aar-validation\<sha>\deploy\registrar_worker.ps1" -RunAs <usuario-windows>
```

O script pede a senha do Windows desse usuário. Digite você mesmo; ela fica só no Agendador. O worker sobe agora e também a cada boot, como o `GpuQueueWorker_certo` da RTX-A. O Telegram é opcional: rode `.\.venv\Scripts\python.exe gpuqueue.py configure-telegram` dentro de `D:\brian\Python\GpuQueue`.

### 6. Smoke pela fila (~2 min)
Em `D:\brian\Python\GpuQueue`, com `$R` e `$SHA` definidos como no passo 3:

```powershell
$W = "$R\$SHA"
.\.venv\Scripts\python.exe gpuqueue.py submit --name smoke-cuda --python D:\brian\Python\.venv\Scripts\python.exe --cwd $W "$W\tools\smoke_cuda.py"
.\.venv\Scripts\python.exe gpuqueue.py submit --name smoke-l16 --python D:\brian\Python\.venv\Scripts\python.exe --cwd $W "$W\aar_pilot\train_tasnet.py" --variant small-raw --win 16 --stride 8 --ears F:\EARS --sofa F:\MMHR-HRIR\KEMAR_s.sofa --scenes-manifest "$W\runs\diagnostic-013\laptop\init\meta\scenes.json" --validation-run-manifest "$W\runs\diagnostic-013\laptop\init\meta\validation-lowlat-64-manifest.json" --output "$R\smoke-l16" --steps-per-epoch 20 --val-examples 8 --max-epochs 1 --no-early-stop --max-hours 0
.\.venv\Scripts\python.exe gpuqueue.py status
```

O que conferir:
- os dois jobs terminam `completed`;
- o `data\logs\job-000001.log` mostra `cuda True NVIDIA GeForce RTX 3060`;
- o `data\logs\job-000002.log` mostra `step_s` perto de 0,64 s (o valor da RTX-A).

### 7. Treino da SMALL-RAW-L16 (~11 h)

```powershell
.\.venv\Scripts\python.exe gpuqueue.py submit --name brian-jaes-013-SMALL-RAW-L16 --python D:\brian\Python\.venv\Scripts\python.exe --cwd $W "$W\tools\train_and_push.py" --net SMALL-RAW-L16 --branch exp/diagnostic-013-rtxb --output "$R\diagnostic-013\SMALL-RAW-L16" --ears F:\EARS --sofa F:\MMHR-HRIR\KEMAR_s.sofa
```

O `train_and_push.py`:
1. treina exatamente 60 épocas, sem early stopping, salvando um checkpoint por época;
2. faz commit de `best.pt`, `last.pt`, `log.csv`, `config.json`, `train_summary.json` e `run_info.json` em `runs/diagnostic-013/trained/SMALL-RAW-L16/`;
3. faz push para a branch `exp/diagnostic-013-rtxb`.

Se a máquina reiniciar no meio, submeta o mesmo comando de novo: ele retoma do `last.pt`. Antes, rode `ack-interrupted <id>` (README da GpuQueue).

Quando terminar, me avise. Eu baixo a branch na RTX-A e rodo a inferência e o escore pelo mesmo plano do 013.
