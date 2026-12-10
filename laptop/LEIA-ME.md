# Laptop (RTX 3050): retomada das redes SMALL até 60 épocas

## O que roda aqui

| Rede | Treino no laptop |
|---|---|
| SMALL-RAW | da época 58 até a 60 |
| SMALL-RAW-JIT4 | da época 26 até a 60 |
| NET-RAW | da época 42 até a 60, por último. Com 6 GB de VRAM ela usa `--grad-checkpoint`: mesmo lote 8 e mesma matemática (testado: perdas e gradientes idênticos), menos memória, ~30% mais lenta |

Na RTX rodam só as três redes L16 (em série) e, depois, a inferência e o escore de todas.

## 1. Dados (HD externo)

Copie os dados para estes caminhos:

| Dado | Caminho no laptop |
|---|---|
| EARS (as pastas `p001` … `p107`) | `C:\datasets\EARS\` |
| KEMAR do MMHR-HRIR | `C:\datasets\MMHR-HRIR\KEMAR_s.sofa` |

Em outros caminhos, passe `-EarsRoot` e `-Sofa`. O cache gerado pelo script ocupa alguns GB em `C:\datasets\ears-npy`. Com pouco disco, passe `-Cache ""`.

## 2. Código

No PowerShell, dentro da pasta do clone `jaes-special-issue-nov26`:

```powershell
git fetch origin
git checkout exp/diagnostic-013-laptop
git pull
```

## 3. Rodar

```powershell
powershell -ExecutionPolicy Bypass -File laptop\rodar_laptop.ps1
```

O script faz, em ordem:
1. cria o `.venv-laptop` e instala torch com CUDA, scipy, soundfile, h5py e numba (só na primeira vez);
2. confere a GPU, os dados e o SHA256 dos checkpoints;
3. gera o cache do EARS;
4. treina SMALL-RAW e depois SMALL-RAW-JIT4;
5. ao fim de cada rede, faz commit e push de `best.pt`, `last.pt`, `log.csv`, `config.json`, `train_summary.json` e `laptop_run.json` para a branch.

Se cair, faltar luz ou você fechar a janela, rode o mesmo comando de novo: ele retoma da última época salva. Para só conferir sem instalar nem treinar, use `-DryRun`.

## 4. Conferir

- No começo, a linha `GPU para o torch:` mostra a RTX 3050, não `none`.
- O `log.csv` de cada rede ganha uma linha por época; a coluna `step_s` é o tempo por passo.
- Deixe o laptop na tomada, em modo desempenho máximo, com a suspensão desligada.
- No fim aparece `fim. Avise o Claude…`. Depois disso, avise que a branch tem as redes prontas, para rodar a inferência e o escore na RTX.
