@echo off
title Krishna - Offline AI Companion (Arjuna & Krishna)
set KRISHNA_ROOT=D:\Krishna
set OLLAMA_MODELS=D:\Krishna\models\ollama
set OLLAMA_HOST=127.0.0.1:11434
set HF_HOME=D:\Krishna\models\hf
set HUGGINGFACE_HUB_CACHE=D:\Krishna\models\hf\hub
set HF_HUB_DISABLE_XET=1
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
set npm_config_cache=D:\Krishna\cache\npm

echo [Krishna] Dang khoi dong ung dung Desktop 100%% Offline (RTX 3050 Vulkan + VieNeu-TTS + Faster-Whisper)...
cd /d D:\Krishna\desktop
call npm start
