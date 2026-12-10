@echo off
rem diagnostic-010 (amended 08/12/2026, see AMENDMENT.md): target-offset renders, NET-RAW (008)
rem robustness, then a 2x2 factorial of small nets {raw, blocking reference} x {target at 0 deg,
rem target jittered +-4 deg in training}, plus a five-null reference with jitter (amendment 2);
rem each net trains until 10 epochs in a row add < 0.1 dB of validation SNR, or %HOURS% h.
rem MBSTOI: vectorised implementation (--mbstoi fast; agrees with pyclarity to < 1e-15).
rem Run once:  call D:\brian\Python\jaes\brian-causal-aar-validation\train-010.cmd [hour cap per net, default 15]
set W=D:\brian\Python\jaes\brian-causal-aar-validation\2218fd08d6008beeee50dbf432b89ece36d2b52d
set R=D:\brian\Python\jaes\brian-causal-aar-validation
set TPY=D:\brian\Python\.venv\Scripts\python.exe
set MPY=D:\brian\Python\jaes\mbstoi-venv\Scripts\python.exe
set PAR=D:\brian\Python\jaes\tiresias_aar_benchmark
set M64=9ebb9c6bcbf0c8e1829755e1a44cc39e6c955c4b83c658867890a5ab158aa4f4
set SOFA=F:\MMHR-HRIR\KEMAR_s.sofa
set DATA=--ears F:\EARS --sofa %SOFA% --scenes-manifest D:\brian\Python\jaes\runs\ears-scenes-v2\scenes.json --validation-run-manifest %R%\validation-lowlat-64\manifest.json
set Q=D:\brian\Python\GpuQueue\.venv\Scripts\python.exe D:\brian\Python\GpuQueue\gpuqueue.py submit
set O=%R%\diagnostic-010
set RAW008=%R%\diagnostic-008\raw\best.pt
set SCORE=--parent %PAR% --workers 16 --mbstoi fast
set HOURS=%1
if "%HOURS%"=="" set HOURS=15
set STOP=--max-hours %HOURS% --patience 10 --min-delta-db 0.1
if not exist %W%\aar_pilot\fast_mbstoi.py (echo code folder %W% missing - nothing submitted & exit /b 1)
if not exist %RAW008% (echo %RAW008% missing - nothing submitted & exit /b 1)
if exist %O% (echo %O% EXISTS - nothing submitted & exit /b 1)
mkdir %O%
cd /d D:\brian\Python\GpuQueue

rem 1. renders: target 0 (control), 4 and 10 deg towards the interferer
for %%D in (00 04 10) do %Q% --name brian-jaes-010-render-d%%D --python %TPY% --cwd %W% %W%\aar_pilot\render_mismatch.py --run %R%\validation-lowlat-64 --manifest-sha256 %M64% --ears F:\EARS --sofa %SOFA% --offset %%D --output %O%\render-d%%D

rem 2. NET-RAW (008) on the renders: early result even if training fails
for %%D in (00 04 10) do (
  %Q% --name brian-jaes-010-infer-raw008-d%%D --python %TPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py infer --checkpoint %RAW008% --run %O%\render-d%%D --output %O%\raw008-d%%D-inference
  %Q% --name brian-jaes-010-score-raw008-d%%D --python %MPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py score --inference %O%\raw008-d%%D-inference %SCORE% --output %O%\raw008-d%%D-scores
)

rem 3. training, in sequence: the pre-registered pair first, then the jittered pair
%Q% --name brian-jaes-010-train-small-raw --python %TPY% --cwd %W% %W%\aar_pilot\train_tasnet.py --variant small-raw %DATA% --output %O%\small-raw %STOP%
%Q% --name brian-jaes-010-train-small-ref --python %TPY% --cwd %W% %W%\aar_pilot\train_tasnet.py --variant small-ref %DATA% --output %O%\small-ref %STOP%
%Q% --name brian-jaes-010-train-small-raw-jit4 --python %TPY% --cwd %W% %W%\aar_pilot\train_tasnet.py --variant small-raw --target-jitter-deg 4 %DATA% --output %O%\small-raw-jit4 %STOP%
%Q% --name brian-jaes-010-train-small-ref-jit4 --python %TPY% --cwd %W% %W%\aar_pilot\train_tasnet.py --variant small-ref --target-jitter-deg 4 %DATA% --output %O%\small-ref-jit4 %STOP%
%Q% --name brian-jaes-010-train-small-refmulti-jit4 --python %TPY% --cwd %W% %W%\aar_pilot\train_tasnet.py --variant small-refmulti --target-jitter-deg 4 %DATA% --output %O%\small-refmulti-jit4 %STOP%

rem 4. the five new nets: frozen run, then the three renders
for %%V in (small-raw small-ref small-raw-jit4 small-ref-jit4 small-refmulti-jit4) do (
  %Q% --name brian-jaes-010-infer-%%V --python %TPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py infer --checkpoint %O%\%%V\best.pt --run %R%\validation-lowlat-64 --manifest-sha256 %M64% --output %O%\%%V-inference
  %Q% --name brian-jaes-010-score-%%V --python %MPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py score --inference %O%\%%V-inference %SCORE% --output %O%\%%V-scores
  for %%D in (00 04 10) do (
    %Q% --name brian-jaes-010-infer-%%V-d%%D --python %TPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py infer --checkpoint %O%\%%V\best.pt --run %O%\render-d%%D --output %O%\%%V-d%%D-inference
    %Q% --name brian-jaes-010-score-%%V-d%%D --python %MPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py score --inference %O%\%%V-d%%D-inference %SCORE% --output %O%\%%V-d%%D-scores
  )
)
echo Submitted diagnostic-010 (amended): 3 renders, NET-RAW robustness, 5 trainings (plateau stop, %HOURS% h cap each), evaluation of all five.
