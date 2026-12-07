# Registro de evidências e incertezas

| Afirmação | Suporte localizado | Limite/ação |
| --- | --- | --- |
| Existe um pacote de benchmark causal DS/MVDR/MWF | `cec2_benchmark/jaes_sep/` e testes; docs V2/V4 | Testar no ambiente com dependências e CEC2; não equiparar replay a hard real-time |
| Piloto V4 CEC2 teve duas cenas distintas válidas | `cec2_benchmark/README_PILOTO_V4.md` | Relatório antigo, sem CSV bruto neste repo; repetir em coorte fixa |
| Piloto AuxIVA em quatro cenas teve mediana ΔSI-SDR ~20,44 dB | Observação de pesquisa comunicada pelo pesquisador; notebook `EARS_KEMAR_ICA_AuxIVA_comparacao.ipynb` | CSVs, seeds, áudios, checkpoint e hashes faltam; não usar como resultado final |
| Diagnóstico TCN em vozes do João ±30° foi positivo | Saída de autodiagnóstico relatada na sessão; código do HeadTrack no portfolio | Curto, geometria de treino, sem IC nem teste independente; repetir e arquivar manifesto |
| Demonstração HeadTrack teve interrupções temporais | Captura relatada: DSP p95 6,29/5,80 ms, 377 underflows acumulados, dispositivo 203,2 ms | Instrumentar contínuo, modo 2 hops, loopback; não interpretar a latência reportada pela placa como medição eletroacústica completa |
| AAR causal com direto sem atraso teve B negativo em 36/36 comparações método–cena | `runs/validation-002/ANALYSIS.md` e `contrastes.csv`: AuxIVA −0,110 (faixa −0,153…−0,074), máscara −0,151 (−0,188…−0,111) | 3 díades/18 cenas, exploratório, sem IC nem significância; não é campanha confirmatória |
| Atraso de entrega medido foi 768 amostras (17,415 ms), com 0 overruns | `runs/validation-002/records/*.json` e `scenes/*/*/timeline.json`: WOLA 256 + coleta 256 + cálculo 256; p99 ≤ 0,941 ms, máximo 3,394 ms, prazo 5,805 ms | Linha do tempo de blocos; não é loopback eletroacústico de hardware |
| Mesmo sem reservar hop de cálculo (atraso 512 amostras), B permaneceu negativo em 36/36 | `runs/validation-002/sensitivity-512/`: AuxIVA −0,075, máscara −0,105, L_delay 0,203 | Sensibilidade à captura já congelada (`validation-001`); não é o resultado principal |
| AuxIVA online resolveu identidade em 18/18 cenas, correta em 18/18, primeiro reforço em 2,0085 s | `runs/validation-002/records/*.json`: status `assigned`, margem pós-hoc positiva | Uma cena teve uma troca de sinal em janela de 1 s; regra de tentativa única preservada |
| Composição alinhada (legado) reverte o sinal de B na cena diagnóstica | `runs/validation-002/records/p090-p091_-020.json`: B alinhado +0,045 (máscara) e +0,107 (AuxIVA); causal −0,135 e −0,090 | Uma única cena; apenas diagnóstico, não resultado principal |
| Separação alinhada foi positiva: ΔSI-SDR +10,2/+9,4 dB (AuxIVA) e +6,8/+6,9 dB (máscara) | `runs/validation-002/contrastes.csv`, métricas secundárias | Diagnóstico alinhado; não explica sozinho o efeito final do AAR |

Os notebooks importados contêm zero células de saída salvas; indicadores acima não são extraídos de resultados arquivados aqui. Adicionar apenas evidência com configuração, IDs, hashes, referência, falhas, plataforma e script de geração. O piloto causal de 07/12 é a primeira evidência deste repositório com manifesto congelado, IDs de job, hashes, traços de bloco e figuras reproduzíveis; continua exploratório.


## Extensão diagnóstica de 07/12/2026 (`runs/diagnostic-001/`)

| Afirmação | Suporte localizado | Limite/ação |
| --- | --- | --- |
| A métrica usada é íntegra: referência contra si = 1,0, atraso comum compensado = 1,0 e mistura unitária idêntica ao `UNPROC` (erro 0) | `runs/diagnostic-001/parity.json`, `controls/*.json` | 6 cenas balanceadas de 60°; `pyclarity 0.9.0`, sem modificação |
| A degradação persiste após os controles: `ORACLE-D − UNPROC = −0,121`; máscara −0,151 e AuxIVA −0,110 vs `UNPROC` | `runs/diagnostic-001/tables/summary.json`; `gated.csv` | 18 cenas pareadas; exploratório, sem IC |
| O benefício do oráculo cruza zero em ≈5,5–6 ms: +0,121 a 0 ms, +0,041 a 4 ms, +0,003 a 5,8 ms, −0,033 a 8 ms, −0,146 a 17,4 ms | `runs/diagnostic-001/tables/sweep_summary.csv`; figura 1 | Varredura em 6 cenas de 60°; não se assume monotonicidade |
| O eco ponderado do alvo (+6,7 dB, sem interferente) derruba o MBSTOI de 0,773 para 0,707; reforçar só o interferente é neutro | `controls/*.json`; `complementary.csv` | Controle físico do comb filtering, não percepção |
| O `L_gate + L_est = L_residual` fecha com erro 0 em todas as cenas | `runs/diagnostic-001/gated/*.json` | 36 decomposições (18 × 2 métodos) |
| O fallback da AuxIVA é 33,44% fixo (primeiros ≈2,01 s) e **melhora** o MBSTOI em 0,024; o estimador custa 0,013; líquido −0,010 vs oráculo atrasado | `runs/diagnostic-001/gated.csv`; `tables/summary.json` | 18 cenas; fallback é protetor, não causa |
| STOI e LSD concordam qualitativamente: `ORACLE-D` abaixo de `UNPROC`; LSD cresce com o atraso | `runs/diagnostic-001/tables/complementary.csv`, `target_echo_sweep.csv` | `pystoi` local; LSD é diagnóstico, não métrica perceptual validada |

