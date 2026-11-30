# JAES · Separação causal e realidade auditiva aumentada binaural

Repositório de trabalho de **Brian Lahr e João Victor Colombari Carlet** para desenvolver um artigo que estenda *Augmented Auditory Reality for Noise Reduction in Hearing Aids* (SOBRAC 2026). Reúne código, protocolos, experimentos, resultados rastreáveis e o manuscrito em LaTeX. A ordem de autoria e a publicação dos dados serão acordadas entre os pesquisadores.

> **Estado em 30/11/2026:** pesquisa em desenvolvimento. Não há benchmark completo em coorte independente, execução embarcada no Tiresias, demonstração de deadline contínuo ou evidência de benefício perceptual. Veja [o plano](docs/EXPERIMENTAL_PLAN.md) e [o registro de evidências](docs/EVIDENCE.md).

## Pergunta científica

Em AAR binaural com vozes concorrentes, como os erros de separação, a distorção espacial e a latência relativa afetam a atenção à fonte desejada? A análise deve distinguir a mistura acústica direta da via processada e medir sua superposição com o atraso físico, sem compensar a latência para melhorar artificialmente o resultado.

Para ouvido $e\in\{L,R\}$, um modelo de escuta é $y_e[n]=d_e[n]+\sum_{j\in\{A,B\}}g_j(\theta_j)\hat s_{j,e}[n-D_j]$. Aqui $d_e$ é o caminho direto, $\hat s_{j,e}$ é a imagem binaural estimada, $g_j$ é a atenção dependente da orientação e $D_j$ inclui captura, DSP e reprodução. Os ganhos gaussianos do demonstrador são definidos em dB; orientação da cabeça não condiciona automaticamente a TCN treinada em geometria fixa.

## Material e resultados preliminares

| Frente | O que foi feito | Limite atual |
| --- | --- | --- |
| `cec2_benchmark/` | DS/MVDR/MWF causais em replay, testes, auditoria de calibração e comparação pareada de 2/6 canais | Piloto V4 original teve **2 cenas distintas válidas** em 5; calibração pressupõe prefixo sem alvo; objeto B é `mistura − A` |
| `notebooks/EARS_KEMAR_*` | Máscaras ILD/IPD, FastICA/AuxIVA, GRU e TCN para duas vozes com HRIR KEMAR | Geometria tipicamente ±30°; sem validação de generalização a salas, HRTFs e cabeça móvel |
| AuxIVA | Piloto relatado em quatro cenas: mediana de ΔSI-SDR ≈20,4 dB (faixa 11,4–28,0 dB) | Amostra pequena; ainda falta coorte fixa, IC pareado e teste de identidade da saída |
| TCN | Checkpoint causal em Git LFS no repo de mestrado; diagnóstico curto das vozes do João mostrou melhorias por ouvido positivas | Diagnóstico na geometria de treino, não resultado estatístico nem teste fora da distribuição |
| [HeadTrack](https://github.com/BrianLahr/my-portfolio/tree/main/headtrack) | Celular orienta HRIR, TCN executa no PC, mistura direta pode ser ouvida/desligada | Uma captura mostrou p95 6,29 ms > prazo 5,80 ms, 377 esvaziamentos acumulados e placa reportando 203,2 ms; modo 2 hops ainda depende de medição no PC |

Esses números são **observações preliminares**, não comparações publicáveis. Os notebooks importados não contêm outputs salvos. A [proveniência](PROVENANCE.md) fixa o commit de origem; datasets e checkpoint não são duplicados.

## Estrutura

| Pasta | Uso |
| --- | --- |
| `paper/` | Manuscrito LaTeX e bibliografia; texto inicial contém lacunas explícitas |
| `docs/` | Plano experimental e registro do que a evidência sustenta |
| `cec2_benchmark/` | Snapshot do pacote JAES original, documentação e testes |
| `notebooks/` | Pilotos EARS/KEMAR e CEC2, mantidos com seus nomes originais |
| `infra/` | Fila de jobs para RTX 3060, notificações Telegram e guia Windows/Tailscale/VS Code |
| `results/` | Modelo de registro; resultados brutos não entram automaticamente no Git |

## Caminho para um artigo defensável

1. Fixar pergunta, separadores, conjunto de teste e unidade de análise antes de ver resultados; separar EARS/KEMAR de CEC2.
2. Comparar AuxIVA, TCN e controles **nas mesmas cenas**, com ganho, identidade A/B e latência efetiva controlados; contabilizar cenas falhas.
3. Medir ΔSI-SDR/SIR, vazamento e conservação do alvo, ITD/ILD/IPD/IACC, métricas de inteligibilidade quando válidas, RTF, p95/p99/máximo por hop, memória e plataforma. ICs pareados por cena; analisar dependência de falante e sala.
4. Propagar as estimativas e o **atraso físico não compensado** pelo modelo AAR com e sem caminho direto; medir resposta a yaw, estabilidade de seleção e degradação espacial.
5. Testar ângulos, salas/BRIRs, HRTFs, SNRs e movimento fora do treino; medir falhas de permutação e prazo em execução contínua, com loopback para latência eletroacústica.
6. Ligar cada figura a IDs de cena, configuração, hash de código e saída. Sem inferir desempenho de aparelhos auditivos a partir do replay Python. Avaliação humana requer protocolo ético aplicável antes da coleta.

Detalhes estão em [EXPERIMENTAL_PLAN.md](docs/EXPERIMENTAL_PLAN.md). O texto do artigo em [paper/main.tex](paper/main.tex) é um esqueleto de escrita, sem resultados inventados.

## Reprodução inicial

```powershell
cd cec2_benchmark
python -m pip install -r requirements.txt
python -m pytest -q
python -m jaes_sep.benchmark --cec2-root "F:\Brian\Datasets\CEC2" --diagnose
```

Os READMEs herdados usam o antigo nome `jaes_causal_separation/`; execute a partir de `cec2_benchmark/`. O proprietário criou este repositório público sob licença MIT; conferir os termos de cada dataset, SOFA, áudio, checkpoint e eventual código externo antes de redistribuir. O projeto de João `yaw-walk-with-me` é referenciado, não incorporado. Para colaborar, use branches e PRs com descrição da evidência, causalidade, latência e testes; veja [CONTRIBUTING.md](CONTRIBUTING.md).

## RTX 3060 compartilhada

A [infraestrutura de pesquisa](infra/README.md) documenta SSH privado via Tailscale, VS Code Remote-SSH, fila FIFO local de um processo por GPU, logs/manifests por job, bot Telegram de saída e publicação seletiva de CSV/PNG/PT. Instalar serviços, configurar contas, liberar acesso à rede do laboratório e inserir o token são etapas locais; o código sozinho não instala nem conecta a RTX.
