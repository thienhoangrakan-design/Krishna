import json
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiosqlite

from .config import DATA_DIR, DB_PATH, DEFAULT_LLM_MODEL
from .personas import DEFAULT_KRISHNA_FANDOMS
from .screen_context import DEFAULT_PRIVACY_BLOCKLIST


DEFAULT_SETTINGS: Dict[str, Any] = {
    "persona": "cheerful",
    "language": "vi",                   # vi | en-GB | fr | ja | ko | zh | es | it
    "custom_persona_prompt": "",
    "custom_fandoms": DEFAULT_KRISHNA_FANDOMS,
    "flirt_enabled": True,              # Cute respectful flirting & winks (especially during idle moments)
    "idle_chatter_enabled": True,       # Proactive wink / joke / light flirt ONLY after user is quiet for a while
    "user_name": "Arjuna",
    "user_pronoun": "bạn",
    "ai_pronoun": "tôi",
    "llm_model": DEFAULT_LLM_MODEL,
    "tts_enabled": True,
    "tts_mode": "v3nano",
    "vrm_enabled": True,
    "active_vrm": "",
    "active_voice_ref": "",
    "stt_enabled": True,
    "web_search_enabled": False,
    "screen_watch_enabled": False,
    "ocr_enabled": False,
    "game_commentary_enabled": False,
    "privacy_blocklist": list(DEFAULT_PRIVACY_BLOCKLIST),
}

DEFAULT_SLANG_ITEMS = [
    ("khê", "việc gì đó khó nhằn, khoai, căng (không dùng để khen ai giỏi)", "Con boss này khê thật sự!"),
    ("tuất", "quá bức xúc, cay cú vì ai đó hoặc việc gì quá đáng", "Gặp đồng đội phá game kiểu này nghe mà tuất thay luôn á."),
    ("bá khí", "cực ngầu, toát ra khí chất uy lực áp đảo", "King Eric dựng cổ áo lên nhìn đúng bá khí ngút trời!"),
    ("aura farming", "canh tác hào quang, cố tình làm hành động ngầu để tăng độ chất/uy tín", "Pha vừa rồi bạn đúng kiểu đang aura farming luôn đấy!"),
    ("khét", "cực giỏi, ấn tượng, đỉnh cao", "Faker đánh pha đó khét lẹt thật sự!"),
    ("cháy", "cực kỳ bùng nổ, xuất sắc", "Nhạc AC/DC lúc nào nghe cũng cháy!"),
    ("cuốn", "hấp dẫn, xem/chơi không dứt ra được", "Bộ truyện này càng đọc càng cuốn."),
    ("toang", "hỏng việc, thua đau, xui xẻo", "Ăn quả mai rùa xanh ngay sát vạch đích là toang luôn."),
]