Não executar a campanha definitiva com a linha do tempo atual. A região promissora (≤≈5,8 ms) exige hop/frame menores que o piso de 512 amostras da pipeline; é mudança de projeto a testar em piloto dedicado, não ajuste de análise.


## Extensão ganho × atraso de 07/12/2026 (`runs/diagnostic-002/`)

| Afirmação | Suporte localizado | Limite/ação |
| --- | --- | --- |
| O efeito não é monotônico em λ: em D≥2 ms, λ=0,5 é negativo (até −0,043 a 2 ms) e λ=1 é positivo até ~4 ms | `runs/diagnostic-002/tables/grid_summary.csv`; figura 1 | 6 cenas de 60°; λ é escala diagnóstica, não nível de reprodução |
| Em λ=1 oficial, a última condição consistente nas 3 díades é D=3,9909 ms (176 amostras); cruzamento ≈5,5–6 ms | `grid_summary.csv`; figura 3 | Sem IC; unidade é a díade |
| Em D=17,415 ms todas as intensidades são negativas (−0,064 a −0,145) | `grid_summary.csv` | O atraso longo não é recuperável por escala de ganho |
| O mínimo espectral do filtro do alvo em D=768 é 0,081 (λ=0,5), 0,459 (λ=0,25), 1,162 (λ=1), 2,243 (λ=1,5) e 3,324 (λ=2) | `figures/fig5_spectral`; `manifest.json` | Em λ≥1 não há cancelamento absoluto; a perda é comb/relativa |
| Haveria margem líquida positiva só até ~4 ms após ~0,03 de erro de estimador | `ANALYSIS.md`; `gated.csv` de `diagnostic-001` | Estimador conservador; separadores reais não foram executados |
| Alinhar só a referência infla o MBSTOI em +0,14…+0,20; alinhar referência e saída é inerte | `runs/diagnostic-002/tables/alignment.csv`; figura 4 | Diagnóstico otimista; resultados oficiais sem shift são primários |
| Não há clipping: pico máximo −9,8 dBFS e fração ≥1,0 nula em todas as células | `grid.csv`; figura 6 | Condições offline, não níveis seguros de reprodução |
| FFT/hop 256/128 (D=8,707 ms) cai na região negativa; 128/64 (4,354 ms) e 64/32 (2,177 ms) são os candidatos a testar | `ANALYSIS.md` | Não presumir que funcionarão; resolução espectral cai muito |

## Piloto de baixa latência 128/64 de 07/12/2026 (`runs/validation-lowlat-128/`)

| Afirmação | Suporte localizado | Limite/ação |
| --- | --- | --- |
| Com FFT/hop 128/64, D=192 amostras (4,354 ms), L_delay cai de 0,263 para 0,085 | `runs/validation-lowlat-128/comparacao_validation-002.csv` | 18 cenas; mesmo contrato causal |
| B sobe ~+0,10, mas não fica positivo na média: AuxIVA −0,010 (6/18 > 0, todas a 20°) e máscara −0,031 (0/18) | `resumo_cenas.csv`, `resumo_diades.csv` | Parte do ganho é devolvida: L_res sobe ~0,07–0,09 com a FFT curta |
| O fallback de 33,4% da AuxIVA é por desenho (calibração de 2 s em cenas de 6 s) | `records/*.json` (`first_available_ms` = 2002,7) | Não é efeito do 128 |
| Uma troca de identidade da AuxIVA (`p094-p095_-060`, B = −0,124) | `records/p094-p095_-060.json` (margem −12,2 dB) | Em 512/256 eram 18/18 corretas |
| Overruns em Python/Windows: máscara 42 e AuxIVA 156 de 74 520 blocos; p99 ≤ 1,62 ms contra prazo de 1,45 ms | `records/*.json` | Cronometragem de software, não hardware |

## λ × separadores reais de 07/12/2026 (`runs/diagnostic-003/`, pré-registrado)

