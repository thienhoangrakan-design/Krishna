import json
import re
from typing import AsyncGenerator, Dict, List, Optional, Tuple

import httpx

from .config import GGUF_MODELS_DIR, LLAMA_BASE_URL, OLLAMA_BASE_URL
from .personas import VALID_EMOTIONS

EMOTION_TAG_RE = re.compile(r"^\s*\[([a-zA-Z_]+)\]\s*")
ANY_BRACKET_TAG_RE = re.compile(r"\[[A-Za-z0-9_\s-]{2,24}\]")
MARKDOWN_NOISE_RE = re.compile(r"[*_`#]+")
SENTENCE_END_RE = re.compile(r"(?<=[.!?…~])\s+|(?<=\n)")


def clean_spoken_text(text: str) -> str:
    """Strip markdown artifacts and stray bracket tags so TTS speaks naturally."""
    cleaned = ANY_BRACKET_TAG_RE.sub("", text)
    cleaned = MARKDOWN_NOISE_RE.sub("", cleaned)
    cleaned = re.sub(r"^\s*[-•]\s+", "", cleaned, flags=re.MULTILINE)
    return cleaned


def parse_leading_emotion(buffer: str) -> Tuple[str, str]:
    """Extract leading [emotion] tag if present."""
    match = EMOTION_TAG_RE.match(buffer)
    if match:
        tag = match.group(1).lower()
        remainder = buffer[match.end() :]
        if tag in VALID_EMOTIONS:
            return tag, remainder
        return "neutral", remainder
    return "neutral", buffer


async def check_llama_server_health() -> bool:
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(f"{LLAMA_BASE_URL}/health")
            if resp.status_code == 200:
                return True
            resp2 = await client.get(f"{LLAMA_BASE_URL}/v1/models")
            return resp2.status_code == 200
    except Exception:
        return False


async def check_ollama_health() -> bool:
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            return resp.status_code == 200
    except Exception:
        return False


async def check_any_llm_health() -> Tuple[bool, str]:
    """Return (is_online, active_engine_name)."""
    if await check_llama_server_health():
        return True, "llama.cpp-vulkan"
    if await check_ollama_health():
        return True, "ollama"
    return False, "offline"


async def list_local_models() -> List[str]:
    models: List[str] = []
    if GGUF_MODELS_DIR.exists():
        for p in sorted(GGUF_MODELS_DIR.glob("*.gguf")):
            models.append(p.name)

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                for m in resp.json().get("models", []):
                    name = m.get("name", "")
                    if name and name not in models:
                        models.append(name)
    except Exception:
        pass
    return models


# Backwards-compatible alias
list_ollama_models = list_local_models


async def generate_json_once(prompt: str, model: str, max_tokens: int = 180) -> Optional[str]:
    """Single-shot JSON generation for lightweight background memory extraction."""
    if await check_llama_server_health():
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    f"{LLAMA_BASE_URL}/v1/chat/completions",
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "max_tokens": max_tokens,
                        "response_format": {"type": "json_object"},
                    },
                )
                if resp.status_code == 200:
                    return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            return None

    if await check_ollama_health():
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    f"{OLLAMA_BASE_URL}/api/generate",
                    json={
                        "model": model,
                        "prompt": prompt,
                        "format": "json",
                        "stream": False,
                        "options": {"temperature": 0.1, "num_predict": max_tokens},
                    },
                )
                if resp.status_code == 200:
                    return resp.json().get("response", "").strip()
        except Exception:
            return None
    return None


async def _raw_token_stream(
    model: str,
    messages: List[Dict[str, str]],
) -> AsyncGenerator[str, None]:
    """Stream raw text deltas from llama-server (OpenAI SSE) or Ollama (/api/chat)."""
    use_llama = await check_llama_server_health()
    if use_llama:
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "temperature": 0.72,
            "top_p": 0.9,
            "repeat_penalty": 1.04,
            "max_tokens": 600,
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", f"{LLAMA_BASE_URL}/v1/chat/completions", json=payload) as resp:
                if resp.status_code != 200:
                    body = await resp.aread()
                    raise RuntimeError(f"llama-server trả lỗi {resp.status_code}: {body.decode('utf-8', 'ignore')}")
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta", {}).get("content", "")
                        if delta:
                            yield delta
        return

    # Fallback to Ollama if running
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": {
            "temperature": 0.72,
            "top_p": 0.9,
            "repeat_penalty": 1.04,
            "num_predict": 600,
        },
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream("POST", f"{OLLAMA_BASE_URL}/api/chat", json=payload) as resp:
            if resp.status_code != 200:
                body = await resp.aread()
                raise RuntimeError(f"Ollama trả lỗi {resp.status_code}: {body.decode('utf-8', 'ignore')}")
            async for line in resp.aiter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                token = chunk.get("message", {}).get("content", "")
                if token:
                    yield token
                if chunk.get("done"):
                    break


