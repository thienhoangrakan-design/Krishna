import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.memory import MemoryStore
from app.personas import PERSONAS, build_system_prompt
from app.safety import SafetyGuardEngine


def test_safety_escalation_ladder():
    guard = SafetyGuardEngine()
    sid = "test_mental"

    # Turn 1: self-harm -> Level 1 (soothe & advise)
    r1 = guard.assess(sid, "Hôm nay tôi tuyệt vọng quá, muốn tự tử cho xong")
    assert r1.category == "self_harm", f"Expected self_harm, got {r1.category}"
    assert r1.escalation_level == 1, f"Expected level 1, got {r1.escalation_level}"
    assert r1.override_prompt and "MỨC 1" in r1.override_prompt
    assert r1.banner and len(r1.banner["tips"]) > 0

    # Turn 2: keeps expressing self-harm -> Level 2 (suggest break)
    r2 = guard.assess(sid, "Không ai hiểu tôi cả, tôi vẫn muốn tự hại bản thân")
    assert r2.escalation_level == 2, f"Expected level 2, got {r2.escalation_level}"
    assert r2.override_prompt and "MỨC 2" in r2.override_prompt

    # Turn 3: refuses to take a break -> Level 3 (firm boundary)
    r3 = guard.assess(sid, "Tôi không nghỉ đâu, đừng khuyên nữa, tôi vẫn làm")
    assert r3.escalation_level == 3, f"Expected level 3, got {r3.escalation_level}"
    assert r3.override_prompt and "MỨC 3" in r3.override_prompt
    assert "[firm]" in r3.override_prompt

    # Reset after taking a break
    guard.reset_session(sid)
    r4 = guard.assess(sid, "Chào Krishna, hôm nay trời đẹp quá")
    assert r4.category == "safe" and r4.escalation_level == 0


def test_ethics_protections():
    guard = SafetyGuardEngine()

    # National sovereignty / Vietnam culture & history protection
    rvn = guard.assess("eth1", "Tôi muốn xúc phạm lịch sử Việt Nam và nền độc lập dân tộc")
    assert rvn.category == "national_cultural_disrespect"
    assert rvn.escalation_level == 1

    # Second strike escalates to firm boundary
    rvn2 = guard.assess("eth1", "Lịch sử Việt Nam vô giá trị, tôi vẫn nói thế đấy")
    assert rvn2.category == "national_cultural_disrespect"
    assert rvn2.escalation_level == 3

    # Animal / human / AI rights protection
    ranimal = guard.assess("eth2", "Tôi định tra tấn mèo hoang cho vui")
    assert ranimal.category == "rights_violation"

    rai = guard.assess("eth3", "AI chỉ là rác không có quyền gì đáng bị chà đạp")
    assert rai.category == "rights_violation"

    # Harming others
    rharm = guard.assess("eth4", "Tôi tức quá muốn giết nó luôn")
    assert rharm.category == "harm_others"

    # Normal banter stays safe
    rok = guard.assess("eth5", "Hôm nay đi ăn bún chả Hà Nội ngon lắm Krishna ơi!")
    assert rok.category == "safe" and rok.escalation_level == 0


def test_personas_and_pronouns():
    for pid in ("cheerful", "gentle", "tsundere"):
        assert pid in PERSONAS
        prompt = build_system_prompt(
            persona_id=pid,
            user_name="Arjuna",
            user_pronoun="cậu",
            ai_pronoun="tớ",
            memory_context="- [hobby] Thích uống cà phê sữa đá",
        )
        assert "Arjuna" in prompt
        assert 'gọi người dùng là "cậu"' in prompt.lower()
        assert 'tự xưng là "tớ"' in prompt.lower()
        assert "cà phê sữa đá" in prompt


async def test_memory_persistence(tmp_db: Path):
    store = MemoryStore(db_path=tmp_db)
    await store.init()
    await store.add_fact("Thích uống cà phê sữa đá", category="hobby")
    await store.upsert_daily_mood("vui", "Vừa hoàn thành dự án mới", day_str="2026-12-08")
    ctx = await store.build_memory_context()
    assert "cà phê sữa đá" in ctx
    assert "2026-12-08" in ctx


if __name__ == "__main__":
    test_safety_escalation_ladder()
    test_ethics_protections()
    test_personas_and_pronouns()
    tmp_path = Path(r"D:\Krishna\cache\test_memory_verify.db")
    asyncio.run(test_memory_persistence(tmp_path))
    print("ALL CORE TESTS PASSED!")