| Afirmação | Suporte localizado | Limite/ação |
| --- | --- | --- |
| λ=1 reproduz bit a bit todos os escores congelados (144/144), e os fechamentos dão erro 0 | `D*/reuse_checks.json`, `tables/closure.json` | Controle C1 |
| O MBSTOI é invariante a nível (ΔQ = 0 para c·y, c ∈ {0,5; 2}), logo λ ≡ atenuar o caminho direto por 1/λ | `tables/level_control.csv` | Controle C2, 3 cenas |
| Em D=4,354 ms, a máscara passa de −0,031 (0/18) em λ=1 a +0,006 (13/18) em λ=2 e +0,016 (18/18, 3 díades) em λ=3; só reforço dá +0,026 (18/18) | `tables/summary_by_lambda.csv`, `reinforcement_only.csv`; figura 1 | λ ≥ 2 excede a política de +10 dB; condição offline |
| A AuxIVA fica em platô ≈0 em D=192 (−0,010 … −0,000); metade de L_res é L_gate (0,47 em λ=1), e a cena com troca de identidade piora com λ (até −0,301) | `tables/decomposition.csv`, `contrasts_by_case.csv` | Gate de calibração e identidade limitam; λ não resolve |
| Em D=17,415 ms nenhum λ ∈ [0,5; 4] torna oráculo ou separadores positivos; os separadores pioram com λ | `summary_by_lambda.csv` | Inclui sensibilidade do MBSTOI à latência pura: oráculo só reforço −0,069 |

## 64/32 e mapa B(D, λ) de 07/12/2026 (`runs/validation-lowlat-64/`, `runs/diagnostic-004/`, pré-registrado)

| Afirmação | Suporte localizado | Limite/ação |
| --- | --- | --- |
| 64/32: D=96 (2,177 ms), L_delay 0,062; B em λ=1: AuxIVA −0,010 (6/18), máscara −0,014 (2/18) | `runs/validation-lowlat-64/contrastes.csv`, `ANALYSIS.md` | Overruns ativos ≤ 0,02 %; variante `keep` dispensada |
| Máscara em D=96 é positiva em 18/18 cenas e nas 3 díades a partir de λ=1,5 (+0,014), chegando a +0,033 em λ=4 | `runs/diagnostic-004/tables/summary_by_lambda.csv` | λ ≥ 1,5 excede a política de +10 dB |
| O λ mínimo para 18/18 com a máscara cai com a latência: ≈1,5 (2,18 ms), ≈3 (4,35 ms), nenhum (17,4 ms) | `tables/surface_B_D_lambda.csv`; `fig_central_B_latency_lambda` | 3 latências; MBSTOI único |
| A AuxIVA não se beneficia de λ em D=96 (máximo −0,008 em λ=1,5; −0,024 em λ=4) | `summary_by_lambda.csv`, `decomposition.csv` | L_gate/L_res = 0,41; L_est cresce com λ |
| Deriva de permutação da AuxIVA: 2 cenas da díade 3 (`p094-p095_-060`, `-120`) ficam ~3 s no falante errado após decisão confiante (10–20 dB) | `runs/validation-lowlat-64/records/*.json` (margens por janela) | Um rótulo fixo aos 2 s não corrige; requer salvaguarda causal |
| `endpoints.csv` (1566 linhas, D ∈ {0, 96, 192, 768}) para comparação com pipeline independente | `runs/diagnostic-004/endpoints.csv` | Sem interpretação |

## Correção da AuxIVA em 64/32 de 07/12/2026 (`runs/diagnostic-005/`, pré-registrado, exploratório)

| Afirmação | Suporte localizado | Limite/ação |
| --- | --- | --- |
| A salvaguarda causal (reavaliação por templates a cada 0,5 s, K = 2) não corrige a deriva de `p094-p095_-060/-120`: 0 discordâncias, janelas erradas 0,75 → 0,75 (H5 refutada) | `tables/identity_by_scene.csv`; `records/*.json` (`identity.safeguard.rechecks`) | O erro é invisível à regra de templates; o melhor custo de ajuste é alto (13–21 dB) no período errado (pós-hoc) |
| A salvaguarda corrige os erros iniciais de calibração curta (3 cenas em S1 e S05, troca aos 2,0–2,5 s) sem trocas espúrias | `identity_by_scene.csv` | 18 cenas |
| Calibração curta troca L_gate por L_est: L_gate 0,038 → 0,017, L_est 0,053 → 0,072 (1 s) → 0,084 (0,5 s) em λ = 1 | `tables/summary_config_lambda.csv` | H6 confirmada em sentido, não em proporção |
| AuxIVA continua negativa na média em D = 96 para todo λ; melhor configuração S1: −0,005 em λ = 1,5 (8/18 > 0), 9/18 em λ = 2 (H7 refutada) | `summary_config_lambda.csv`; `figures/fig_safeguard_D96` | Hiperparâmetros escolhidos nos mesmos dados |
| Errata: H1 de `diagnostic-003` em D = 768 foi satisfeita (médias crescem estritamente em λ ∈ [1, 4]); B > 0 é outra afirmação. "Isolamento" = atenuação plana de banda larga equivalente | `runs/diagnostic-003/ANALYSIS.md` e `runs/diagnostic-004/ANALYSIS.md`, seção Errata | Texto original mantido |