def _chunk_text(text: str, max_chars: int = 480, overlap: int = 80) -> List[str]:
    clean = re.sub(r"\r\n?", "\n", text).strip()
    if not clean:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", clean) if p.strip()]
    chunks: List[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 2 <= max_chars:
            buf = f"{buf}\n\n{para}".strip() if buf else para
        else:
            if buf:
                chunks.append(buf)
                tail = buf[-overlap:].strip() if overlap > 0 and len(buf) > overlap else ""
                buf = f"{tail} {para}".strip() if tail else para
            else:
                buf = para
            while len(buf) > max_chars:
                chunks.append(buf[:max_chars].strip())
                buf = buf[max_chars - overlap :].strip()
    if buf:
        chunks.append(buf)
    return chunks


class MemoryStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    async def init(self) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'general',
                    content TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS daily_moods (
                    day TEXT PRIMARY KEY,
                    mood TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    emotion TEXT DEFAULT 'neutral',
                    safety_category TEXT DEFAULT 'safe',
                    escalation_level INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS knowledge_docs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    char_count INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS knowledge_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    FOREIGN KEY(doc_id) REFERENCES knowledge_docs(id) ON DELETE CASCADE
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                    content,
                    doc_id UNINDEXED,
                    chunk_id UNINDEXED,
                    tokenize = 'unicode61'
                );

                CREATE TABLE IF NOT EXISTS user_slang (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    term TEXT NOT NULL UNIQUE,
                    meaning TEXT NOT NULL,
                    example TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            for term, meaning, ex in DEFAULT_SLANG_ITEMS:
                await db.execute(
                    "INSERT OR IGNORE INTO user_slang(term, meaning, example, created_at) VALUES (?, ?, ?, ?)",
                    (term, meaning, ex, now),
                )
            await db.execute(
                """
                INSERT OR IGNORE INTO conversations(id, title, created_at, updated_at)
                VALUES ('default', 'Trò chuyện chính', ?, ?)
                """,
                (now, now),
            )
            await db.commit()

        current = await self.get_settings()
        for k, v in DEFAULT_SETTINGS.items():
            if k not in current:
                await self.set_setting(k, v)

        await self.seed_builtin_knowledge_packs()

    async def seed_builtin_knowledge_packs(self) -> int:
        """Auto-load pre-installed domain Knowledge Packs from data/knowledge_packs/*.md once."""
        pack_dir = DATA_DIR / "knowledge_packs"
        if not pack_dir.exists():
            return 0
        existing = {d["filename"] for d in await self.list_knowledge_docs()}
        added = 0
        for p in sorted(pack_dir.glob("*.md")):
            if p.name in existing:
                continue
            try:
                text = p.read_text(encoding="utf-8").strip()
                if len(text) < 20:
                    continue
                first_line = text.splitlines()[0].lstrip("# ").strip()
                title = first_line[:90] if first_line else p.stem
                await self.add_knowledge_doc(title=title, filename=p.name, raw_text=text)
                added += 1
            except Exception:
                continue
        return added

    async def get_settings(self) -> Dict[str, Any]:
        result: Dict[str, Any] = dict(DEFAULT_SETTINGS)
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT key, value FROM settings") as cur:
                rows = await cur.fetchall()
                for key, raw_val in rows:
                    try:
                        result[key] = json.loads(raw_val)
                    except json.JSONDecodeError:
                        result[key] = raw_val
        return result

    async def set_setting(self, key: str, value: Any) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, ensure_ascii=False)),
            )
            await db.commit()

    async def update_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        allowed_keys = set(DEFAULT_SETTINGS.keys())
        for k, v in updates.items():
            if k in allowed_keys:
                await self.set_setting(k, v)
        return await self.get_settings()

    # --- Multi-Chat Conversations ---

    async def list_conversations(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT c.id, c.title, c.created_at, c.updated_at,
                       (SELECT COUNT(*) FROM messages m WHERE m.session_id = c.id) AS message_count
                FROM conversations c
                ORDER BY c.updated_at DESC
                """
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def create_conversation(self, title: str = "Cuộc trò chuyện mới") -> Dict[str, Any]:
        cid = f"chat-{uuid.uuid4().hex[:10]}"
        clean_title = (title.strip() or "Cuộc trò chuyện mới")[:60]
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO conversations(id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (cid, clean_title, now, now),
            )
            await db.commit()
        return {"id": cid, "title": clean_title, "created_at": now, "updated_at": now, "message_count": 0}

    async def rename_conversation(self, cid: str, title: str) -> Optional[Dict[str, Any]]:
        clean = (title.strip() or "Cuộc trò chuyện")[:60]
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (clean, now, cid),
            )
            await db.commit()
            if cur.rowcount == 0:
                return None
        return {"id": cid, "title": clean, "updated_at": now}

    async def delete_conversation(self, cid: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM messages WHERE session_id = ?", (cid,))
            await db.execute("DELETE FROM conversations WHERE id = ?", (cid,))
            async with db.execute("SELECT COUNT(*) FROM conversations") as cur:
                count = (await cur.fetchone())[0]
            if count == 0:
                await db.execute(
                    "INSERT INTO conversations(id, title, created_at, updated_at) VALUES ('default', 'Trò chuyện chính', ?, ?)",
                    (now, now),
                )
            await db.commit()

    async def touch_conversation(self, cid: str, first_user_text: Optional[str] = None) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO conversations(id, title, created_at, updated_at) VALUES (?, 'Cuộc trò chuyện mới', ?, ?)",
                (cid, now, now),
            )
            if first_user_text:
                async with db.execute("SELECT title FROM conversations WHERE id = ?", (cid,)) as cur:
                    row = await cur.fetchone()
                if row and row[0] in ("Cuộc trò chuyện mới", "New Chat"):
                    auto_title = re.sub(r"\s+", " ", first_user_text).strip()[:42]
                    if len(first_user_text.strip()) > 42:
                        auto_title += "…"
                    if auto_title:
                        await db.execute(
                            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                            (auto_title, now, cid),
                        )
                        await db.commit()
                        return
            await db.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, cid))
            await db.commit()

    # --- Messages & Long-term Memory ---

    async def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        emotion: str = "neutral",
        safety_category: str = "safe",
        escalation_level: int = 0,
    ) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO messages(session_id, role, content, emotion, safety_category, escalation_level, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, role, content, emotion, safety_category, escalation_level, now),
            )
            await db.commit()

    async def get_recent_messages(self, session_id: str, limit: int = 14) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT role, content, emotion, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in reversed(rows)]

    async def add_fact(self, content: str, category: str = "general") -> Optional[int]:
        clean = content.strip()
        if not clean or len(clean) < 3:
            return None
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                """
                INSERT INTO user_facts(category, content, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(content) DO UPDATE SET updated_at=excluded.updated_at, category=excluded.category
                """,
                (category, clean, now, now),
            )
            await db.commit()
            return cur.lastrowid

    async def list_facts(self, limit: int = 40) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT id, category, content, created_at, updated_at FROM user_facts ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def delete_fact(self, fact_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM user_facts WHERE id = ?", (fact_id,))
            await db.commit()

    async def upsert_daily_mood(self, mood: str, summary: str, day_str: Optional[str] = None) -> None:
        d = day_str or date.today().isoformat()
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO daily_moods(day, mood, summary, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(day) DO UPDATE SET mood=excluded.mood, summary=excluded.summary, updated_at=excluded.updated_at
                """,
                (d, mood.strip(), summary.strip(), now),
            )
            await db.commit()

    async def list_recent_moods(self, limit: int = 7) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT day, mood, summary, updated_at FROM daily_moods ORDER BY day DESC LIMIT ?",
                (limit,),
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def build_memory_context(self) -> str:
        facts = await self.list_facts(limit=18)
        moods = await self.list_recent_moods(limit=5)
        lines: List[str] = []
        if facts:
            lines.append("Thông tin & sở thích đã nhớ:")
            for f in facts:
                lines.append(f"- [{f['category']}] {f['content']}")
        if moods:
            lines.append("Tâm trạng các ngày gần đây:")
            for m in moods:
                lines.append(f"- Ngày {m['day']}: tâm trạng {m['mood']} ({m['summary']})")
        return "\n".join(lines)

    # --- Offline Knowledge Base (RAG via SQLite FTS5) ---

    async def add_knowledge_doc(self, title: str, filename: str, raw_text: str) -> Dict[str, Any]:
        chunks = _chunk_text(raw_text)
        if not chunks:
            raise ValueError("Tài liệu không có nội dung chữ hợp lệ.")

        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                """
                INSERT INTO knowledge_docs(title, filename, char_count, chunk_count, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (title[:120], filename[:120], len(raw_text), len(chunks), now),
            )
            doc_id = cur.lastrowid
            for idx, ch in enumerate(chunks):
                c_cur = await db.execute(
                    "INSERT INTO knowledge_chunks(doc_id, chunk_index, content) VALUES (?, ?, ?)",
                    (doc_id, idx, ch),
                )
                chunk_id = c_cur.lastrowid
                await db.execute(
                    "INSERT INTO knowledge_fts(content, doc_id, chunk_id) VALUES (?, ?, ?)",
                    (ch, doc_id, chunk_id),
                )
            await db.commit()

        return {
            "id": doc_id,
            "title": title[:120],
            "filename": filename[:120],
            "char_count": len(raw_text),
            "chunk_count": len(chunks),
            "created_at": now,
        }

    async def list_knowledge_docs(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT id, title, filename, char_count, chunk_count, created_at FROM knowledge_docs ORDER BY id DESC"
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def delete_knowledge_doc(self, doc_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM knowledge_fts WHERE doc_id = ?", (doc_id,))
            await db.execute("DELETE FROM knowledge_chunks WHERE doc_id = ?", (doc_id,))
            await db.execute("DELETE FROM knowledge_docs WHERE id = ?", (doc_id,))
            await db.commit()

    async def list_slang(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT id, term, meaning, example, created_at FROM user_slang ORDER BY id DESC"
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def add_slang(self, term: str, meaning: str, example: str = "") -> Optional[int]:
        t = term.strip()[:48]
        m = meaning.strip()[:160]
        if not t or not m:
            return None
        now = datetime.now().isoformat(timespec="seconds")
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                """
                INSERT INTO user_slang(term, meaning, example, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(term) DO UPDATE SET meaning=excluded.meaning, example=excluded.example
                """,
                (t, m, example.strip()[:180], now),
            )
            await db.commit()
            return cur.lastrowid

    async def delete_slang(self, slang_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM user_slang WHERE id = ?", (slang_id,))
            await db.commit()

    async def build_slang_context(self) -> str:
        items = await self.list_slang()
        lines = []
        for it in items[:25]:
            ex = f" (VD: {it['example']})" if it.get("example") else ""
            lines.append(f'- "{it["term"]}": {it["meaning"]}{ex}')
        return "\n".join(lines)

    async def search_knowledge(self, query: str, top_k: int = 3) -> str:
        quote_cue = bool(
            re.search(
                r"\b(sống để làm gì|ý nghĩa cuộc sống|trích dẫn|quote|câu nói hay|triết lý|vấp ngã|tự ti|chân thành|hiện sinh|phi lý|absurd|stoic|khắc kỷ|nhân đạo|vị nhân sinh)\b",
                query.lower(),
            )
        )
        tokens = re.findall(r"[A-Za-zÀ-ỹ0-9]{2,}", query.lower())
        stop = {
            "tôi", "bạn", "mình", "cậu", "của", "cho", "với", "những", "được", "không",
            "này", "kia", "làm", "gì", "sao", "thế", "nào", "nhé", "nha", "krishna", "arjuna",
            "hãy", "có", "thể", "là", "và", "các", "về", "đến", "một", "rồi", "đang", "câu",
        }
        keywords = [t for t in dict.fromkeys(tokens) if t not in stop][:8]

        snippets: List[str] = []
        async with aiosqlite.connect(self.db_path) as db:
            if keywords:
                fts_query = " OR ".join(f'"{k}"' for k in keywords)
                try:
                    async with db.execute(
                        """
                        SELECT k.content, d.title
                        FROM knowledge_fts f
                        JOIN knowledge_chunks k ON k.id = f.chunk_id
                        JOIN knowledge_docs d ON d.id = f.doc_id
                        WHERE knowledge_fts MATCH ?
                        ORDER BY bm25(knowledge_fts)
                        LIMIT ?
                        """,
                        (fts_query, top_k),
                    ) as cur:
                        rows = await cur.fetchall()
                        for content, title in rows:
                            snippets.append(f"[Nguồn: {title}] {content}")
                except Exception:
                    pass

            # When user asks philosophical/quote questions, also pull a fresh relevant quote from the Quotes pack
            if quote_cue:
                try:
                    async with db.execute(
                        """
                        SELECT k.content, d.title
                        FROM knowledge_chunks k
                        JOIN knowledge_docs d ON d.id = k.doc_id
                        WHERE d.filename = '09_trich_dan_va_triet_ly_song.md'
                        ORDER BY RANDOM()
                        LIMIT 2
                        """
                    ) as cur:
                        qrows = await cur.fetchall()
                        for content, title in qrows:
                            entry = f"[Kho Trích Dẫn: {title}] {content}"
                            if entry not in snippets:
                                snippets.append(entry)
                except Exception:
                    pass
        return "\n".join(snippets[:4])

    async def extract_memories_background(self, user_text: str, ai_reply: str, model_name: str) -> None:
        if len(user_text.strip()) < 6:
            return

        extractor_prompt = (
            "Hãy trích xuất thông tin bền vững về người dùng từ lượt trò chuyện dưới đây "
            "(chỉ trích xuất nếu người dùng thực sự tiết lộ tên, sở thích, thói quen, sự kiện cá nhân, "
            "tâm trạng rõ rệt hôm nay, HOẶC dạy/dùng một từ lóng/slang mới kèm nghĩa).\n"
            "Trả về ĐÚNG định dạng JSON sau, không thêm chữ thừa:\n"
            '{"facts": [{"category": "hobby|preference|life|name", "content": "..."}], '
            '"slang": [{"term": "...", "meaning": "..."}], '
            '"mood": null hoặc {"mood": "vui|bình thường|mệt mỏi|buồn|căng thẳng", "summary": "tóm tắt 1 câu ngắn"}}\n\n'
            f"Người dùng nói: {user_text}\n"
            f"Krishna đáp: {ai_reply}"
        )

        try:
            from .llm import generate_json_once

            raw = await generate_json_once(extractor_prompt, model=model_name, max_tokens=220)
            if not raw:
                return
            data = json.loads(raw)
        except Exception:
            return

        facts = data.get("facts") or []
        if isinstance(facts, list):
            for item in facts[:3]:
                if isinstance(item, dict) and item.get("content"):
                    cat = str(item.get("category") or "general")[:24]
                    content = str(item["content"]).strip()[:180]
                    if content:
                        await self.add_fact(content, category=cat)

        slang_list = data.get("slang") or []
        if isinstance(slang_list, list):
            for s in slang_list[:2]:
                if isinstance(s, dict) and s.get("term") and s.get("meaning"):
                    await self.add_slang(str(s["term"]), str(s["meaning"]))

        mood_obj = data.get("mood")
        if isinstance(mood_obj, dict) and mood_obj.get("mood") and mood_obj.get("summary"):
            await self.upsert_daily_mood(
                str(mood_obj["mood"])[:40],
                str(mood_obj["summary"])[:160],
            )
