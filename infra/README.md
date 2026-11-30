# RTX 3060 do laboratório: acesso, fila e resultados

**Escopo:** host Windows da RTX 3060; acesso remoto a partir de clientes Windows/macOS/Linux com VS Code. O túnel privado é Tailscale. O serviço SSH é **OpenSSH do Windows** (o servidor integrado de Tailscale SSH não é oferecido para Windows). Não abrir porta 22 no roteador nem publicar o SSH na internet. Obter autorização do responsável pela rede/PC do laboratório antes de instalar cliente VPN, serviço SSH ou tarefa persistente.

## 0. Pré-requisitos e dados que precisamos registrar

No PC RTX, PowerShell: `Get-ComputerInfo | Select-Object WindowsProductName,WindowsVersion`; `whoami`; `nvidia-smi`; `py --list-paths`; `git --version`; `git lfs version`; `Get-Volume`. Anotar conta Windows **não administradora** usada para pesquisa, unidades e espaço, versão do driver, Python do venv, usuário responsável pelo serviço, política de sono/reinício e se Tailscale/porta 22 são autorizados. Faça backup dos trabalhos e checkpoints antes de alterar o PC.

## 1. Rede privada e SSH

1. Instalar Tailscale pelo [instalador oficial Windows](https://tailscale.com/docs/install/windows) **no RTX e em cada cliente**. Entre no tailnet aprovado pelo laboratório. Se João usar outra conta, compartilhe o *dispositivo* ou administre acessos por política no tailnet; não compartilhe chave SSH nem senha do Windows. Anote o IP `100.x.y.z` do RTX na página Machines. O túnel só fornece conectividade; não substitui o serviço SSH.
2. No RTX, PowerShell **como administrador**, instalar o recurso e iniciar:

   ```powershell
   Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH.Server*'
   Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
   Set-Service -Name sshd -StartupType Automatic
   Start-Service sshd
   Get-Service sshd
   ```

   Se `State` já for `Installed`, omita `Add-WindowsCapability`. A instalação pode criar uma regra de firewall aberta a outras redes. Primeiro teste SSH dentro do tailnet; depois restrinja o firewall para Tailscale, sem perder acesso local:

   ```powershell
   Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
   New-NetFirewallRule -DisplayName 'JAES SSH via Tailscale' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 22 -RemoteAddress 100.64.0.0/10 -Profile Any
   Disable-NetFirewallRule -Name 'OpenSSH-Server-In-TCP'
   ```

   Use a política de acesso do tailnet para permitir somente Brian e João ao RTX:22; a faixa `100.64.0.0/10` no firewall não faz controle de identidade sozinha. Caso o laboratório gerencie firewall por domínio, peça configuração equivalente ao administrador. Não desative a regra padrão antes de confirmar o acesso pelo túnel.
3. Em **cada cliente**, gere uma chave exclusiva, se ainda não tiver: `ssh-keygen -t ed25519 -f "$HOME\.ssh\id_ed25519_jaes"` no PowerShell. Proteja a chave privada. No RTX, entre na conta Windows **padrão** destinada àquela pessoa e acrescente o conteúdo do arquivo público `id_ed25519_jaes.pub` ao `C:\Users\USUARIO\.ssh\authorized_keys`. A conta precisa ter leitura dos repos/datasets e permissão de GPU. Para conta administradora, o Windows usa `C:\ProgramData\ssh\administrators_authorized_keys` e ACL especial: prefira conta não administradora. Consulte a [documentação Microsoft](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_keymanagement) para permissões da chave.
4. Cliente: `tailscale ping NOME-OU-IP-RTX`; em seguida `ssh -i "$HOME\.ssh\id_ed25519_jaes" USUARIO@100.x.y.z`. Verifique o fingerprint do host com alguém no laboratório antes de aceitá-lo. Se falhar, teste `Get-Service sshd`, `Test-NetConnection 100.x.y.z -Port 22` e política do tailnet. A conta SSH não precisa ser a mesma do login Tailscale.
5. Instale a extensão oficial **Remote - SSH** no VS Code do cliente. No arquivo `$HOME\.ssh\config` (Windows) ou `~/.ssh/config`:

   ```sshconfig
   Host jaes-rtx3060
       HostName 100.x.y.z
       User USUARIO
       IdentityFile ~/.ssh/id_ed25519_jaes
       IdentitiesOnly yes
   ```

   Teste `ssh jaes-rtx3060`, depois `F1` → **Remote-SSH: Connect to Host...** → `jaes-rtx3060`. Abra a pasta do repo na RTX. O terminal integrado agora roda lá; o VS Code Server pode precisar baixar componentes por rede. VS Code Remote SSH não sincroniza arquivos sozinho: edite e faça Git no host remoto.

## 2. Repos, venv e fila no host

Exemplo de layout em `D:`; ajuste se a RTX não tiver essa unidade:

```powershell
$lab = 'D:\brian\Python\jaes'
New-Item -ItemType Directory -Force $lab | Out-Null
git clone https://github.com/joaocolombari/tiresias_aar_benchmark.git "$lab\tiresias_aar_benchmark"
git clone https://github.com/BrianLahr/jaes-special-issue-nov26.git "$lab\jaes-special-issue-nov26"
git -C "$lab\tiresias_aar_benchmark" submodule update --init --recursive
git -C "$lab\jaes-special-issue-nov26" lfs install
py -3.10 -m venv "$lab\jaes-special-issue-nov26\.venv"
$python = "$lab\jaes-special-issue-nov26\.venv\Scripts\python.exe"
& $python -m pip install -r "$lab\jaes-special-issue-nov26\cec2_benchmark\requirements.txt"
& $python "$lab\jaes-special-issue-nov26\infra\jaes_jobs.py" list
```

Se `py -3.10` não existir, use o executável de Python instalado de sua escolha e registre a versão. **Não assumir que o ambiente 44,1 kHz/KEMAR dos notebooks é o mesmo que o benchmark 48 kHz/MMHR do João.** Congele as versões antes do lote. A extensão de fila usa apenas a biblioteca padrão Python; os experimentos precisam de seus ambientes próprios. O worker herda o Python/ambiente da tarefa agendada, enquanto o comando enfileirado pode apontar ao Python exato do experimento.

O caminho padrão do repo do João é a pasta irmã acima. Se forem diferentes, defina `TIRESIAS_REPO` no ambiente do worker **e** no terminal que submete. O estado SQLite e os logs ficam em `.local_jobs/` (ignorados pelo Git). Se duas contas Windows submeterem jobs, ambas precisam apontar `JAES_STATE_DIR` para uma mesma pasta com ACL de leitura/escrita, e apenas **um** worker deve ter acesso de execução. Comece com uma conta de operação e finalize ACL separada para João depois dos testes.

## 3. Telegram

Crie um bot em conversa privada com **@BotFather**, usando `/newbot`; guarde o token fora do Git. Abra uma conversa com o bot novo e envie `/start`. Na RTX, com a mesma conta que executará o worker:

```powershell
& $python "$lab\jaes-special-issue-nov26\infra\configure_telegram.py"
```

O programa solicita o token com entrada oculta, consulta `getUpdates` e pede o `chat_id` observado. Ele grava `.local_jobs/telegram.json`; confira a ACL com `icacls` e restrinja leitura ao usuário do worker e administradores. Nunca coloque o token em comandos, `settings.json` do VS Code, arquivos do repo ou capturas. Envie um job curto e verifique a notificação real. O bot faz **somente notificação de saída**; ele não aceita comandos recebidos.

## 4. Worker persistente e operações

Primeiro execute em uma janela de terminal da RTX para testar:

```powershell
& $python "$lab\jaes-special-issue-nov26\infra\jaes_jobs.py" worker
```

Em outra sessão SSH, envie um teste com o Python absoluto do venv:

```powershell
& $python "$lab\jaes-special-issue-nov26\infra\jaes_jobs.py" submit --repo jaes --name smoke -- "$python" -c "print('GPU queue OK')"
& $python "$lab\jaes-special-issue-nov26\infra\jaes_jobs.py" list
```

Confira `.local_jobs/runs/1/stdout.log`, `stderr.log`, `manifest.json` e a mensagem Telegram. O worker usa lock exclusivo e SQLite, executa **um processo por vez**. O argumento literal `{run_dir}` em comandos de jobs vira a pasta daquela execução. Exemplo real (ajuste CLI e dataset após conferir `--help`):

```powershell
& $python "$lab\jaes-special-issue-nov26\infra\jaes_jobs.py" submit --repo jaes --name cec2-piloto -- "$python" infra/run_cec2.py --cec2-root "F:\Brian\Datasets\CEC2" --out "{run_dir}\outputs" --n-scenes 5 --seed 2026 --channels 2,6 --seconds 0 --min-score-s 1.0
```

`infra/run_cec2.py` adiciona o pacote importado ao caminho Python sem depender de `PYTHONPATH` na tarefa agendada. Para experimentos do João use `--repo tiresias` com o Python do venv dele e `-m tiresias_benchmark ...`, após instalar o projeto com `pip install -e .`.

Para execução após reinício **sem login interativo**, crie no Agendador de Tarefas do Windows uma tarefa `JAES RTX worker`: gatilho **Na inicialização**, ação **Iniciar um programa** = caminho absoluto do `$python`, argumentos = `"D:\brian\Python\jaes\jaes-special-issue-nov26\infra\jaes_jobs.py" worker`, iniciar em = raiz do repo. Use uma conta **padrão** com acesso aos discos e internet; selecione **Executar estando o usuário conectado ou não**, **Reiniciar se falhar** e desative parada automática por duração. O Windows pedirá a senha da conta para a tarefa. Teste `Iniciar` manualmente, reinicie a máquina e confirme em `list` e no Histórico da tarefa. Não instale dois workers. Evite hibernação/sono nos períodos de experimento; monitor sem necessidade pode desligar. Se a conta precisar de rede e o disco F: for mapeado, mapeamentos de usuário podem não existir numa tarefa não interativa: use disco local ou caminho UNC acessível à conta.

**Falhas:** jobs `running` no momento de crash passam a `interrupted` no reinício e **não são repetidos automaticamente**. Verifique processos/GPU e logs antes de reenviar. `cancel ID` só cancela job ainda na fila. Após alteração do HEAD, jobs antigos ficam `blocked`; ressubmeta os experimentos com o novo commit. Não faça `git pull` enquanto um job executa. O worker usa `subprocess` sem shell; quem consegue submeter pela conta SSH tem permissão para executar programas como aquela conta.

## 5. Resultados no GitHub

- O estado SQLite, logs e outputs volumosos ficam na RTX e não são publicados automaticamente. Depois da revisão, copie **somente** os CSVs/PNGs/PT relevantes de `.local_jobs/runs/ID/` para `results/` com nome de run, manifesto sanitizado e commit de origem.
- Com Git LFS disponível, antes de adicionar `.pt`: `git lfs track "*.pt"`; adicione `.gitattributes`, arquivos selecionados e faça `git status`/`git lfs ls-files`. O GitHub avisa acima de 50 MiB e bloqueia arquivos Git comuns acima de 100 MiB; CSVs grandes não pertencem ao histórico regular. Prefira agregados pequenos e registre onde ficam os dados brutos. Nunca faça `git add .` em uma pasta de resultados não inspecionada.
- Fazer branch e PR; puxar atualizações de ambos os repos, atualizar o submódulo no superprojeto **explicitamente** depois de revisar seu commit. O repo do João observado em `main` neste momento **ainda não exibe `.gitmodules`**: confirme em qual branch o submódulo foi adicionado antes de depender dele.

## Pendências locais para concluir a instalação

Permissão do laboratório para VPN/SSH, contas Windows de Brian/João, ACLs e política de acesso no tailnet; login Tailscale em cada cliente; chave pública por pessoa; token/chat ID do bot inseridos apenas na RTX; teste de conexão de outra rede; teste de reboot da tarefa; smoke de GPU e um experimento curto. Eu não tenho acesso à RTX para verificar esses passos remotamente.
