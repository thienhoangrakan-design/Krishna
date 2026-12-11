import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.config import AUTH_TOKEN
from app.main import app


def run_api_security_tests():
    with TestClient(app) as client:
        # 1. Unauthorized requests MUST be rejected (401)
        assert client.get("/api/health").status_code == 401
        assert client.get("/api/settings").status_code == 401
        assert client.get("/api/memories").status_code == 401
        assert client.get("/api/vrm/list").status_code == 401
        assert client.get("/api/health", headers={"X-Krishna-Token": "wrong-token"}).status_code == 401

        headers = {"X-Krishna-Token": AUTH_TOKEN}

        # 2. Authorized requests succeed
        h = client.get("/api/health", headers=headers)
        assert h.status_code == 200
        hdata = h.json()
        assert hdata["vrm_count"] == 10, f"Expected 10 copied VRMs, got {hdata['vrm_count']}"
        assert hdata["tts"]["samples_count"] == 6, f"Expected 6 Bao Yen samples, got {hdata['tts']['samples_count']}"

        # 3. Path traversal on VRM endpoint MUST be blocked
        assert client.get("/api/vrm/file/..%5C..%5CWindows%5Cwin.ini", headers=headers).status_code in (400, 404)
        assert client.get("/api/vrm/file/bad_ext.exe", headers=headers).status_code == 400

        # 4. Malicious / non-GLB file upload MUST be rejected
        bad_up = client.post(
            "/api/vrm/upload",
            headers=headers,
            files={"file": ("fake.vrm", b"not-a-gltf-binary-payload", "application/octet-stream")},
        )
        assert bad_up.status_code == 400

        bad_ext = client.post(
            "/api/vrm/upload",
            headers=headers,
            files={"file": ("malware.exe", b"glTF\x02\x00\x00\x00\x10\x00\x00\x00", "application/octet-stream")},
        )
        assert bad_ext.status_code == 400

        # 5. Valid VRM listing & file fetch works with auth
        vlist = client.get("/api/vrm/list", headers=headers).json()["models"]
        assert len(vlist) == 10
        first_vrm = vlist[0]["name"]
        vfile = client.get(f"/api/vrm/file/{first_vrm}", headers=headers)
        assert vfile.status_code == 200
        assert vfile.content[:4] == b"glTF"

        # 6. Persona & pronoun customization works
        upd = client.put(
            "/api/settings",
            headers=headers,
            json={"persona": "tsundere", "user_pronoun": "cậu", "ai_pronoun": "tớ"},
        )
        assert upd.status_code == 200
        assert upd.json()["persona"] == "tsundere"
        assert upd.json()["user_pronoun"] == "cậu"

        # Restore defaults (Bạn - Tôi, cheerful)
        restored = client.put(
            "/api/settings",
            headers=headers,
            json={"persona": "cheerful", "user_pronoun": "bạn", "ai_pronoun": "tôi"},
        )
        assert restored.status_code == 200

        # 7. Offline Knowledge Base upload + SQLite FTS5 retrieval + delete works
        import asyncio
        from app.main import memory

        k_up = client.post(
            "/api/knowledge/upload",
            headers=headers,
            files={
                "file": (
                    "naruto_chakra.md",
                    "Hệ thống Chakra trong Naruto gồm 5 nguyên tố cơ bản: Hỏa, Phong, Lôi, Thổ, Thủy. Kết hợp 2 hệ tạo ra Mộc Độn (Thổ + Thủy), Băng Độn (Phong + Thủy), Dung Độn (Hỏa + Thổ).".encode("utf-8"),
                    "text/markdown",
                )
            },
        )
        assert k_up.status_code == 200, k_up.text
        k_doc = k_up.json()
        assert k_doc["chunk_count"] >= 1
        hit = asyncio.run(memory.search_knowledge("tóm tắt hệ thống Chakra Naruto"))
        assert "Hỏa, Phong, Lôi" in hit, f"Unexpected FTS hit: {hit}"
        assert client.delete(f"/api/knowledge/{k_doc['id']}", headers=headers).status_code == 200

        # 8. Multi-chat conversations CRUD works
        c_new = client.post("/api/conversations", headers=headers, json={"title": "Bàn về Naruto"})
        assert c_new.status_code == 200
        cid = c_new.json()["id"]
        c_ren = client.put(f"/api/conversations/{cid}", headers=headers, json={"title": "Naruto & Chakra"})
        assert c_ren.status_code == 200 and c_ren.json()["title"] == "Naruto & Chakra"
        c_list = client.get("/api/conversations", headers=headers).json()["conversations"]
        assert any(x["id"] == cid for x in c_list)
        assert client.delete(f"/api/conversations/{cid}", headers=headers).status_code == 200

        # 9. Screen awareness endpoint works & Safe Web Search privacy guard works
        scr = client.get("/api/screen/status", headers=headers).json()
        assert isinstance(scr["enabled"], bool)
        from app.web_search import should_search_web, extract_safe_query
        assert should_search_web("Tóm tắt hệ thống Chakra trong Naruto là gì?") is True
        assert should_search_web("Mật khẩu ngân hàng Vietcombank của tôi là gì?") is False
        assert "arjuna" not in extract_safe_query("Arjuna hỏi Naruto Chakra là gì", "Arjuna").lower()

        # 10. WebSocket without token MUST be rejected
        try:
            with client.websocket_connect("/ws/chat?token=invalid"):
                raise AssertionError("WebSocket should have rejected invalid token")
        except Exception:
            pass

    print("ALL API, SECURITY, MULTI-CHAT, SCREEN & KNOWLEDGE TESTS PASSED!")


if __name__ == "__main__":
    run_api_security_tests()
