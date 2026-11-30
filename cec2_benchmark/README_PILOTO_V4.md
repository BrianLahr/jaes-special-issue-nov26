# Piloto CEC2 — correção V4

## Diagnóstico do piloto anterior

O caminho CEC2 e a descoberta de cenas funcionaram. Três das cinco cenas selecionadas não tinham dois segundos completos **depois** de uma calibração fixa até 3,30 s (mais delay WOLA e margem). Isso falhava na função de pontuação, e não na execução dos filtros. As outras duas cenas produziram medições, mas n=2 é insuficiente para afirmar superioridade estatística.

## Correção

`--min-score-s 1.0` por padrão (mínimo permitido: 0,5 s), sem mudar as janelas de calibração. O CSV agora explicita `score_duration_s` e `min_required_score_s`. A validação de calibração usa referências **somente depois da inferência**. Os exemplos de áudio são escolhidos como os primeiros N casos processáveis na ordem pseudoaleatória predefinida, em vez de simplesmente os N primeiros IDs (que podem falhar antes de gerar áudio).

Execute no PowerShell a partir de `jaes_causal_separation`:

```powershell
python -m pytest -q
python -m jaes_sep.benchmark `
  --cec2-root "F:\Brian\Datasets\CEC2" `
  --out outputs_jaes_benchmark\pilot_v4 `
  --n-scenes 5 `
  --seed 2026 `
  --channels 2,6 `
  --seconds 0 `
  --min-score-s 1.0 `
  --audio-scenes 2 `
  --bootstrap 500
```

Acompanhe `score_duration_s`, `calibration_audit_pass`, `mix_nrmse`, `rtf_active`, `p99_active_ms`, `max_active_ms` e `overrun_active_pct` em `summary.csv`. Um RTF baixo não comprova cumprimento do deadline de 2,90 ms por bloco, nem de 11,61 ms de latência algorítmica nesta implementação.

Se uma cena continuar falhando por duração, registre o erro em `failed.json`; **não diminua arbitrariamente a duração mínima ou desloque a calibração usando a referência limpa**. Cenas curtas podem ter STOI/ESTOI menos estáveis; mantenha a distribuição de duração e faça análise de sensibilidade (por exemplo, `--min-score-s 1.5`).

## Consequências para o JAES

- O piloto original tinha apenas **duas cenas distintas** válidas (quatro condições 2/6 mics). Mesmo com bootstrap não permite inferir superioridade geral.
- Os valores apresentados (+1,18 a +1,76 dB de SI-SDR improvement para MWF nas cenas processadas) são modestos e não estabelecem benefício perceptual.
- `calibration_audit_pass=True` significa que os testes post-hoc de prefixo e atividade foram satisfeitos; não elimina viés por cena nem garante que um dispositivo desconhecendo o alvo conseguiria detectar o intervalo.
- O segundo objeto é `mistura - alvo_estimado`: não é um separador independente de B.
- RTF offline é medido por algoritmo, exclui avaliação/IO, e o custo de formação inicial dos filtros é reportado à parte. Por ora não há garantia de execução hard real-time.
- Para resultado estatístico: use muitas cenas pareadas, IC95% por cena e, quando os metadados permitirem, por sala, mantendo `failed.json` e auditando cenas inválidas.

## Verificação efetuada nesta revisão

17 testes automatizados passaram. Um teste sintético de 4,9 s, a 8 kHz, com FFT 128 e hop 32, executou DS/MVDR/MWF e exportou CSV/figuras/WAVs; a janela avaliada foi de 1,534 s. **Não se executou o CEC2 real da unidade F:**.
