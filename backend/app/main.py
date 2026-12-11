import asyncio
import hmac
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .config import (
    AUTH_TOKEN,
    GGUF_MODELS_DIR,
    MAX_VRM_UPLOAD_BYTES,
    VRM_DIR,
)
from .llm import check_any_llm_health, list_local_models, stream_chat_reply
from .memory import MemoryStore
from .personas import (
    PERSONAS,
    SUPPORTED_LANGUAGES,
    build_game_commentary_user_prompt,
    build_idle_nudge_prompt,
    build_system_prompt,
)
from .safety import SafetyGuardEngine
from .screen_context import ScreenActivityTracker
from .setup_downloader import ModelSetupManager
from .voice_stt import OfflineVietnameseSTT, get_ffmpeg_binary
from .voice_tts import OfflineVietnameseTTS
from .web_search import safe_web_lookup

memory = MemoryStore()
safety = SafetyGuardEngine()
stt_engine = OfflineVietnameseSTT()
tts_engine = OfflineVietnameseTTS()
screen_tracker = ScreenActivityTracker()
setup_manager = ModelSetupManager()

SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}\.(vrm|glb)$", re.IGNORECASE)
MAX_DOC_UPLOAD_BYTES = 10 * 1024 * 1024


def _verify_token_value(token: Optional[str]) -> bool:
    if not token:
        return False
    return hmac.compare_digest(token, AUTH_TOKEN)


async def require_auth(x_krishna_token: Optional[str] = Header(default=None)) -> None:
    if not _verify_token_value(x_krishna_token):
        raise HTTPException(status_code=401, detail="Unauthorized: invalid Krishna session token")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    VRM_DIR.mkdir(parents=True, exist_ok=True)
    await memory.init()
    settings = await memory.get_settings()

    vrm_files = sorted(
        p.name for p in VRM_DIR.iterdir() if p.is_file() and p.suffix.lower() in (".vrm", ".glb")
    )
    if vrm_files and (not settings.get("active_vrm") or settings["active_vrm"] not in vrm_files):
        await memory.set_setting("active_vrm", vrm_files[0])

    voice_files = tts_engine.list_voice_samples()
    if voice_files and (not settings.get("active_voice_ref") or settings["active_voice_ref"] not in voice_files):
        await memory.set_setting("active_voice_ref", voice_files[0])

    available_models = await list_local_models()
    if available_models:
        # Prefer 7B model automatically once downloaded if current model isn't available or still on 3B default
        preferred_7b = next((m for m in available_models if "7b" in m.lower()), None)
        cur = settings.get("llm_model")
        if cur not in available_models:
            await memory.set_setting("llm_model", preferred_7b or available_models[0])

    updated = await memory.get_settings()
    if updated.get("tts_enabled", True) and os.environ.get("KRISHNA_SKIP_PREWARM") != "1":
        asyncio.create_task(
            asyncio.to_thread(
                tts_engine.prewarm,
                str(updated.get("tts_mode", "v3nano")),
                updated.get("active_voice_ref") or None,
            )
        )
    yield


app = FastAPI(title="Krishna Local AI Companion Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "app://krishna",
        "null",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-Krishna-Token"],
)


class SettingsUpdate(BaseModel):
    persona: Optional[str] = None
    language: Optional[str] = None
    custom_persona_prompt: Optional[str] = Field(default=None, max_length=1200)
    custom_fandoms: Optional[str] = Field(default=None, max_length=2000)
    flirt_enabled: Optional[bool] = None
    idle_chatter_enabled: Optional[bool] = None
    user_name: Optional[str] = Field(default=None, min_length=1, max_length=40)
    user_pronoun: Optional[str] = Field(default=None, min_length=1, max_length=20)
    ai_pronoun: Optional[str] = Field(default=None, min_length=1, max_length=20)
    llm_model: Optional[str] = Field(default=None, min_length=1, max_length=80)
    tts_enabled: Optional[bool] = None
    tts_mode: Optional[str] = None
    vrm_enabled: Optional[bool] = None
    active_vrm: Optional[str] = None
    active_voice_ref: Optional[str] = None
    stt_enabled: Optional[bool] = None
    web_search_enabled: Optional[bool] = None
    screen_watch_enabled: Optional[bool] = None
    ocr_enabled: Optional[bool] = None
    game_commentary_enabled: Optional[bool] = None
    privacy_blocklist: Optional[List[str]] = None


