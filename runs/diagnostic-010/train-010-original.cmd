@echo off
rem diagnostic-010: target-offset renders, NET-RAW (008) robustness, then train NET-SMALL-RAW and
rem NET-SMALL-REF (<= 3 h each) and evaluate both on the frozen run and on the three renders.
rem Pre-registration: runs/diagnostic-010/PREREGISTRATION.md (code commit e7f1e8f).
rem Run once:  call D:\brian\Python\jaes\brian-causal-aar-validation\train-010.cmd
set W=D:\brian\Python\jaes\brian-causal-aar-validation\e7f1e8ff2f204d1f0752734e5f8d0e7263221092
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
set HOURS=%1
if "%HOURS%"=="" set HOURS=3
if not exist %W%\aar_pilot\render_mismatch.py (echo code folder %W% missing - nothing submitted & exit /b 1)
if not exist %RAW008% (echo %RAW008% missing - nothing submitted & exit /b 1)
if exist %O% (echo %O% EXISTS - nothing submitted & exit /b 1)
mkdir %O%
cd /d D:\brian\Python\GpuQueue

rem 1. renders: target 0 (control), 4 and 10 deg towards the interferer
for %%D in (00 04 10) do %Q% --name brian-jaes-010-render-d%%D --python %TPY% --cwd %W% %W%\aar_pilot\render_mismatch.py --run %R%\validation-lowlat-64 --manifest-sha256 %M64% --ears F:\EARS --sofa %SOFA% --offset %%D --output %O%\render-d%%D

rem 2. NET-RAW (008) on the renders: early result even if training fails
for %%D in (00 04 10) do (
  %Q% --name brian-jaes-010-infer-raw008-d%%D --python %TPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py infer --checkpoint %RAW008% --run %O%\render-d%%D --output %O%\raw008-d%%D-inference
  %Q% --name brian-jaes-010-score-raw008-d%%D --python %MPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py score --inference %O%\raw008-d%%D-inference --parent %PAR% --output %O%\raw008-d%%D-scores
)

rem 3. training, in sequence
for %%V in (small-raw small-ref) do %Q% --name brian-jaes-010-train-%%V --python %TPY% --cwd %W% %W%\aar_pilot\train_tasnet.py --variant %%V %DATA% --output %O%\%%V --max-hours %HOURS%

rem 4. new nets: frozen run, then the three renders
for %%V in (small-raw small-ref) do (
  %Q% --name brian-jaes-010-infer-%%V --python %TPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py infer --checkpoint %O%\%%V\best.pt --run %R%\validation-lowlat-64 --manifest-sha256 %M64% --output %O%\%%V-inference
  %Q% --name brian-jaes-010-score-%%V --python %MPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py score --inference %O%\%%V-inference --parent %PAR% --output %O%\%%V-scores
  for %%D in (00 04 10) do (
    %Q% --name brian-jaes-010-infer-%%V-d%%D --python %TPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py infer --checkpoint %O%\%%V\best.pt --run %O%\render-d%%D --output %O%\%%V-d%%D-inference
    %Q% --name brian-jaes-010-score-%%V-d%%D --python %MPY% --cwd %W% %W%\aar_pilot\evaluate_tasnet.py score --inference %O%\%%V-d%%D-inference --parent %PAR% --output %O%\%%V-d%%D-scores
  )
)
echo Submitted diagnostic-010: 3 renders, NET-RAW robustness, 2 trainings (%HOURS% h cap each), evaluation of both.
