from pathlib import Path
import nbformat as n
root=Path(__file__).resolve().parents[1]
nb=n.v4.new_notebook()
md=lambda s:nb.cells.append(n.v4.new_markdown_cell(s))
code=lambda s:nb.cells.append(n.v4.new_code_cell(s))
md(r'''# CEC2 — Separação de fontes com **3 métodos clássicos causais**
## DS · MVDR · MWF binaural

**Problema:** dadas duas ou seis observações de microfones de aparelhos auditivos, estimar a imagem binaural do alvo **A** e a interferência residual **B** em streaming. O alvo limpo do CEC2 só pode ser usado na **avaliação**, não na inferência. 

**Por que estes três métodos?** Eles são uma progressão física: alinhamento e soma (DS), minimização espacial de potência com restrição (MVDR) e estimação de mínima variância quadrática média da imagem binaural (MWF). São alternativas lineares ao mascaramento ILD/IPD, que não apresentou a qualidade desejada.

**Atenção:** este laboratório é causal, mas não valida um aparelho auditivo em hardware ou comunicação bilateral. O teste de deadline no Python não equivale a hard real-time.
''')
md(r'''## Modelo e geometria

Em cada frequência, $\mathbf X[k,m]\in\mathbb C^{M}$ contém as observações. Para uma fonte-alvo $A$ e interferência agregada $B$,

$$\mathbf X[k,m]=\mathbf A[k,m]+\mathbf B[k,m].$$

As matrizes de covariância $\mathbf R_{nn}=\mathbb E[\mathbf B\mathbf B^H]$ e $\mathbf R_{xx}=\mathbb E[\mathbf X\mathbf X^H]$ são **estimadas com amostras já observadas**, usando um período inicial de interferência e um período posterior de mistura.

$$\hat{\mathbf R}_{AA}=\Pi_{\succeq0}(\hat{\mathbf R}_{xx}-\hat{\mathbf R}_{nn}).$$

A projeção $\Pi_{\succeq0}$ remove autovalores negativos da estimativa. Isso **não** torna a estimativa exata. Se a interferência mudar, a diferença de covariâncias fica enviesada.

O vetor de transferência relativo $\mathbf d[k]$ é o autovetor principal de $\hat{\mathbf R}_{AA}$, normalizado por $d_0=1$ quando bem definido.
''')
md(r'''## Três estimadores

**1. Delay-and-Sum com alinhamento de fase:** $\mathbf w_{\mathrm{DS}}\propto e^{j\arg\mathbf d}$, normalizado para $\mathbf w_{\mathrm{DS}}^H\mathbf d=1$. Produz $\hat S_A=\mathbf w^H\mathbf X$, reprojetado para os canais de referência L/R.

**2. MVDR:**

$$\mathbf w_{\rm MVDR}=\frac{(\mathbf R_{nn}+\lambda\mathbf I)^{-1}\mathbf d}{\mathbf d^H(\mathbf R_{nn}+\lambda\mathbf I)^{-1}\mathbf d}.$$

**3. MWF binaural:**

$$\hat{\mathbf A}_{LR}=\mathbf P_{LR}\underbrace{\mathbf R_{AA}(\mathbf R_{AA}+\mu(\mathbf R_{nn}+\lambda\mathbf I))^{-1}}_{\mathbf W_{\rm MWF}}\mathbf X.$$

$\mathbf P_{LR}$ seleciona os canais CH1 L/R. Para **todos os métodos**, definimos $\hat{\mathbf B}_{LR}=\mathbf X_{LR}-\hat{\mathbf A}_{LR}$. É uma decomposição *consistente com a mistura*, não garantia de que B esteja livre do alvo.

**Limitação:** se a cena muda ou a cabeça gira, as covariâncias espaciais e o RTF congelados podem deixar de ser válidos.
''')
code(r'''from pathlib import Path
import sys
# Localizar o pacote em diferentes configurações de VS Code/Jupyter.
# O ZIP cria jaes_causal_separation/jaes_sep, que pode estar
# um nível abaixo da raiz do workspace mestrado-eesc.
workspace = Path.cwd().resolve()
search_roots = (workspace, *workspace.parents)
project_candidates = [
    option
    for base in search_roots
    for option in (base, base / "jaes_causal_separation")
]
# Caminho sugerido por padrão para a instalação local Windows.
project_candidates.append(
    Path(r"F:\Brian\Documentos\Mestrado\mestrado-eesc\jaes_causal_separation")
)
project_root = next(
    (p for p in project_candidates if (p / "jaes_sep" / "__init__.py").is_file()),
    None,
)
if project_root is None:
    raise FileNotFoundError(
        "Não encontrei jaes_sep/__init__.py. Extraia o ZIP inteiro "
        "na raiz mestrado-eesc, mantendo a pasta jaes_causal_separation. "
        f"Diretório atual do Jupyter: {workspace}"
    )
sys.path.insert(0, str(project_root))
print(f"Módulo jaes_sep localizado em: {project_root}")
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import Audio, display, Image
from jaes_sep.stream import STFTConfig,process_identity
from jaes_sep.spatial import Calibration,CausalSpatialBank
from jaes_sep.data import DEFAULT_ROOT,discover,load_scene
from jaes_sep.experiment import evaluate
''')
md('## 1. Escolher o dataset e uma cena\n\nO notebook encontra as cenas reais em `F:\\Brian\\Datasets\\CEC2`. **Se esse diretório estiver inacessível, utiliza um teste sintético identificado como tal**. O conjunto de teste sintético NÃO informa o desempenho no CEC2.')
code(r'''CEC2_ROOT=Path(r"F:\Brian\Datasets\CEC2")
SCENE_ID=None          # ex.: "S00123", ou None para o primeiro arquivo completo
CHANNELS=2             # 2 = CH1 L/R; 6 = CH1,CH2,CH3 L/R
SECONDS=8.0            # deve ser > 5.4 s para calibração e avaliação
N_FFT_REAL=512
HOP_REAL=128
RUN_OUTPUT=Path('notebook_outputs')

if CEC2_ROOT.exists() and discover(CEC2_ROOT):
    avail=discover(CEC2_ROOT)
    print('CEC2 detectado:',len(avail),'cenas candidatas; primeiras:',[p.name for p in avail[:5]])
    files=[p for p in avail if not SCENE_ID or p.name.startswith(SCENE_ID+'_')]
    scene=None
    for f in files:
        try:
            scene=load_scene(f,channels=CHANNELS,seconds=SECONDS)
            break
        except (FileNotFoundError,ValueError):pass
    if scene is None:raise RuntimeError('Cenas encontradas, mas nenhuma completa para os canais selecionados')
    is_synthetic=False
else:
    from scripts.make_synthetic import create
    p=create(Path('data_synthetic'))
    scene=load_scene(p,channels=2,seconds=6.4)
    is_synthetic=True
    print('ATENÇÃO: DEMONSTRAÇÃO SINTÉTICA. Nenhum resultado é proveniente do CEC2 real.')
print('Scene:',scene.scene_id,'Fs:',scene.fs,'channels:',scene.mixture.shape[1],
      'duration:',round(len(scene.mixture)/scene.fs,2),'synthetic:',is_synthetic)
''')
md('## 2. Verificar reconstrução STFT causal\n\nO teste de identidade usa WOLA e deve devolver o sinal original com atraso **D=N−H**, sem consultar amostras futuras. Essa é uma propriedade do pipeline de análise/síntese, não da qualidade de separação.')
code(r'''cfg=STFTConfig(256 if is_synthetic else N_FFT_REAL,
               64 if is_synthetic else HOP_REAL, scene.fs)
x=scene.mixture[:min(len(scene.mixture),cfg.fs),:2]
y=process_identity(x,cfg)
D=cfg.delay_samples
reconstruction_error=np.max(np.abs(y[D+cfg.hop:]-x[cfg.hop:-D]))
print(f'N={cfg.n_fft}; H={cfg.hop}; atraso={cfg.delay_ms:.3f} ms; prazo/bloco={cfg.deadline_ms:.3f} ms; erro identidade={reconstruction_error:.3g}')
assert reconstruction_error<1e-7
''')
md('## 3. Calibração causal com mistura apenas\n\nAs duas janelas devem estar em ordem cronológica. A saída antes do fim da calibração é apenas **passthrough**. O notebook registra isso explicitamente e só computa as métricas mais tarde.')
code(r'''cal=Calibration(
    noise_start_s=.15,
    noise_end_s=1.65,
    mix_start_s=2.20,
    mix_end_s=3.30,
    loading=.05,
    speech_weight=1.0,
)
report=evaluate(scene,cfg,cal,
                output=RUN_OUTPUT/scene.scene_id/f'{scene.mixture.shape[1]}ch',
                save_audio=True,make_figures=True)
print('Filtro calculado ao final de',round(report['diagnostics']['calibration_ready_s'],3),'segundos')
print('Auditoria pós-hoc do prefixo:',report['diagnostics']['target_rms_prefix'], '(alvo RMS)',
      report['diagnostics']['interferer_rms_prefix'],'(interferência RMS)')
print('Consistência da mistura NRMSE:',report['diagnostics']['mix_nrmse'])
''')
md('## 4. Resultados dos três métodos\n\n- **SI-SDR** é invariante a escala e avalia semelhança ao alvo, mas não captura todas as distorções espaciais.\n- **SIR por decomposição** usa os componentes originais **depois do processamento**, para quantificar vazamento; não os usa no algoritmo de inferência.\n- **STOI/ESTOI** são métricas objetivas, não equivalentes a avaliações subjetivas de aparelhos auditivos.\n- **ILD/IPD** caracterizam desvios espaciais da estimativa em relação ao alvo puro.')
code(r'''df=pd.DataFrame(report['scores']).set_index('method')
cols=['si_sdr_mean_db','si_sdr_interference_mean_db',
      'sir_improvement_db','target_component_snr_db','stoi_mean','estoi_mean',
      'ild_rmse_db','ipd_rmse_deg']
display(df[cols].round(3))
print('Informação temporal e CPU:')
for key in ['algorithm_delay_ms','hop_deadline_ms','rtf','block_p50_ms','block_p95_ms','block_p99_ms','block_max_ms','overrun_pct']:
    print(f'  {key}: {report["diagnostics"][key]:.4g}')
''')
md('## 5. Duas referências originais versus as duas saídas de cada separador\n\nTodos os gráficos usam **a mesma escala de amplitude e de espectrograma**. Observe especialmente se A aparece em B durante pausas do interferente. Não julgue somente o alvo!')
code(r'''out_dir=RUN_OUTPUT/scene.scene_id/f'{scene.mixture.shape[1]}ch'
display(Image(filename=str(out_dir/'waveforms.png')))
display(Image(filename=str(out_dir/'spectrograms.png')))
''')
md('## 6. Escuta comparativa — escala única de volume\n\nOs WAVs foram exportados como PCM_24 com um único ganho para todos os métodos. A interface de áudio aqui não normaliza cada clipe individualmente. Os arquivos de avaliação foram **alinhados removendo o atraso fixo somente para comparação**; o `CausalSpatialBank` interno preserva o atraso.')
code(r'''for label in ['reference_target','reference_interference','mixture',
              'das_target','das_interference','mvdr_target','mvdr_interference',
              'mwf_target','mwf_interference']:
    print(label)
    display(Audio(filename=str(out_dir/(label+'.wav')),normalize=False))
''')
md(r'''## 7. Por que o RTF pode falhar no CEC2?

- Primeiro, o RTF é inferido de uma diferença de covariâncias; se o interferente muda entre o prefixo e a mistura, o autovetor principal pode não representar o alvo.
- Segundo, a orientação da cabeça e a acústica da sala podem variar no CEC2. Este protótipo usa **filtro congelado** e não acompanha essas mudanças.
- Terceiro, CH1 L/R são apenas dois canais; não há um grande arranjo espacial. A estimativa pode se tornar mal condicionada.
- Quarto, o componente B é o **resíduo do alvo**, o que não significa que B tenha sido recuperado exatamente.

O objetivo didático não é escolher um vencedor por uma cena, mas verificar qual hipótese física falha. O próximo experimento poderá usar BRIR/HRIR previamente medidas para obter RTFs sem estimá-las da mistura, e então estudar a propagação do erro de calibração.
''')
md('## 8. Exercício opcional: mudar apenas N e H\n\nAlterar o tamanho da janela muda o atraso e a resolução espectral. Teste duas escolhas sem modificar a calibração. Não aumente o contexto temporal por tentativa e erro sem comparar com o orçamento de latência do AAR.')
code(r'''# Descomente para executar mais duas configurações (custo adicional de execução).
# all_rows=[]
# for n,h in [(256,64),(512,128)]:
#     r=evaluate(scene,STFTConfig(n,h,scene.fs),cal,output=None)
#     all_rows.extend([{**row,'n_fft':n,'hop':h,'delay_ms':1000*(n-h)/scene.fs}
#                      for row in r['scores']])
# display(pd.DataFrame(all_rows)[['method','n_fft','delay_ms','si_sdr_mean_db','stoi_mean']])
''')
md('## 9. Exercício opcional: 2 versus 6 microfones\n\nO CEC2 possui CH1/CH2/CH3 L/R. A configuração de seis microfones é **um benchmark de mais informação disponível**, não prova que o dispositivo pode trocar esses seis sinais no hardware atual. Compare com as mesmas cenas e parâmetros.')
code(r'''# Requer os três canais presentes no CEC2 real.
# if not is_synthetic:
#     from jaes_sep.data import load_scene
#     six=load_scene(Path(scene.paths['mixed_CH1']),channels=6,seconds=SECONDS)
#     r6=evaluate(six,cfg,cal,output=RUN_OUTPUT/six.scene_id/'6ch')
#     display(pd.DataFrame(r6['scores'])[['method','si_sdr_mean_db','stoi_mean','ild_rmse_db']])
''')
md(r'''## 10. Conclusão metodológica para a SOBRAC/JAES

As métricas que você obtiver com o CEC2 devem ser relatadas como resultados de **separação espacial causal com calibração inicial, aplicada a cenas sintéticas baseadas em respostas acústicas**. O uso de um prefixo com interferência apenas é a restrição central do experimento; não há inferência cega universal. Para inserção no AAR, manter os atrasos **não compensados** na síntese da cadeia completa. Separar efeitos de direção, calibragem, supressão residual, latência e preservação de pistas interaurais.

### Leituras
- [Clarity CEC2 — especificação dos dados](https://claritychallenge.org/docs/cec2/data/cec2_data)
- [Van den Bogaert et al., JASA 2009 — MWF binaural](https://doi.org/10.1121/1.3023069)
- [Souden et al., IEEE TASLP 2010 — MVDR e Wiener](https://doi.org/10.1109/TASL.2009.2025790)
- [Frost, Proc. IEEE 1972 — array processing sob restrições](https://doi.org/10.1109/PROC.1972.8817)
''')
nb.metadata={'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},
             'language_info':{'name':'python','version':'3.11'}}
out=root/'notebooks/01_CEC2_DS_MVDR_MWF_causal.ipynb'
n.write(nb,out)
print(out, len(nb.cells))
