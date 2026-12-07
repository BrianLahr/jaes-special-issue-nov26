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
