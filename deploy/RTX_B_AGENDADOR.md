# RTX-B: GpuQueue no Agendador de Tarefas e bot do Telegram

Objetivo: deixar a RTX-B igual à RTX-A. O worker da GpuQueue sobe sozinho a cada boot, com ou sem usuário logado, e os treinos passam a ser submetidos com `gpuqueue.py submit`, inclusive via SSH. O bot do Telegram avisa quando um job começa, termina ou falha.

**O worker e o bot podem ser configurados já. Mas não submeta nenhum job de GPU antes de a SMALL-RAW-L16 terminar (~19:00 de 10/12).** Com a fila vazia, o worker só espera e não usa a GPU.

## Scripts usados

| Script | Onde | Para quê |
|---|---|---|
| `gpuqueue.py` (+ `README.md`) | PC do Brian: `F:\Brian\Documentos\Mestrado\nova-maquina-ref\GpuQueue\` | a fila e o worker (o mesmo código da RTX-A) |
| `deploy\setup_rtx_b.ps1` | este repo | cria o venv da fila (só biblioteca padrão) e confere os outros dois |
| `deploy\registrar_worker.ps1` | este repo | registra a tarefa `GpuQueueWorker_certo` no Agendador (no boot, sem limite de tempo, uma instância só, com ou sem login) |
| `gpuqueue.py configure-telegram` | GpuQueue | grava o token e o chat do bot, só na máquina |

Caminhos na RTX-B (os que o treino atual já usa):
- usuário Windows: `Alunos`, sem admin;
- Python base: `C:\Users\Alunos\python-3.11.9\tools\python.exe` (3.11.9);
- venv do treino: `D:\brian\Python\.venv`;
- repositório: `D:\brian\Python\jaes\brian-causal-aar-validation\repo`;
- dados: `D:\brian\EARS` e `D:\brian\MMHR-HRIR\KEMAR_s.sofa`.

## Passos 1 e 2. GpuQueue copiada e venv da fila: FEITOS em 10/12, via SSH

- O código está em `D:\brian\Python\GpuQueue`, idêntico ao da RTX-A: `gpuqueue.py` tem o mesmo SHA-256 nas duas máquinas.
- O venv próprio usa o Python 3.11.9, e a fila está criada e vazia (`status` responde).

Se um dia precisar refazer:
- copie `gpuqueue.py`, `README.md`, `examples\` e `tests\` de `F:\Brian\Documentos\Mestrado\nova-maquina-ref\GpuQueue\`, sem a pasta `data\`;
- rode `deploy\setup_rtx_b.ps1 -Py C:\Users\Alunos\python-3.11.9\tools\python.exe -Ears D:\brian\EARS -Sofa D:\brian\MMHR-HRIR\KEMAR_s.sofa`, sem `-NoQueue`.

**Atenção:** o SSH da RTX-B abre no `cmd`, onde `cd D:\...` não troca de unidade. Por isso use `cd /d` (ou digite `powershell` antes).

**Resultado em 10/12:** na RTX-B, a política do laboratório não deixa rodar tarefa com senha ("sem estar logado"). A tarefa ficava em `Ready` com resultado 267011 e não deixava nenhum evento. A solução é registrar com `-Interactive`: a tarefa roda na sessão do `alunos`, que fica sempre logada, dispara no logon e usa `pythonw`, que não abre janela. Depois de um reboot, alguém precisa fazer logon no `alunos`.

```powershell
powershell -ExecutionPolicy Bypass -File <repo>\deploy\registrar_worker.ps1 -RunAs alunos -Interactive
```

## Passo 3. Registrar o worker (precisa de Administrador; só pelo AnyDesk)

Via SSH isso não funciona: é o erro de "estação Windows interativa" que vimos antes.

1. Na RTX-B, menu Iniciar → digite `PowerShell` → botão direito → **Executar como administrador** → entre com o usuário e a senha de admin.
2. Rode:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\brian\Python\jaes\brian-causal-aar-validation\6925413f9d14ccdb36ace2874a08db8eececad4a\deploy\registrar_worker.ps1" -RunAs alunos
```

3. Na janela que abrir, digite a **senha do Windows da conta Alunos**, não a do admin.
   - A tarefa roda como Alunos, porque é lá que estão os venvs e o login do GitHub.
   - A senha fica só no Agendador.
   - Com a senha guardada, o job também consegue usar o login do GitHub (Gerenciador de Credenciais), coisa que o processo aberto por SSH não conseguia. Isso pode fazer o push dos pesos funcionar a partir da fila, mas ainda não foi testado. Até testar, os treinos vão com `--no-push`, e os pesos voltam por SSH, como hoje.