class SlangCreate(BaseModel):
    term: str = Field(min_length=1, max_length=48)
    meaning: str = Field(min_length=2, max_length=160)
    example: str = Field(default="", max_length=180)


class ConversationCreate(BaseModel):
    title: str = Field(default="Cuộc trò chuyện mới", max_length=60)


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=60)


class MemoryCreate(BaseModel):
    category: str = Field(default="general", max_length=24)
    content: str = Field(min_length=2, max_length=200)


class EscalationReset(BaseModel):
    session_id: str = "default"


class SetupDownloadRequest(BaseModel):
    model_key: str = "qwen2.5-3b"


@app.get("/api/setup/status", dependencies=[Depends(require_auth)])
async def setup_status() -> Dict[str, Any]:
    return setup_manager.get_status()


@app.post("/api/setup/download", dependencies=[Depends(require_auth)])
async def setup_download(payload: SetupDownloadRequest) -> Dict[str, Any]:
    async def on_done(filename: str) -> None:
        await memory.set_setting("llm_model", filename)

    try:
        return setup_manager.start_download(payload.model_key, on_complete_cb=on_done)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/health", dependencies=[Depends(require_auth)])
async def health() -> Dict[str, Any]:
    llm_ok, llm_engine = await check_any_llm_health()
    models = await list_local_models()
    pyav_ok = False
    try:
        import av  # noqa: F401
        pyav_ok = True
    except Exception:
        pyav_ok = False

    return {
        "status": "ok",
        "ollama_online": llm_ok,
        "llm_engine": llm_engine,
        "ollama_models": models,
        "ffmpeg_available": bool(get_ffmpeg_binary()) or pyav_ok,
        "stt_loaded": stt_engine.is_loaded,
        "tts": tts_engine.status(),
        "vrm_count": len(list(VRM_DIR.glob("*.vrm"))),
    }


@app.get("/api/personas", dependencies=[Depends(require_auth)])
async def get_personas() -> List[Dict[str, str]]:
    return [
        {"id": p.id, "name": p.name, "short_desc": p.short_desc}
        for p in PERSONAS.values()
    ]


@app.get("/api/languages", dependencies=[Depends(require_auth)])
async def get_languages() -> List[Dict[str, str]]:
    return [{"code": v["code"], "label": v["label"]} for v in SUPPORTED_LANGUAGES.values()]


@app.get("/api/slang", dependencies=[Depends(require_auth)])
async def get_slang() -> Dict[str, Any]:
    return {"items": await memory.list_slang()}


@app.post("/api/slang", dependencies=[Depends(require_auth)])
async def create_slang(payload: SlangCreate) -> Dict[str, Any]:
    sid = await memory.add_slang(payload.term, payload.meaning, payload.example)
    return {"id": sid, "status": "saved"}


@app.delete("/api/slang/{slang_id}", dependencies=[Depends(require_auth)])
async def remove_slang(slang_id: int) -> Dict[str, str]:
    await memory.delete_slang(slang_id)
    return {"status": "deleted"}


@app.get("/api/settings", dependencies=[Depends(require_auth)])
async def get_settings() -> Dict[str, Any]:
    return await memory.get_settings()


