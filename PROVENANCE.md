# Proveniência

- Origem: `BrianLahr/mestrado-eesc`, branch `research/cec2-pilot-audit-2026-11-24`, commit `17777fcf5ecb09195b527b745558482a07820f02`.
- `cec2_benchmark/**` corresponde a `jaes_causal_separation/**` do commit de origem, preservado como snapshot, exceto o nome da pasta.
- `notebooks/**` corresponde aos notebooks de mesmo nome sob `notebooks/**` do commit de origem. O índice no README distingue experimentos, não demonstra execução.
- Checkpoint `notebooks/ears_kemar_tcn_causal_best.pt` **não foi copiado**: no Git, esse caminho é um pointer LFS de 132 bytes, enquanto o arquivo materializado no PC do pesquisador tem aproximadamente 2,61 MB. Para reproduzir, clone o repo de origem no commit citado e execute `git lfs pull`. Antes de transportar o modelo para este repo, validar integridade, procedência de treinamento, condições de uso e espaço LFS.
- `KEMAR_s.sofa` (MMHR-HRIR), EARS e CEC2 ficam nos discos do pesquisador, fora do controle de versão. Não embutir áudios, SOFA, resultados brutos ou cache em commits.
- O [HeadTrack do portfolio](https://github.com/BrianLahr/my-portfolio/tree/main/headtrack) integra checkpoint, HRIR, áudio pré-gravado e orientação do telefone. Está fora deste snapshot por ser outra aplicação e possuir histórico/implantação próprios. Integração futura requer benchmark de latência e qualidade separado.

Para migração com história por caminho, usar `git filter-repo` ou `git subtree split` com verificação de LFS em vez de afirmar que esta cópia preserva `git blame`. Esta consolidação registra explicitamente o commit original e mantém arquivos de fonte, mas um novo repositório iniciado com um commit de importação terá história local nova.

## Execução causal de 07/12/2026

- Branch local `exp/jaes-causal-aar-validation`; inferência em `8541b93` (`8541b9323ef9fbfe58e5920ff59439d1ebdda5ef`), a partir de `main@f1433eb` e do contrato `tiresias_aar_benchmark@0cdbfaf` (submódulo `6bb2034`).
- Motores recuperados por SCP de `D:\brian\Python\jaes\tiresias_aar_benchmark\scripts\` na RTX, sem alterar o checkout colaborativo. `jaes_causal_separators.py` mantém SHA-256 `53FE89D1…F0878`, igual ao `implementation_sha256` do `result.json`; `jaes_separator_preflight.py` mantém `39553DD9…538F`; `jaes_render_validation.py` mantém `5DBA97CA…1E72`.
- Entradas: `ears-scenes-v2/scenes.json` (`973ba322…97d`), `kemar-geometry-v2/protocol.json` (`233f0155…4b84`), tabela de geometria (`5F2E5CE6…C7C4`), `KEMAR_s.sofa` (`aa9cf943…6cd`).
- Manifestos: `validation-001` = `642fb55b…612A` (captura de estimativas); `validation-002` = `a03c5785…98c3` (composição causal principal). Nenhum áudio ou dado de entrada foi commitado; hashes em `runs/validation-002/audio_sha256.json`.
- Jobs GpuQueue #25 (célula), #26 (grade), #28 (retiming); #27 preservado como falha de checagem de proveniência. Metadados em `runs/validation-002/logs/jobs.json`.
- Revisões posteriores usam bundle Git verificado + SCP e worktree destacado por SHA na RTX; o checkout colaborativo e o ponteiro de submódulo não são modificados.


## Extensão diagnóstica de 07/12/2026

- Código: `aar_pilot/diagnostics.py`, `aar_pilot/diagnose.py`, `aar_pilot/complementary.py`, `aar_pilot/summarize_diagnostics.py`, `aar_pilot/plot_diagnostics.py`, testes em `tests/test_diagnostics.py`. Revisões `6141520` (primeira submissão, job #29 falhou na importação antes de calcular) e `dee923f` (job #30, sucesso).
- Sincronização RTX por bundle Git verificado + SCP e worktree destacado por SHA; o checkout colaborativo `tiresias_aar_benchmark@0cdbfaf` e o ponteiro de submódulo não foram modificados.
- Job GpuQueue **#30** (`brian-jaes-causal-diag2`): 15:46:00 → 15:55:42 UTC, **580,5 s**, 130 chamadas MBSTOI (média 4,45 s, p95 4,61 s), exit 0. A varredura não foi estendida às 18 cenas (extrapolação 441 s vs margem 319 s).
- Métrica oficial inalterada: `clarity.evaluator.mbstoi` 0.9.0 (`mbstoi.py` `b78439d9…a9fe`, `mbstoi_utils.py` `de19b280…6b644`). Paridade exata (erro 0) em cinco condições na cena `p090-p091_+060`.
- Saídas em `runs/diagnostic-001/` (JSON/CSV/figuras); áudio, EARS, KEMAR e SOFA permanecem fora do Git, na RTX, com hashes em `runs/validation-002/audio_sha256.json`.


## Extensão ganho × atraso de 07/12/2026

- Código: `aar_pilot/diagnose_gain.py`, `aar_pilot/plot_gain_delay.py`, helpers em `aar_pilot/diagnostics.py` (`compose_scaled`, `levels`, `best_energy_lag`), testes em `tests/test_diagnostics.py`. Revisão `3bf1551`.
- Job GpuQueue **#31** (`brian-jaes-gain-delay`): 17:33:45 → 17:46:41 UTC, **774,7 s**, 180 chamadas MBSTOI (média 4,293 s, p95 4,433 s), exit 0. Teto de 1150 s. Reuso de 36 pontos `λ=1` de `diagnostic-001`.
- Sincronização RTX por bundle Git verificado + SCP e worktree destacado por SHA (`3bf1551`); o checkout colaborativo `tiresias_aar_benchmark@0cdbfaf` não foi alterado.
- Métrica oficial inalterada: `clarity.evaluator.mbstoi` 0.9.0. Nenhum separador reexecutado; nenhum áudio commitado.
- Saídas em `runs/diagnostic-002/` (JSON/CSV/figuras); áudio e dados permanecem na RTX.

## Piloto de baixa latência 128/64 de 07/12/2026

- Código `3c00e54` (FFT/hop parametrizados, constantes reescaladas no tempo, templates de HRTF por DTFT amostrada), testes com paridade oficial aprovados. Worktree por SHA na RTX via bundle Git verificado (SHA256) relativo a `3bf1551`.
- Jobs GpuQueue **#32** (célula, 65,7 s) e **#33** (grade, 754,6 s), exit 0. Manifesto `de3d7abc…7fee`. Metadados em `runs/validation-lowlat-128/logs/jobs.json`.
- Saídas em `runs/validation-lowlat-128/` (records, tabelas, figuras); `timeline.json` (~2 MB cada) e WAVs permanecem na RTX.

## λ × separadores reais (diagnostic-003) de 07/12/2026

- Pré-registro commitado antes dos escores (`4663ca1`). Código `aar_pilot/diagnose_lambda_real.py` e testes `tests/test_lambda_real.py` (`0f046aa`); relatório `aar_pilot/report_lambda_real.py`.
- Jobs GpuQueue **#34** (D=192, 600 chamadas, 351 s) e **#37** (D=768, 486 chamadas, 289 s), exit 0, 12 processos de CPU. **#35/#36** falharam por erro de caminho na submissão (`--diag001`), sem gerar saída.
- Métrica oficial inalterada (`clarity.evaluator.mbstoi`, pyclarity no `mbstoi-venv`). Nenhum separador reexecutado e nenhum áudio commitado. As entradas foram verificadas por SHA256 contra os records.

## 64/32 e λ em D=96 (diagnostic-004) de 07/12/2026

- Pré-registro `30404be`, publicado no GitHub antes dos escores. Código `5cd4de9` (permite `--delay 96` com hash de manifesto explícito); relatórios `aar_pilot/report_lambda_real.py --delays` e `aar_pilot/report_lambda_latency.py`.
- Jobs GpuQueue **#38** (célula 64/32, 56 s), **#40** (grade, 465 s) e **#41** (λ em D=96, 600 chamadas, 345 s), todos exit 0. **#39** falhou na hora (argumentos truncados no script de submissão), sem saída. Manifesto `9ebb9c6b…aa4f4`.
- Na primeira preparação, um erro de escape criou um worktree chamado literalmente `..$SHA` no clone de bundles da RTX. Ele foi removido e recriado por SHA antes de qualquer execução.
- C1 72/72 bit a bit; C2 ΔQ=0; ORACLE0 de D=96 idêntico ao de D=192 (108/108). Nenhum áudio nem timeline commitados.

## Correção da AuxIVA (diagnostic-005) de 07/12/2026

- Pré-registro `dbcb2c2`, publicado no GitHub antes dos escores. Código `912d6d5` (salvaguarda de identidade e calibração em `aar_pilot/separator.py`; flags `--identity-recheck-seconds` e `--calibration-seconds` em `run.py`, congeladas no manifesto; `--lambdas` em `diagnose_lambda_real.py`). Padrão bit-idêntico ao separador de `cd91491` (teste em 512/128/64); 63 testes aprovados. Relatório `aar_pilot/report_safeguard.py`.
- Worktree por SHA na RTX via bundle verificado (SHA256 `30522e3b…199b`) relativo a `5cd4de9`.
- Jobs GpuQueue: células **#46–49**, grades **#50–53** e λ em D=96 **#54–57**, todos exit 0 (λ: 504 chamadas de MBSTOI cada, 244–270 s). **#42–45** falharam na hora (faltava `--timeout` no script de submissão) e não criaram saída. Manifestos: S2 `c4f28240…441a`, S1 `8070d5a8…88b9`, S05 `d9c1f5ab…262`, C05 `162aeba7…23b`.
- C1 72/72 por configuração; ORACLE0/ORACLE_D/UNPROC idênticos a `diagnostic-004`. 128/64 não executado (orçamento). Nenhum áudio nem timeline commitados.
- Errata adicionada ao fim de `runs/diagnostic-003/ANALYSIS.md` e `runs/diagnostic-004/ANALYSIS.md`, sem alterar o texto original.
