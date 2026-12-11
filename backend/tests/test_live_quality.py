import asyncio
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import GGUF_MODELS_DIR, LLAMA_SERVER_BIN
from app.llm import check_llama_server_health, stream_chat_reply
from app.personas import build_system_prompt
from app.web_search import safe_web_lookup


async def run():
    m = GGUF_MODELS_DIR / "Qwen2.5-7B-Instruct-Q4_K_M.gguf"
    proc = None
    if not await check_llama_server_health():
        proc = subprocess.Popen(
            [
                str(LLAMA_SERVER_BIN),
                "-m", str(m),
                "--host", "127.0.0.1",
                "--port", "11435",
                "--device", "Vulkan1",
                "-ngl", "20",
                "-c", "4096",
                "--alias", m.name,
            ],
            cwd=str(LLAMA_SERVER_BIN.parent),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(50):
            if await check_llama_server_health():
                break
            await asyncio.sleep(0.5)

    try:
        cases = [
            ("Javokhir Sindarov", "Giới thiệu cho tôi về Javokhir Sindarov đi", True),
            ("Hanoi Weather", "Cập nhật thời tiết Hanoi trong tuần này cho tôi nhé", True),
            ("Gen-Z Slang Banter", "Hôm nay đánh con boss khó quá mãi không qua, mà đồng đội còn phá game nữa chứ!", False),
        ]
        for label, q, use_web in cases:
            w = await safe_web_lookup(q, "Arjuna") if use_web else None
            sources = w["sources"] if w else None
            print(f"\n=== {label} | web_sources={sources} ===")
            if w:
                print(f"[RAW_WEB_CTX]: {str(w['context'])[:260]}...")
            sp = build_system_prompt(
                "cheerful",
                "Arjuna",
                "bạn",
                "tôi",
                "",
                web_context=str(w["context"]) if w else None,
            )
            t0 = time.time()
            full = ""
            em = "neutral"
            async for ev in stream_chat_reply(m.name, sp, [], q):
                if ev["type"] == "emotion":
                    em = ev["emotion"]
                elif ev["type"] == "done":
                    full = ev["full_text"]
                    em = ev["emotion"]
            print(f"[{time.time()-t0:.2f}s | emotion={em}]\n{full}")
            assert len(full) > 20
            assert "Maintaining" not in full
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


if __name__ == "__main__":
    asyncio.run(run())
