"""Rebuild the CEC2 causal multi-scene notebook (Jupyter 4 schema)."""
from pathlib import Path
import nbformat as nbf

p=Path(__file__).resolve().parents[1]/'notebooks'/'02_CEC2_benchmark_estatistico_causal.ipynb'
nb=nbf.v4.new_notebook()
md=lambda s:nb.cells.append(nbf.v4.new_markdown_cell(s))
code=lambda s:nb.cells.append(nbf.v4.new_code_cell(s))
md(r'''# CEC2 — Benchmark estatístico de três separadores causais (DS, MVDR, MWF)

**Objetivo de pesquisa:** comparar o custo e o desempenho de três estimadores espaciais clássicos em **exatamente as mesmas cenas do CEC2**, usando dois ou seis microfones. Os estimadores operam quadro a quadro, sem ler o futuro. As referências `target`/`interferer` entram *somente* nas métricas e na auditoria **após a inferência**.

**Advertências científicas:** o prefixo de calibração com interferência isolada não é garantido; parte das cenas falhará na auditoria. O objeto B é o residual `mistura − alvo estimado`, não uma segunda fonte otimizada independentemente. RTF em execução offline não é certificado de tempo real de hardware. `6ch` requer sincronização/links que este estudo não implementa.

O conjunto oficial `dev` tem cenas reverberantes com movimentos de cabeça e interferentes agregados (música, fala ou ruído). **Não ajustamos hiperparâmetros a partir dos sinais limpos de cada cena.**''')
md('## 1. Imports e localização do código')
code('''from pathlib import Path
import sys
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from IPython.display import Audio, Image, display

root = Path.cwd().resolve()
for c in [root,*root.parents,root/"jaes_causal_separation",root.parent/"jaes_causal_separation"]:
    if (c/"jaes_sep"/"__init__.py").is_file():
        PROJECT_ROOT=c
        break
else:
    raise FileNotFoundError("jaes_sep não encontrado: extraia o ZIP na raiz do mestrado-eesc")
sys.path.insert(0,str(PROJECT_ROOT))
from jaes_sep.data import diagnose,discover,load_scene
print("Projeto:",PROJECT_ROOT)
print("Python:",sys.executable)''')
md('## 2. Descoberta e auditoria inicial de cenas')
code('''CEC2_ROOT=Path(r"F:\\Brian\\Datasets\\CEC2")
# Não substitua por um path sintético ao publicar resultados reais.
print(diagnose(CEC2_ROOT, "dev"))
files=discover(CEC2_ROOT,split="dev")
assert files, "Nenhuma cena encontrada. Veja os caminhos acima."
print(f"{len(files)} cenas descobertas no dev; primeira: {files[0]}")''')
md(r'''## 3. Definir protocolo antes de conhecer os resultados

- Seleção pseudorrandômica determinística de **120 cenas** (substitua por outro número pré-fixado). Sem escolher as que tiveram melhor separação.
- `channels=2,6`: ambas as configurações são executadas nas mesmas cenas.
- Calibração: prefixo ruidoso `0.15–1.65 s`; mistura com alvo `2.20–3.30 s`. São **hipóteses**, auditadas após o processamento. Não ajuste as janelas por cena olhando as referências.
- A análise do resultado só começa depois da calibração; isso não é um sistema que funciona do primeiro instante.
- Latência efetiva `D=N` com fila explícita de um bloco (`N−H` interno + `H` de emissão); período de bloco `H/fs`; RTF medido por separador separadamente; tempo de criação do filtro reportado à parte.
- A avaliação é uma **coorte de cenas do CEC2**, não um teste de inteligibilidade subjetivo.''')
code('''import subprocess
OUT=PROJECT_ROOT/'outputs_jaes_benchmark'
N_SCENES_PILOT=3
N_SCENES_MAIN=120
SEED=2026

def run_benchmark(n_scenes:int, out:Path, channels:str='2,6', bootstrap:int=1000):
    cmd=[sys.executable,'-m','jaes_sep.benchmark',
         '--cec2-root',str(CEC2_ROOT),'--out',str(out),
         '--n-scenes',str(n_scenes),'--seed',str(SEED),
         '--channels',channels,'--bootstrap',str(bootstrap),
         '--audio-scenes','3','--n-fft','512','--hop','128',
         '--seconds','0']
    print(' '.join(cmd))
    subprocess.run(cmd,cwd=PROJECT_ROOT,check=True)

RUN_PILOT=False   # -> True para executar 3 cenas reais
RUN_FULL=False    # -> True somente depois do piloto e da auditoria
if RUN_PILOT:
    run_benchmark(N_SCENES_PILOT,OUT/'pilot',bootstrap=300)
if RUN_FULL:
    run_benchmark(N_SCENES_MAIN,OUT/'main',bootstrap=2000)
''')
md('## 4. Resultados agregados e intervalos de confiança')
code('''RESULT_DIR=OUT/'main'  # use OUT/'pilot' durante o piloto
p=RESULT_DIR/'summary.csv'
if p.is_file():
    scores=pd.read_csv(p)
    display(scores.groupby(['microphones','method'])[
        ['si_sdr_improvement_db','stoi_mean','rtf_active','overrun_active_pct']
    ].agg(['count','median','mean']).round(3))
    display(pd.read_csv(RESULT_DIR/'aggregates.csv').head(20))
    display(pd.read_csv(RESULT_DIR/'paired_differences.csv').head(20))
else:
    print('Execute o piloto ou o lote principal, depois altere RESULT_DIR.')''')
