# Registro de evidências e incertezas

| Afirmação | Suporte localizado | Limite/ação |
| --- | --- | --- |
| Existe um pacote de benchmark causal DS/MVDR/MWF | `cec2_benchmark/jaes_sep/` e testes; docs V2/V4 | Testar no ambiente com dependências e CEC2; não equiparar replay a hard real-time |
| Piloto V4 CEC2 teve duas cenas distintas válidas | `cec2_benchmark/README_PILOTO_V4.md` | Relatório antigo, sem CSV bruto neste repo; repetir em coorte fixa |
| Piloto AuxIVA em quatro cenas teve mediana ΔSI-SDR ~20,44 dB | Observação de pesquisa comunicada pelo pesquisador; notebook `EARS_KEMAR_ICA_AuxIVA_comparacao.ipynb` | CSVs, seeds, áudios, checkpoint e hashes faltam; não usar como resultado final |
| Diagnóstico TCN em vozes do João ±30° foi positivo | Saída de autodiagnóstico relatada na sessão; código do HeadTrack no portfolio | Curto, geometria de treino, sem IC nem teste independente; repetir e arquivar manifesto |
| Demonstração HeadTrack teve interrupções temporais | Captura relatada: DSP p95 6,29/5,80 ms, 377 underflows acumulados, dispositivo 203,2 ms | Instrumentar contínuo, modo 2 hops, loopback; não interpretar a latência reportada pela placa como medição eletroacústica completa |

Os notebooks importados contêm zero células de saída salvas; indicadores acima não são extraídos de resultados arquivados aqui. Adicionar apenas evidência com configuração, IDs, hashes, referência, falhas, plataforma e script de geração.
