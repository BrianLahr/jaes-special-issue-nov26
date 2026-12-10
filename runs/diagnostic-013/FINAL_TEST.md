# diagnostic-013: teste final (EARS p102–p107), uma única vez

Escrito em 10/12/2026, antes de qualquer áudio do teste ser aberto. Nenhuma rede, nenhum separador e nenhum oráculo deste projeto foi escorado nesses locutores. Ressalva: os notebooks antigos (TCN v2, antes do pipeline atual) usaram cenas com p102–p107 (`docs/INVENTARIO_TCN_AUXIVA.md`). As redes do diagnostic-013 não treinaram nem foram escolhidas com eles (`tasnet_data.py` proíbe validação e teste no treino).

## Quando

Só depois de:

1. as seis redes terem `best.pt` dentro de 60 épocas;
2. a análise de dev (lote 1 + d00/d04/d10) estar fechada em `analyze_013.py`, com o commit registrado;
3. Brian decidir, por escrito, quais redes entram.

Depois disso nada muda em modelo, limiar ou análise por causa do teste. O resultado do teste é relatado como sair.

## O que roda

- **Cenas:** as três díades disjuntas do split `test` do manifesto v2 (seleção lexical, A < B, igual à da validação). São 3 díades × Δ ∈ {20°, 60°, 120°} × 2 lados = 18 cenas, com a mesma grade da validação.
- **Contrato:** `--n-fft 64` (o mesmo do `validation-lowlat-64` e do lote 1), política `drop`.
- **Desalinhamento:** δ ∈ {0°, 4°, 10°} com `render_mismatch.py`; δ = 0 reproduz as imagens congeladas.
- **Redes:** as listadas no unlock. O `infer` recusa qualquer outra.
- **Escore:** `evaluate_tasnet.py score --gains-db 20 10 --mbstoi numba`. Saem NET, ORACLE_D (no atraso de cada rede) e ORACLE0.
- **Análise:** `analyze_013.py` no commit registrado, sem mudança. As hipóteses H1–H3b são lidas como confirmação, com IC 95% por bootstrap de díade (3 díades → IC largo; relatar assim).

## A trava (`aar_pilot/final_test.py`)

Todos os estágios recusam o split `test` por padrão. Para abrir é preciso um arquivo de unlock:

```json
{
  "kind": "jaes final test unlock (diagnostic-013)",
  "analysis_commit": "<commit completo, 40 hex, da análise de dev fechada>",
  "nets": ["NET-RAW", "SMALL-RAW", "SMALL-RAW-JIT4", "SMALL-RAW-L16", "SMALL-REF-L16", "SMALL-REF-JIT4-L16"],
  "decided_by": "Brian",
  "date": "AAAA-MM-DD"
}
```

- Ele é commitado como `runs/diagnostic-013/FINAL_TEST_UNLOCK.json` antes da primeira execução.
- O SHA-256 dele entra no manifesto congelado. `render_mismatch`, `infer` e `score` só aceitam o teste com o mesmo arquivo.
- O `freeze` cria a pasta com `exist_ok=False`, então um segundo congelamento na mesma saída falha.

## Comandos (RTX-A, via SSH, depois dos treinos)

`$W` = checkout do repo, `$R` = `D:\brian\Python\jaes\brian-causal-aar-validation\final-test`, `$U` = `$W\runs\diagnostic-013\FINAL_TEST_UNLOCK.json`. `--parent`, `--ears`, `--sofa`, `--source-manifest` e `--geometry` são os mesmos do `validation-lowlat-64`.

1. Congelar e rodar a grade (CPU):
   - `run.py --stage freeze --n-fft 64 --final-test $U --output $R\frozen ...`
   - depois `--stage grid --manifest-sha256 <hash impresso>` com o mesmo `--final-test`.
2. Renders δ = 0, 4, 10: `render_mismatch.py --run $R\frozen --manifest-sha256 <hash> --offset {0,4,10} --final-test $U --output $R\render-d{00,04,10}`.
3. Para cada rede e cada render:
   - `evaluate_tasnet.py infer --checkpoint <rede>\best.pt --run $R\render-dXX --final-test $U --output ...`
   - `evaluate_tasnet.py score ... --final-test $U --gains-db 20 10 --mbstoi numba`.

O custo esperado é de minutos por rede e render (o mesmo do lote 1). A grade do passo 1 também roda MASK e AuxIVA. Só o MASK é relatado, e a AuxIVA fica fora, como no resto do artigo.