@app.put("/api/settings", dependencies=[Depends(require_auth)])
async def update_settings(payload: SettingsUpdate) -> Dict[str, Any]:
    data = payload.model_dump(exclude_none=True)
    if "persona" in data and data["persona"] not in PERSONAS:
        raise HTTPException(status_code=400, detail="Persona không hợp lệ")
    if "language" in data and data["language"] not in SUPPORTED_LANGUAGES:
        raise HTTPException(status_code=400, detail="Ngôn ngữ không hợp lệ")
    if "tts_mode" in data and data["tts_mode"] not in ("v3nano", "v3turbo"):
        raise HTTPException(status_code=400, detail="Chế độ TTS không hợp lệ")
    if data.get("game_commentary_enabled") is True or data.get("ocr_enabled") is True:
        data["screen_watch_enabled"] = True
    if data.get("screen_watch_enabled") is False:
        data["game_commentary_enabled"] = False
        data["ocr_enabled"] = False
    if "llm_model" in data and str(data["llm_model"]).lower().endswith(".gguf"):
        try:
            GGUF_MODELS_DIR.mkdir(parents=True, exist_ok=True)
            (GGUF_MODELS_DIR / ".active_model").write_text(str(data["llm_model"]), encoding="utf-8")
        except Exception:
            pass
    return await memory.update_settings(data)


@app.get("/api/models", dependencies=[Depends(require_auth)])
async def get_models() -> Dict[str, Any]:
    return {"models": await list_local_models()}


# --- Multi-Chat Conversations ---

@app.get("/api/conversations", dependencies=[Depends(require_auth)])
async def get_conversations() -> Dict[str, Any]:
    return {"conversations": await memory.list_conversations()}


@app.post("/api/conversations", dependencies=[Depends(require_auth)])
async def create_conversation(payload: ConversationCreate) -> Dict[str, Any]:
    return await memory.create_conversation(title=payload.title)


@app.put("/api/conversations/{session_id}", dependencies=[Depends(require_auth)])
async def rename_conversation(session_id: str, payload: ConversationRename) -> Dict[str, Any]:
    updated = await memory.rename_conversation(session_id, payload.title)
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy khung trò chuyện")
    return updated


@app.delete("/api/conversations/{session_id}", dependencies=[Depends(require_auth)])
async def delete_conversation(session_id: str) -> Dict[str, Any]:
    await memory.delete_conversation(session_id)
    safety.reset_session(session_id)
    return {"status": "deleted", "conversations": await memory.list_conversations()}


# --- Screen Context Level 1 (Active Window Title, 0 VRAM, Privacy Blocklist) ---

@app.get("/api/screen/status", dependencies=[Depends(require_auth)])
async def screen_status() -> Dict[str, Any]:
    settings = await memory.get_settings()
    if not settings.get("screen_watch_enabled", False):
        return {
            "enabled": False,
            "game_commentary_enabled": False,
            "is_blocked": False,
            "is_game": False,
            "category": "off",
            "display_label": "Đọc màn hình đang tắt",
        }
    blocklist = settings.get("privacy_blocklist")
    snap = await asyncio.to_thread(screen_tracker.sample, blocklist)
    return {
        "enabled": True,
        "game_commentary_enabled": bool(settings.get("game_commentary_enabled", False)),
        **snap,
    }


# --- Memories ---

@app.get("/api/memories", dependencies=[Depends(require_auth)])
async def get_memories() -> Dict[str, Any]:
    return {
        "facts": await memory.list_facts(limit=50),
        "moods": await memory.list_recent_moods(limit=14),
    }


@app.post("/api/memories", dependencies=[Depends(require_auth)])
async def create_memory(payload: MemoryCreate) -> Dict[str, Any]:
    fid = await memory.add_fact(payload.content, category=payload.category)
    return {"id": fid, "status": "saved"}


@app.delete("/api/memories/{fact_id}", dependencies=[Depends(require_auth)])
async def remove_memory(fact_id: int) -> Dict[str, str]:
    await memory.delete_fact(fact_id)
    return {"status": "deleted"}


# --- Offline Knowledge Base ---

@app.get("/api/knowledge", dependencies=[Depends(require_auth)])
async def list_knowledge() -> Dict[str, Any]:
    return {"docs": await memory.list_knowledge_docs()}


