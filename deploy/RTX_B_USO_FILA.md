# RTX-B (telecom16novo): como submeter jobs pela GpuQueue

A RTX-B tem uma fila de GPU (GpuQueue) que roda **um job por vez**, como a RTX-A. O worker fica sempre ligado na sessão do usuário `alunos`, e cada job gera um log próprio e avisos no Telegram (início, fim e falha).

## 1. Acesso (uma vez por pessoa)

1. **Tailscale:**
   - a RTX-B está no tailnet do Brian, como `telecom16novo.tail815eb9.ts.net`;
   - o Brian compartilha a máquina com você no painel do Tailscale (Machines → telecom16novo → Share) ou te convida para o tailnet;
   - instale o Tailscale e aceite o convite.
2. **Chave SSH:**
   - se você ainda não tem uma, rode `ssh-keygen -t ed25519`;
   - mande ao Brian **só** a chave pública, o arquivo `~/.ssh/id_ed25519.pub`;
   - ele acrescenta essa linha em `C:\Users\Alunos\.ssh\authorized_keys` na RTX-B.
3. **Teste:**
   ```
   ssh Alunos@telecom16novo.tail815eb9.ts.net
   ```
   O SSH abre no `cmd`. Para trocar de disco, use `cd /d D:\...`, ou digite `powershell` primeiro.

## Avisos no Telegram (cada pessoa no privado)

O bot só **envia** avisos (início, fim e falha) e manda cada um para todos os chats cadastrados. Para incluir alguém:

1. A pessoa abre o bot no Telegram e manda `/start`.
2. Na RTX-B, em `D:\brian\Python\GpuQueue`:
   - `gpuqueue.py chat-ids` mostra o id dela, na linha `tipo=private`;
   - `gpuqueue.py add-chat-id <id>` inclui o id, mantendo o token e os outros chats;
   - `gpuqueue.py test-telegram` manda a mensagem de teste.

Os outros comandos são `list-chat-ids` e `remove-chat-id <id>`. Ninguém submete jobs pelo Telegram.

## 2. Pôr o código na RTX-B

Cada pessoa usa a própria pasta. Por exemplo, `D:\joao\<projeto>` (crie com `mkdir D:\joao`).
- **Com git:**
  ```
  git clone https://github.com/<voce>/<repo>.git D:\joao\<projeto>
  ```
  Para atualizar, rode `git -C D:\joao\<projeto> pull`.
- **Sem git, da sua máquina:**
  ```
  scp -r <pasta_local> Alunos@telecom16novo.tail815eb9.ts.net:D:/joao/<projeto>
  ```

## 3. Ambiente Python

- **Pronto para usar:** `D:\brian\Python\.venv\Scripts\python.exe`, com Python 3.11.9, torch 2.14.1+cu126, numba, scipy, soundfile e o resto do treino do JAES. **Não instale pacotes nele**, porque os treinos do Brian dependem dessas versões exatas.
- **Ambiente próprio:**
  ```
  C:\Users\Alunos\python-3.11.9\tools\python.exe -m venv D:\joao\venv
  D:\joao\venv\Scripts\python.exe -m pip install -r D:\joao\<projeto>\requirements.txt
  ```
  Para o torch com CUDA:
  ```
  D:\joao\venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cu126
  ```

## 4. Submeter qualquer .py

Na RTX-B (via SSH):

```
cd /d D:\brian\Python\GpuQueue
.venv\Scripts\python.exe gpuqueue.py submit --name <nome-curto> --python <python.exe do venv> --cwd <pasta de trabalho> <caminho\do\script.py> <argumentos do script>
```

Exemplo:

```
.venv\Scripts\python.exe gpuqueue.py submit --name joao-teste --python D:\joao\venv\Scripts\python.exe --cwd D:\joao\meu_projeto D:\joao\meu_projeto\train.py --epochs 10 --out D:\joao\runs\teste
```

Também dá para submeter numa linha só, direto da sua máquina:

```
ssh Alunos@telecom16novo.tail815eb9.ts.net "cd /d D:\brian\Python\GpuQueue && .venv\Scripts\python.exe gpuqueue.py submit --name joao-teste --python D:\joao\venv\Scripts\python.exe --cwd D:\joao\meu_projeto D:\joao\meu_projeto\train.py --epochs 10"
```

### Acompanhar

| O quê | Comando (em `D:\brian\Python\GpuQueue`) |
|---|---|
| fila e estado dos jobs | `.venv\Scripts\python.exe gpuqueue.py status` |
| log de um job | `powershell -Command "Get-Content data\logs\job-00000N.log -Tail 30 -Wait"` |
| uso da GPU | `nvidia-smi` |
| detalhes de um job | `.venv\Scripts\python.exe gpuqueue.py show <id>` |
| cancelar um job ainda na fila (um job já rodando não se cancela por aqui) | `.venv\Scripts\python.exe gpuqueue.py cancel <id>` |
| todos os subcomandos | `.venv\Scripts\python.exe gpuqueue.py --help` |

### Regras

1. **Caminhos sempre absolutos.** Use `D:\...`, nunca `~` ou caminhos relativos à sua máquina.
2. **Sem pipe no comando** (`| Tee-Object`, `| tee`). No Windows, o pipe trava o DataLoader com workers. A saída do script já vai para o log do job.
3. **Use prefixo no `--name`**, como `joao-...` ou `brian-...`, para saber de quem é cada job.
4. **O job deve salvar checkpoint e saber retomar.** Se a máquina reiniciar, o job fica marcado como interrompido. Depois que alguém fizer logon no `alunos`, o worker volta. Aí rode `ack-interrupted <id>` e submeta de novo.
5. **Dados:**
   - EARS em `D:\brian\EARS`;
   - KEMAR em `D:\brian\MMHR-HRIR\KEMAR_s.sofa`.
   
   Leia de lá. Não copie de novo.
6. **Push para o GitHub de dentro do job pode não funcionar**, porque as credenciais não estão garantidas. Salve os resultados em `D:\joao\...` e traga por `scp`, ou faça o push à mão, pelo SSH.
7. **Não feche processos de outras pessoas.** Para cancelar, use só os seus jobs, pelo `gpuqueue.py`.
