# Setup-Offline-AI.ps1
# Kiem tra / tai bo sung model AI offline cho Krishna 100% trong o D:\Krishna
$ErrorActionPreference = "Stop"

$Root = "D:\Krishna"
$Downloads = "$Root\cache\downloads"
$LlamaDir = "$Root\tools\llama"
$GgufDir = "$Root\models\gguf"
$ModelFile = "$GgufDir\qwen2.5-3b-instruct-q4_k_m.gguf"

$env:HF_HOME = "$Root\models\hf"
$env:HUGGINGFACE_HUB_CACHE = "$Root\models\hf\hub"
$env:HF_HUB_DISABLE_XET = "1"
$env:PIP_CACHE_DIR = "$Root\cache\pip"

New-Item -ItemType Directory -Force -Path $Downloads, $LlamaDir, $GgufDir, "$Root\models\hf" | Out-Null

Write-Host "=== [1/3] Kiem tra llama.cpp Vulkan GPU runtime ===" -ForegroundColor Cyan
if (-not (Test-Path "$LlamaDir\llama-server.exe")) {
    $zip = "$Downloads\llama-b13084-bin-win-vulkan-x64.zip"
    & curl.exe -C - -L -f -o $zip "https://github.com/ggml-org/llama.cpp/releases/download/b13084/llama-b13084-bin-win-vulkan-x64.zip"
    Expand-Archive -Path $zip -DestinationPath $LlamaDir -Force
}
Write-Host "OK: $LlamaDir\llama-server.exe" -ForegroundColor Green

Write-Host "`n=== [2/3] Kiem tra model Qwen2.5-3B-Instruct GGUF ===" -ForegroundColor Cyan
if (-not (Test-Path $ModelFile)) {
    & curl.exe -C - -L -f -o $ModelFile "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf"
}
Write-Host "OK: $ModelFile" -ForegroundColor Green

Write-Host "`n=== [3/3] Kiem tra trong so giong noi Offline (Faster-Whisper + VieNeu-TTS) ===" -ForegroundColor Cyan
& "$Root\backend\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, r'D:\Krishna\backend'); from app.voice_stt import OfflineVietnameseSTT; from app.voice_tts import OfflineVietnameseTTS; OfflineVietnameseTTS().ensure_loaded(); OfflineVietnameseSTT().ensure_loaded(); print('VOICE_WEIGHTS_READY')"

Write-Host "`nHoan tat! Chay D:\Krishna\Start-Krishna.bat de mo Krishna." -ForegroundColor Green