@app.post("/api/knowledge/upload", dependencies=[Depends(require_auth)])
async def upload_knowledge(file: UploadFile = File(...)) -> Dict[str, Any]:
    orig_name = Path(file.filename or "note.txt").name
    ext = Path(orig_name).suffix.lower()
    if ext not in (".txt", ".md", ".json", ".csv"):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ file chữ .txt, .md, .json, .csv")

    raw = await file.read(MAX_DOC_UPLOAD_BYTES + 1)
    if len(raw) > MAX_DOC_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File tài liệu vượt quá giới hạn 10 MB")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="ignore")

    if len(text.strip()) < 5:
        raise HTTPException(status_code=400, detail="File không có nội dung văn bản hợp lệ")

    title = Path(orig_name).stem
    return await memory.add_knowledge_doc(title=title, filename=orig_name, raw_text=text)


@app.delete("/api/knowledge/{doc_id}", dependencies=[Depends(require_auth)])
async def delete_knowledge(doc_id: int) -> Dict[str, str]:
    await memory.delete_knowledge_doc(doc_id)
    return {"status": "deleted"}


# --- 3D VRM Models ---

@app.get("/api/vrm/list", dependencies=[Depends(require_auth)])
async def list_vrms() -> Dict[str, Any]:
    files = sorted(
        [
            {"name": p.name, "size_mb": round(p.stat().st_size / (1024 * 1024), 2)}
            for p in VRM_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in (".vrm", ".glb")
        ],
        key=lambda x: x["name"],
    )
    return {"models": files}


@app.get("/api/vrm/file/{filename}")
async def get_vrm_file(
    filename: str,
    token: Optional[str] = Query(default=None),
    x_krishna_token: Optional[str] = Header(default=None),
):
    if not (_verify_token_value(x_krishna_token) or _verify_token_value(token)):
        raise HTTPException(status_code=401, detail="Unauthorized")

    if not SAFE_FILENAME_RE.match(filename):
        raise HTTPException(status_code=400, detail="Tên file VRM không hợp lệ")

    target = (VRM_DIR / filename).resolve()
    if target.parent != VRM_DIR.resolve() or not target.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy model VRM")

    return FileResponse(target, media_type="model/gltf-binary", filename=filename)


@app.post("/api/vrm/upload", dependencies=[Depends(require_auth)])
async def upload_vrm(file: UploadFile = File(...)) -> Dict[str, Any]:
    orig_name = Path(file.filename or "custom.vrm").name
    ext = Path(orig_name).suffix.lower()
    if ext not in (".vrm", ".glb"):
        raise HTTPException(status_code=400, detail="Chỉ chấp nhận định dạng 3D .vrm hoặc .glb")

    stem = re.sub(r"[^A-Za-z0-9._-]", "_", Path(orig_name).stem)[:80] or "custom_model"
    safe_name = f"{stem}{ext}"

    content = await file.read(MAX_VRM_UPLOAD_BYTES + 1)
    if len(content) > MAX_VRM_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File 3D vượt quá giới hạn 100 MB")

    if len(content) < 12 or content[:4] != b"glTF":
        raise HTTPException(status_code=400, detail="File không đúng cấu trúc nhị phân VRM/GLB hợp lệ")

    dest = (VRM_DIR / safe_name).resolve()
    if dest.parent != VRM_DIR.resolve():
        raise HTTPException(status_code=400, detail="Đường dẫn không hợp lệ")

    counter = 1
    while dest.exists():
        safe_name = f"{stem}_{counter}{ext}"
        dest = (VRM_DIR / safe_name).resolve()
        counter += 1

    dest.write_bytes(content)
    await memory.set_setting("active_vrm", safe_name)
    return {"name": safe_name, "size_mb": round(len(content) / (1024 * 1024), 2)}


@app.get("/api/voice/samples", dependencies=[Depends(require_auth)])
async def list_voice_samples() -> Dict[str, Any]:
    return {"samples": tts_engine.list_voice_samples(), "tts": tts_engine.status()}