md('## 5. Coorte completa versus calibração válida')
code('''p=RESULT_DIR/'calibration_subgroups.csv'
if p.is_file():
    display(pd.read_csv(p))
    with open(RESULT_DIR/'report.json',encoding='utf8') as f:
        import json
        print(json.load(f))
else:
    print('A auditoria aparecerá após executar o benchmark.')''')
md('## 6. Figuras populacionais e exemplos de escuta não selecionados por desempenho')
code('''for name in ['figure_si_sdr_improvement_db.png','figure_stoi_mean.png','figure_rtf_active.png']:
    p=RESULT_DIR/name
    if p.is_file():display(Image(filename=str(p)))

sample_root=RESULT_DIR/'listening_samples'
if sample_root.is_dir():
    cases=sorted(sample_root.glob('S*'))
    print('Exemplos selecionados ANTES de observar as métricas:',[p.name for p in cases])
    for case in cases[:2]:
        for config in ['2ch','6ch']:
            path=case/config
            if not path.is_dir():continue
            print(case.name,config)
            if (path/'waveforms.png').exists():display(Image(filename=str(path/'waveforms.png')))
            if (path/'spectrograms.png').exists():display(Image(filename=str(path/'spectrograms.png')))
            for label in ['reference_target','reference_interference','mixture',
                          'das_target','mvdr_target','mwf_target',
                          'das_interference','mvdr_interference','mwf_interference']:
                wav=path/(label+'.wav')
                if wav.exists():
                    print(label)
                    display(Audio(filename=str(wav),normalize=False))
else:
    print('Áudios aparecerão em listening_samples/ após executar o benchmark.')''')
md(r'''## 7. Interpretação estatística e limites

- `aggregates.csv`: média, mediana, quartis, IC95% por *scene bootstrap* e, quando houver metadados, IC95% por agrupamento de sala (*room cluster bootstrap*).
- `paired_differences.csv`: diferenças dos métodos contra DS **na mesma cena**; e 6ch−2ch por método, nas mesmas cenas.
- `calibration_subgroups.csv`: resultados de todas as cenas, de cenas que satisfazem as hipóteses de calibração, e das que não satisfazem. **Não reportar apenas a coorte favorável.**
- `run_config.json` e `selected_scene_ids.txt`: permitem reproduzir a seleção e verificar que ela foi congelada antes de obter métricas.
- `rtf_active`, `p99_active_ms`, `overrun_active_pct` referem-se à execução por **método individual**, com buffers e STFT/iSTFT. A construção do filtro é separada (`calibration_build_ms`). **Só uma implementação com agendamento real-time e interface física pode afirmar execução contínua sem dropouts.**
- No paper: `interferer_CH1` pode incluir mais de uma fonte, e ``*_hr.wav`` registra orientação; a estabilidade do filtro espacial com movimento da cabeça não está garantida.
''')
nb.metadata={'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},'language_info':{'name':'python'}}
nbf.validate(nb)
nbf.write(nb,p)
print('Notebook:',p)