4. A saída esperada (com `Ready` e sem a linha do processo, o worker não subiu: veja `Get-ScheduledTaskInfo GpuQueueWorker_certo | Format-List LastTaskResult`):
   - `GpuQueueWorker_certo  Running`;
   - uma linha de processo com `gpuqueue.py" worker`.

Se o estado ficar `Ready` com resultado `0x8007052F` ou "falha de logon":
- a conta Alunos precisa do direito "Fazer logon como um trabalho em lotes";
- abra `secpol.msc` → Políticas Locais → Atribuição de direitos de usuário → **Fazer logon como um trabalho em lotes** → adicionar `Alunos`;
- depois rode `Start-ScheduledTask GpuQueueWorker_certo`.

## Passo 4. O bot do Telegram da RTX-B (um bot novo)

- O bot da GpuQueue **só envia** avisos (início, fim e falha de cada job); ele não lê comandos. Por isso usar o mesmo token nas duas máquinas não dá conflito.
- Mesmo assim, recomendo um bot por máquina. Os avisos não dizem de que máquina vieram, e com dois bots você sabe na hora de qual GPU veio cada um.

1. No Telegram, abra o **@BotFather** → `/newbot`:
   - nome: `RTX-B GpuQueue`;
   - usuário terminando em `bot`.

   Guarde o token que ele devolve. Não cole o token em chat, comando ou arquivo do repositório.
2. Abra a conversa com o bot novo e mande `/start`.
3. Na RTX-B, como `alunos`, num PowerShell normal (SSH ou AnyDesk):

```powershell
cd /d D:\brian\Python\GpuQueue
.\.venv\Scripts\python.exe gpuqueue.py chat-ids
```

   Cole o token (ele não aparece na tela) e anote o `chat_id` do tipo `private`. Deve ser o mesmo número do seu chat na RTX-A.

```powershell
.\.venv\Scripts\python.exe gpuqueue.py configure-telegram
.\.venv\Scripts\python.exe gpuqueue.py test-telegram
```

   - O `configure-telegram` pede o token e o chat_id e grava `data\telegram.json`, só na máquina.
   - O `test-telegram` deve mandar "GpuQueue: teste de notificação recebido."
4. Se o worker já estiver rodando, reinicie-o para ele ler o bot (PowerShell como admin):

```powershell
Stop-ScheduledTask GpuQueueWorker_certo; Start-ScheduledTask GpuQueueWorker_certo
```

## Passo 5. Smoke pela fila (~2 min, via SSH)

```powershell
cd /d D:\brian\Python\GpuQueue
$W = "D:\brian\Python\jaes\brian-causal-aar-validation\repo"
.\.venv\Scripts\python.exe gpuqueue.py submit --name smoke-cuda --python D:\brian\Python\.venv\Scripts\python.exe --cwd $W "$W\tools\smoke_cuda.py"
.\.venv\Scripts\python.exe gpuqueue.py status
```

O que conferir:
- o job termina `completed`;
- `data\logs\job-000001.log` mostra `cuda True NVIDIA GeForce RTX 3060`;
- o bot novo manda as mensagens de início e de fim;
- **reinicie a RTX-B uma vez** e rode `gpuqueue.py status` de novo. O worker precisa estar vivo sem ninguém logado.

As duas filas são independentes: cada máquina tem o seu banco, o seu worker e o seu bot. Você escolhe a máquina pelo SSH: `telecom15-novo` é a RTX-A e `telecom16novo` é a RTX-B. O `submit` é igual nas duas; só `--ears` e `--sofa` mudam, porque na RTX-A os dados ficam em `D:\datasets\...`.

## Uso depois (tudo via SSH)

Submeter um treino. Ele retoma sozinho do `last.pt`; os pesos voltam por SSH, por causa do `--no-push`:

```powershell
cd /d D:\brian\Python\GpuQueue
$W = "D:\brian\Python\jaes\brian-causal-aar-validation\repo"
.\.venv\Scripts\python.exe gpuqueue.py submit --name <nome> --python D:\brian\Python\.venv\Scripts\python.exe --cwd $W "$W\tools\train_and_push.py" --net <REDE> --branch exp/diagnostic-013-rtxb --no-push --output "D:\brian\Python\jaes\brian-causal-aar-validation\diagnostic-013\<REDE>" --ears D:\brian\EARS --sofa D:\brian\MMHR-HRIR\KEMAR_s.sofa
```

- Para ver a fila: `gpuqueue.py status`.
- Para ver um log: `Get-Content data\logs\job-00000N.log -Tail 20`.
- Depois de um reboot no meio de um job: `ack-interrupted <id>` e submeta de novo, que ele retoma do `last.pt`.

**Nunca use `| Tee-Object` nem outro pipe** no comando do job. O pipe trava o spawn dos workers do DataLoader no Windows (commit b525a23).