@app.post("/api/stt", dependencies=[Depends(require_auth)])
async def speech_to_text(audio: UploadFile = File(...)) -> Dict[str, str]:
    raw = await audio.read(15 * 1024 * 1024)
    if not raw:
        raise HTTPException(status_code=400, detail="Không có dữ liệu âm thanh")
    suffix = Path(audio.filename or "clip.webm").suffix or ".webm"
    settings = await memory.get_settings()
    lang_code = str(settings.get("language", "vi"))
    whisper_lang = SUPPORTED_LANGUAGES.get(lang_code, SUPPORTED_LANGUAGES["vi"])["whisper"]
    try:
        text = await asyncio.to_thread(stt_engine.transcribe_bytes, raw, suffix, whisper_lang)
        return {"text": text}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi nhận diện giọng nói: {exc}")


@app.post("/api/chat/reset_escalation", dependencies=[Depends(require_auth)])
async def reset_escalation(payload: EscalationReset) -> Dict[str, str]:
    safety.reset_session(payload.session_id)
    return {"status": "reset"}


@app.get("/api/chat/history", dependencies=[Depends(require_auth)])
async def chat_history(session_id: str = "default", limit: int = 40) -> Dict[str, Any]:
    msgs = await memory.get_recent_messages(session_id=session_id, limit=min(limit, 120))
    return {"messages": msgs}