async def stream_chat_reply(
    model: str,
    system_prompt: str,
    history: List[Dict[str, str]],
    user_message: str,
) -> AsyncGenerator[Dict[str, str], None]:
    """
    Streams events from local LLM (llama.cpp Vulkan or Ollama):
      - {"type": "emotion", "emotion": "..."}
      - {"type": "text_delta", "delta": "..."}
      - {"type": "sentence", "sentence": "..."}
      - {"type": "done", "full_text": "...", "emotion": "..."}
    """
    messages = [{"role": "system", "content": system_prompt}]
    for h in history:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": user_message})

    emotion_resolved = False
    resolved_emotion = "neutral"
    tag_buffer = ""
    bracket_buffer = ""
    sentence_buffer = ""
    full_reply_parts: List[str] = []

    async for token in _raw_token_stream(model=model, messages=messages):
        if not emotion_resolved:
            tag_buffer += token
            if "]" in tag_buffer or len(tag_buffer) >= 18 or "\n" in tag_buffer:
                resolved_emotion, clean_rem = parse_leading_emotion(tag_buffer)
                emotion_resolved = True
                yield {"type": "emotion", "emotion": resolved_emotion}
                clean_rem = clean_spoken_text(clean_rem)
                if clean_rem:
                    full_reply_parts.append(clean_rem)
                    sentence_buffer += clean_rem
                    yield {"type": "text_delta", "delta": clean_rem}
        else:
            # Buffer stray mid-sentence [tag] across token boundaries so they never leak to UI or TTS
            if bracket_buffer or "[" in token:
                bracket_buffer += token
                if "]" in bracket_buffer:
                    clean_tok = clean_spoken_text(bracket_buffer)
                    bracket_buffer = ""
                elif len(bracket_buffer) > 28 or "\n" in bracket_buffer:
                    clean_tok = clean_spoken_text(bracket_buffer)
                    bracket_buffer = ""
                else:
                    clean_tok = ""
            else:
                clean_tok = clean_spoken_text(token)

            if clean_tok:
                full_reply_parts.append(clean_tok)
                sentence_buffer += clean_tok
                yield {"type": "text_delta", "delta": clean_tok}

        # Emit complete sentences for low-latency streaming TTS
        if emotion_resolved and len(sentence_buffer) >= 18:
            parts = SENTENCE_END_RE.split(sentence_buffer)
            if len(parts) > 1:
                for complete_s in parts[:-1]:
                    s_clean = clean_spoken_text(complete_s).strip()
                    if s_clean:
                        yield {"type": "sentence", "sentence": s_clean}
                sentence_buffer = parts[-1]

    if bracket_buffer:
        clean_tok = clean_spoken_text(bracket_buffer)
        if clean_tok:
            full_reply_parts.append(clean_tok)
            sentence_buffer += clean_tok
            yield {"type": "text_delta", "delta": clean_tok}

    if not emotion_resolved and tag_buffer:
        resolved_emotion, clean_rem = parse_leading_emotion(tag_buffer)
        yield {"type": "emotion", "emotion": resolved_emotion}
        clean_rem = clean_spoken_text(clean_rem)
        if clean_rem:
            full_reply_parts.append(clean_rem)
            sentence_buffer += clean_rem
            yield {"type": "text_delta", "delta": clean_rem}

    tail = clean_spoken_text(sentence_buffer).strip()
    if tail:
        yield {"type": "sentence", "sentence": tail}

    yield {
        "type": "done",
        "full_text": clean_spoken_text("".join(full_reply_parts)).strip(),
        "emotion": resolved_emotion,
    }