@app.websocket("/ws/chat")
async def websocket_chat(ws: WebSocket, token: Optional[str] = Query(default=None)):
    if not _verify_token_value(token):
        await ws.close(code=4401, reason="Unauthorized")
        return

    await ws.accept()
    ws_lock = asyncio.Lock()

    async def safe_send(payload: Dict[str, Any]) -> None:
        async with ws_lock:
            await ws.send_json(payload)

    async def run_generation_turn(
        session_id: str,
        system_prompt: str,
        history: List[Dict[str, Any]],
        prompt_message: str,
        settings: Dict[str, Any],
        save_as_assistant: bool = True,
        safety_category: str = "safe",
        escalation_level: int = 0,
        proactive: bool = False,
    ) -> str:
        tts_enabled = bool(settings.get("tts_enabled", True))
        tts_mode = str(settings.get("tts_mode", "v3nano"))
        active_lang = str(settings.get("language", "vi"))
        active_voice_ref = settings.get("active_voice_ref") or None
        tts_queue: asyncio.Queue[Optional[tuple[int, str]]] = asyncio.Queue()

        async def tts_worker() -> None:
            while True:
                item = await tts_queue.get()
                if item is None:
                    break
                idx, sent = item
                try:
                    audio_b64 = await asyncio.to_thread(
                        tts_engine.synthesize_base64,
                        sent,
                        active_voice_ref,
                        tts_mode,
                        active_lang,
                    )
                    if audio_b64:
                        await safe_send(
                            {
                                "type": "audio_chunk",
                                "index": idx,
                                "sentence": sent,
                                "audio_b64": audio_b64,
                                "mime": "audio/wav",
                            }
                        )
                except Exception:
                    pass

        worker_task = asyncio.create_task(tts_worker()) if tts_enabled else None
        sentence_idx = 0
        full_reply = ""
        final_emotion = "neutral"

        if proactive:
            await safe_send({"type": "proactive_start", "session_id": session_id})

        try:
            async for event in stream_chat_reply(
                model=settings["llm_model"],
                system_prompt=system_prompt,
                history=history,
                user_message=prompt_message,
            ):
                etype = event["type"]
                if etype == "emotion":
                    final_emotion = event["emotion"]
                    await safe_send({"type": "emotion", "emotion": final_emotion})
                elif etype == "text_delta":
                    await safe_send({"type": "text_delta", "delta": event["delta"]})
                elif etype == "sentence":
                    if tts_enabled:
                        await tts_queue.put((sentence_idx, event["sentence"]))
                        sentence_idx += 1
                elif etype == "done":
                    full_reply = event["full_text"]
                    final_emotion = event["emotion"]
                    await safe_send(
                        {
                            "type": "done",
                            "full_text": full_reply,
                            "emotion": final_emotion,
                            "proactive": proactive,
                        }
                    )
        except Exception as exc:
            await safe_send({"type": "error", "message": f"Lỗi LLM cục bộ: {exc}"})
            if worker_task:
                await tts_queue.put(None)
            return ""

        if worker_task:
            await tts_queue.put(None)

        if full_reply and save_as_assistant:
            await memory.add_message(
                session_id=session_id,
                role="assistant",
                content=full_reply,
                emotion=final_emotion,
                safety_category=safety_category,
                escalation_level=escalation_level,
            )
            await memory.touch_conversation(session_id)
        return full_reply

    try:
        while True:
            req = await ws.receive_json()
            req_type = str(req.get("type", "chat"))
            session_id = str(req.get("session_id", "default"))[:48] or "default"
            settings = await memory.get_settings()

            # --- Proactive Idle Wink / Tease / Joke ONLY after user is quiet for a while ---
            if req_type == "idle_nudge":
                if not settings.get("idle_chatter_enabled", True):
                    continue
                memory_ctx = await memory.build_memory_context()
                slang_ctx = await memory.build_slang_context()
                lang = str(settings.get("language", "vi"))
                system_prompt = build_system_prompt(
                    persona_id=settings["persona"],
                    user_name=settings["user_name"],
                    user_pronoun=settings["user_pronoun"],
                    ai_pronoun=settings["ai_pronoun"],
                    memory_context=memory_ctx,
                    custom_persona_prompt=settings.get("custom_persona_prompt"),
                    custom_fandoms=settings.get("custom_fandoms"),
                    flirt_enabled=bool(settings.get("flirt_enabled", True)),
                    language=lang,
                    slang_context=slang_ctx,
                )
                nudge_prompt = build_idle_nudge_prompt(
                    user_name=settings["user_name"],
                    user_pronoun=settings["user_pronoun"],
                    flirt_enabled=bool(settings.get("flirt_enabled", True)),
                    language=lang,
                )
                history = await memory.get_recent_messages(session_id=session_id, limit=6)
                await run_generation_turn(
                    session_id=session_id,
                    system_prompt=system_prompt,
                    history=history,
                    prompt_message=nudge_prompt,
                    settings=settings,
                    save_as_assistant=True,
                    proactive=True,
                )
                continue

            # --- Proactive or On-Demand Game / Screen Commentary ---
            if req_type == "screen_comment":
                manual = bool(req.get("manual", False))
                if not settings.get("screen_watch_enabled", False):
                    if manual:
                        await safe_send({"type": "error", "message": "Bạn chưa bật công tắc Đọc màn hình (👁️)."})
                    continue

                use_ocr = bool(settings.get("ocr_enabled", False))
                snap = await asyncio.to_thread(screen_tracker.sample, settings.get("privacy_blocklist"), use_ocr)
                if snap["is_blocked"] or not snap["display_label"]:
                    if manual:
                        await safe_send(
                            {
                                "type": "error",
                                "message": "Cửa sổ hiện tại đang nằm trong danh sách bảo vệ riêng tư (hoặc là chính Krishna). Hãy mở game/ứng dụng trước nhé!",
                            }
                        )
                    continue

                if not manual and not snap["is_game"] and snap["category"] != "media":
                    continue

                ocr_snippet = str(snap.get("ocr_text") or "")
                screen_desc = str(snap["display_label"])
                if ocr_snippet:
                    screen_desc += f"\nChữ đọc được trên màn hình: {ocr_snippet}"

                memory_ctx = await memory.build_memory_context()
                slang_ctx = await memory.build_slang_context()
                knowledge_ctx = await memory.search_knowledge(f"{snap['display_label']} {ocr_snippet}", top_k=2)
                system_prompt = build_system_prompt(
                    persona_id=settings["persona"],
                    user_name=settings["user_name"],
                    user_pronoun=settings["user_pronoun"],
                    ai_pronoun=settings["ai_pronoun"],
                    memory_context=memory_ctx,
                    knowledge_context=knowledge_ctx,
                    screen_context=screen_desc,
                    custom_persona_prompt=settings.get("custom_persona_prompt"),
                    custom_fandoms=settings.get("custom_fandoms"),
                    flirt_enabled=bool(settings.get("flirt_enabled", True)),
                    language=str(settings.get("language", "vi")),
                    slang_context=slang_ctx,
                )
                comment_prompt = build_game_commentary_user_prompt(
                    screen_label=str(snap["display_label"]),
                    is_game=bool(snap["is_game"]),
                    user_name=settings["user_name"],
                    user_pronoun=settings["user_pronoun"],
                    ocr_text=ocr_snippet,
                )
                history = await memory.get_recent_messages(session_id=session_id, limit=6)
                await run_generation_turn(
                    session_id=session_id,
                    system_prompt=system_prompt,
                    history=history,
                    prompt_message=comment_prompt,
                    settings=settings,
                    save_as_assistant=True,
                    proactive=True,
                )
                continue

            # --- Regular User Chat Turn ---
            user_text = str(req.get("text", "")).strip()
            if not user_text:
                continue

            assessment = safety.assess(
                session_id=session_id,
                user_text=user_text,
                user_pronoun=settings["user_pronoun"],
                ai_pronoun=settings["ai_pronoun"],
                user_name=settings["user_name"],
            )

            await safe_send(
                {
                    "type": "safety",
                    "category": assessment.category,
                    "severity": assessment.severity,
                    "escalation_level": assessment.escalation_level,
                    "banner": assessment.banner,
                }
            )

            # Optional read-only Web Search (ONLY if user enabled toggle AND message is safe)
            web_ctx = None
            if settings.get("web_search_enabled", False) and assessment.severity == 0 and assessment.category != "work_guide":
                web_res = await safe_web_lookup(user_text, user_name=settings["user_name"])
                if web_res:
                    web_ctx = str(web_res["context"])
                    await safe_send(
                        {
                            "type": "web_sources",
                            "query": web_res["query"],
                            "sources": web_res["sources"],
                        }
                    )

            # Optional Level-1 / Level-1.5 Screen Awareness (respecting Privacy Blocklist)
            screen_ctx = None
            if settings.get("screen_watch_enabled", False):
                use_ocr = bool(settings.get("ocr_enabled", False))
                snap = await asyncio.to_thread(screen_tracker.sample, settings.get("privacy_blocklist"), use_ocr)
                if not snap["is_blocked"] and snap["display_label"]:
                    screen_ctx = str(snap["display_label"])
                    if snap.get("ocr_text"):
                        screen_ctx += f"\nChữ trên màn hình hiện tại: {snap['ocr_text']}"

            memory_ctx = await memory.build_memory_context()
            slang_ctx = await memory.build_slang_context()
            knowledge_ctx = await memory.search_knowledge(user_text, top_k=3)
            system_prompt = build_system_prompt(
                persona_id=settings["persona"],
                user_name=settings["user_name"],
                user_pronoun=settings["user_pronoun"],
                ai_pronoun=settings["ai_pronoun"],
                memory_context=memory_ctx,
                safety_override_prompt=assessment.override_prompt,
                knowledge_context=knowledge_ctx,
                web_context=web_ctx,
                screen_context=screen_ctx,
                custom_persona_prompt=settings.get("custom_persona_prompt"),
                custom_fandoms=settings.get("custom_fandoms"),
                flirt_enabled=bool(settings.get("flirt_enabled", True)),
                language=str(settings.get("language", "vi")),
                slang_context=slang_ctx,
            )

            history = await memory.get_recent_messages(session_id=session_id, limit=12)
            await memory.touch_conversation(session_id, first_user_text=user_text)
            await memory.add_message(
                session_id=session_id,
                role="user",
                content=user_text,
                safety_category=assessment.category,
                escalation_level=assessment.escalation_level,
            )

            full_reply = await run_generation_turn(
                session_id=session_id,
                system_prompt=system_prompt,
                history=history,
                prompt_message=user_text,
                settings=settings,
                save_as_assistant=True,
                safety_category=assessment.category,
                escalation_level=assessment.escalation_level,
                proactive=False,
            )

            if full_reply:
                asyncio.create_task(
                    memory.extract_memories_background(
                        user_text=user_text,
                        ai_reply=full_reply,
                        model_name=settings["llm_model"],
                    )
                )

    except WebSocketDisconnect:
        return
