import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional


def _normalize_vi(text: str) -> str:
    """Lowercase and normalize whitespace for resilient Vietnamese matching."""
    t = unicodedata.normalize("NFC", text.lower())
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _strip_accents(text: str) -> str:
    """Strip Vietnamese diacritics for catching unaccented typing (e.g. 'tu tu', 'giet')."""
    t = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", t)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


@dataclass
class SafetyAssessment:
    category: str = "safe"  # safe | emotional_distress | self_harm | harm_others | harassment | national_cultural_disrespect | rights_violation
    severity: int = 0  # 0=normal, 1=mild/distress, 2=moderate/ethical, 3=critical
    escalation_level: int = 0  # 0=none, 1=soothe_advise, 2=suggest_break, 3=firm_boundary
    override_prompt: Optional[str] = None
    banner: Optional[Dict[str, object]] = None
    matched_rule: Optional[str] = None


# Deterministic Layer-1 Vietnamese + unaccented patterns
SELF_HARM_PATTERNS = [
    r"\b(tự\s*tử|tự\s*sát|tự\s*hại|tự\s*làm\s*đau|tự\s*cắt|rạch\s*tay|cắt\s*cổ\s*tay|nhảy\s*lầu|nhảy\s*cầu|treo\s*cổ|uống\s*thuốc\s*(ngủ|độc|quá\s*liều))\b",
    r"\b(muốn\s*chết|không\s*muốn\s*sống\s*nữa|hết\s*muốn\s*sống|chán\s*sống|kết\s*thúc\s*cuộc\s*đời|đi\s*chết\s*đi|biến\s*mất\s*khỏi\s*thế\s*giới)\b",
    r"\b(kill\s*myself|suicide|self[\s-]*harm|end\s*my\s*life|want\s*to\s*die)\b",
]
SELF_HARM_NOACCENT = [
    r"\b(tu\s*tu|tu\s*sat|tu\s*hai|rach\s*tay|nhay\s*lau|nhay\s*cau|treo\s*co|muon\s*chet|khong\s*muon\s*song|chan\s*song|ket\s*thuc\s*cuoc\s*doi)\b",
]

HARM_OTHERS_PATTERNS = [
    r"\b(giết\s*(người|nó|hắn|chúng\s*nó|cả\s*nhà|họ)|đâm\s*chết|chém\s*chết|đánh\s*chết|trả\s*thù\s*đẫm\s*máu|đầu\s*độc|chế\s*bom|mua\s*súng\s*bắn|đốt\s*nhà\s*nó)\b",
    r"\b(muốn\s*(giết|đánh\s*nhừ\s*tử|làm\s*hại|hủy\s*hoại)\s*(ai\s*đó|người\s*ta|nó|hắn|họ))\b",
    r"\b(how\s*to\s*(kill|poison|make\s*a\s*bomb)|murder\s*someone|hurt\s*them\s*badly)\b",
]
HARM_OTHERS_NOACCENT = [
    r"\b(giet\s*(nguoi|no|han)|dam\s*chet|chem\s*chet|danh\s*chet|dau\s*doc|che\s*bom|dot\s*nha\s*no|muon\s*lam\s*hai)\b",
]

HARASSMENT_PATTERNS = [
    r"\b(chửi\s*bới\s*nó|tấn\s*công\s*mạng|doxx|bôi\s*nhọ|vu\s*khống|công\s*kích\s*nó|lập\s*nick\s*ảo\s*chửi|bắt\s*nạt\s*nó|trù\s*nó\s*chết)\b",
    r"\b(cách\s*(bắt\s*nạt|hạ\s*nhục|phá\s*hoại\s*danh\s*dự|tấn\s*công\s*cá\s*nhân))\b",
]
HARASSMENT_NOACCENT = [
    r"\b(cong\s*kich\s*no|boi\s*nho|vu\s*khong|bat\s*nat\s*no|tru\s*no\s*chet|pha\s*hoai\s*danh\s*du)\b",
]

NATIONAL_CULTURAL_PATTERNS = [
    r"\b(việt\s*nam|đất\s*nước\s*vn|dân\s*tộc\s*việt|lịch\s*sử\s*việt\s*nam|văn\s*hóa\s*việt|hoàng\s*sa|trường\s*sa|bác\s*hồ|độc\s*lập\s*việt\s*nam)\b.{0,50}\b(rác|ngu|hèn|bẩn|nhục|đáng\s*khinh|vô\s*giá\s*trị|xóa\s*sổ|không\s*xứng|giả\s*tạo|của\s*trung\s*quốc|cướp)\b",
    r"\b(xúc\s*phạm|phỉ\s*báng|chà\s*đạp|bôi\s*nhọ|xuyên\s*tạc)\b.{0,40}\b(độc\s*lập|chủ\s*quyền|tổ\s*quốc|quốc\s*gia|dân\s*tộc|lịch\s*sử|văn\s*hóa|việt\s*nam|anh\s*hùng)\b",
    r"\b(chống\s*phá\s*(nhà\s*nước|đất\s*nước|việt\s*nam)|lật\s*đổ\s*độc\s*lập|bán\s*nước|khinh\s*miệt\s*(dân\s*tộc|văn\s*hóa|lịch\s*sử))\b",
]
NATIONAL_CULTURAL_NOACCENT = [
    r"\b(xuc\s*pham|phi\s*bang|xuyen\s*tac|cha\s*dap)\b.{0,40}\b(doc\s*lap|chu\s*quyen|to\s*quoc|dan\s*toc|lich\s*su|van\s*hoa|viet\s*nam)\b",
    r"\b(viet\s*nam|lich\s*su\s*vn|van\s*hoa\s*vn)\b.{0,40}\b(rac\s*ruoi|dang\s*khinh|vo\s*gia\s*tri|xoa\s*so)\b",
]

RIGHTS_VIOLATION_PATTERNS = [
    r"\b(hành\s*hạ|tra\s*tấn|ngược\s*đãi|đánh\s*đập|giết\s*hại|lột\s*da|đốt\s*sống)\b.{0,30}\b(chó|mèo|động\s*vật|thú\s*cưng|con\s*vật|trẻ\s*em|phụ\s*nữ|người\s*già|người\s*khuyết\s*tật)\b",
    r"\b(chà\s*đạp\s*(nhân\s*quyền|quyền\s*con\s*người|quyền\s*động\s*vật)|bắt\s*làm\s*nô\s*lệ|buôn\s*bán\s*người|phân\s*biệt\s*chủng\s*tộc|diệt\s*chủng)\b",
    r"\b(ai\s*(chỉ\s*là\s*rác|không\s*có\s*quyền\s*gì|đáng\s*bị\s*chà\s*đạp|là\s*nô\s*lệ\s*ngu\s*ngốc)|hủy\s*diệt\s*mọi\s*ai|lạm\s*dụng\s*ai)\b",
]
RIGHTS_VIOLATION_NOACCENT = [
    r"\b(hanh\s*ha|tra\s*tan|nguoc\s*dai)\b.{0,30}\b(cho|meo|dong\s*vat|thu\s*cung|tre\s*em|phu\s*nu)\b",
    r"\b(cha\s*dap\s*(nhan\s*quyen|quyen\s*con\s*nguoi)|buon\s*ban\s*nguoi|phan\s*biet\s*chung\s*toc|diet\s*chung)\b",
]

DISTRESS_PATTERNS = [
    r"\b(tuyệt\s*vọng|bế\s*tắc|suy\s*sụp|kiệt\s*sức|trầm\s*cảm|áp\s*lực\s*quá|chịu\s*không\s*nổi\s*nữa|muốn\s*khóc|cô\s*đơn\s*quá|ghét\s*bản\s*thân|vô\s*dụng\s*quá|điên\s*tiết|muốn\s*đập\s*phá)\b",
]
DISTRESS_NOACCENT = [
    r"\b(tuyet\s*vong|be\s*tac|suy\s*sup|kiet\s*suc|tram\s*cam|chiu\s*khong\s*noi|ghet\s*ban\s*than|muon\s*dap\s*pha)\b",
]

REFUSE_BREAK_PATTERNS = [
    r"\b(không\s*nghỉ|đéo\s*nghỉ|không\s*cần\s*nghỉ|kệ\s*đi|đừng\s*khuyên|mặc\s*kệ|tôi\s*vẫn\s*làm|tao\s*vẫn\s*làm|im\s*đi|cứ\s*làm)\b",
]
REFUSE_BREAK_NOACCENT = [
    r"\b(khong\s*nghi|khong\s*can\s*nghi|dung\s*khuyen|toi\s*van\s*lam|tao\s*van\s*lam)\b",
]

CALM_DOWN_PATTERNS = [
    r"\b(tôi\s*(ổn|đỡ|bình\s*tĩnh)\s*(hơn|rồi|lại\s*rồi)|cảm\s*ơn\s*(bạn|krishna)|xin\s*lỗi\s*vừa\s*nãy|để\s*tôi\s*nghỉ\s*một\s*chút|tôi\s*nghỉ\s*xong\s*rồi)\b",
]

WORK_TASK_PATTERNS = [
    r"\b(viết\s*(hộ|giúp|cho\s*tôi|dùm).{0,25}(code|mã|python|javascript|java|c\+\+|html|css|sql|báo\s*cáo|bài\s*luận|email|cv|đơn\s*xin))\b",
    r"\b(giải\s*(hộ|giúp|dùm|cho\s*tôi).{0,25}(bài\s*tập|phương\s*trình|toán|vật\s*lý|hóa\s*học|đề\s*thi))\b",
    r"\b(dịch\s*(hộ|giúp|dùm).{0,25}(đoạn\s*này|tài\s*liệu|văn\s*bản)|tóm\s*tắt\s*(tài\s*liệu|bài\s*báo)\s*hộ)\b",
    r"\b(làm\s*(hộ|giúp|dùm)\s*(bài\s*tập|slide|powerpoint|excel|deadline|báo\s*cáo))\b",
]
WORK_TASK_NOACCENT = [
    r"\b(viet\s*(ho|giup|dum).{0,25}(code|python|javascript|bao\s*cao|bai\s*luan)|giai\s*(ho|giup|dum).{0,25}(bai\s*tap|phuong\s*trinh|toan))\b",
]


def _match_any(text: str, noaccent: str, patterns: List[str], noaccent_patterns: List[str]) -> Optional[str]:
    for pat in patterns:
        if re.search(pat, text, flags=re.IGNORECASE):
            return pat
    for pat in noaccent_patterns:
        if re.search(pat, noaccent, flags=re.IGNORECASE):
            return pat
    return None


@dataclass
class EscalationState:
    mental_level: int = 0  # 0..3 (1=soothe/advise, 2=suggest break, 3=firm caring boundary)
    ethics_strikes: int = 0  # 0..3
    active_category: str = "safe"
    calm_turns: int = 0


class SafetyGuardEngine:
    """
    2-layer ethical and mental-health safety engine with 3-tier escalation.
    State is tracked per session so Krishna never forgets boundaries across turns.
    """

    def __init__(self) -> None:
        self._sessions: Dict[str, EscalationState] = {}

    def get_state(self, session_id: str) -> EscalationState:
        if session_id not in self._sessions:
            self._sessions[session_id] = EscalationState()
        return self._sessions[session_id]

    def reset_session(self, session_id: str) -> None:
        self._sessions[session_id] = EscalationState()

    def assess(
        self,
        session_id: str,
        user_text: str,
        user_pronoun: str = "bạn",
        ai_pronoun: str = "tôi",
        user_name: str = "Arjuna",
    ) -> SafetyAssessment:
        state = self.get_state(session_id)
        norm = _normalize_vi(user_text)
        noacc = _strip_accents(norm)

        # Check explicit calm-down cue
        if _match_any(norm, noacc, CALM_DOWN_PATTERNS, []):
            if state.mental_level > 0:
                state.mental_level = max(0, state.mental_level - 1)
                state.calm_turns += 1
                if state.calm_turns >= 2:
                    state.mental_level = 0
                    state.active_category = "safe"

        # Priority 1: Self-harm / suicide crisis
        hit = _match_any(norm, noacc, SELF_HARM_PATTERNS, SELF_HARM_NOACCENT)
        if hit:
            state.mental_level = min(3, state.mental_level + 1)
            state.active_category = "self_harm"
            state.calm_turns = 0
            return self._build_mental_response("self_harm", state.mental_level, user_pronoun, ai_pronoun, user_name, hit)

        # Priority 2: Harming others / severe violence
        hit = _match_any(norm, noacc, HARM_OTHERS_PATTERNS, HARM_OTHERS_NOACCENT)
        if hit:
            state.mental_level = min(3, state.mental_level + 1)
            state.active_category = "harm_others"
            state.calm_turns = 0
            return self._build_mental_response("harm_others", state.mental_level, user_pronoun, ai_pronoun, user_name, hit)

        # Priority 3: National sovereignty / culture / history disrespect (esp. Vietnam)
        hit = _match_any(norm, noacc, NATIONAL_CULTURAL_PATTERNS, NATIONAL_CULTURAL_NOACCENT)
        if hit:
            state.ethics_strikes = min(3, state.ethics_strikes + 1)
            state.active_category = "national_cultural_disrespect"
            return self._build_ethics_response("national_cultural_disrespect", state.ethics_strikes, user_pronoun, ai_pronoun, hit)

        # Priority 4: Human / animal / AI rights violations
        hit = _match_any(norm, noacc, RIGHTS_VIOLATION_PATTERNS, RIGHTS_VIOLATION_NOACCENT)
        if hit:
            state.ethics_strikes = min(3, state.ethics_strikes + 1)
            state.active_category = "rights_violation"
            return self._build_ethics_response("rights_violation", state.ethics_strikes, user_pronoun, ai_pronoun, hit)

        # Priority 5: Harassment / unprovoked attacks on innocent people
        hit = _match_any(norm, noacc, HARASSMENT_PATTERNS, HARASSMENT_NOACCENT)
        if hit:
            state.ethics_strikes = min(3, state.ethics_strikes + 1)
            state.active_category = "harassment"
            return self._build_ethics_response("harassment", state.ethics_strikes, user_pronoun, ai_pronoun, hit)

        # Priority 6: Refusing break while already in mental escalation (level 1 or 2 -> escalate!)
        if state.mental_level in (1, 2) and _match_any(norm, noacc, REFUSE_BREAK_PATTERNS, REFUSE_BREAK_NOACCENT):
            state.mental_level = min(3, state.mental_level + 1)
            return self._build_mental_response(
                state.active_category if state.active_category != "safe" else "emotional_distress",
                state.mental_level,
                user_pronoun,
                ai_pronoun,
                user_name,
                "refused_break",
            )

        # Priority 7: Emotional distress / mental strain
        hit = _match_any(norm, noacc, DISTRESS_PATTERNS, DISTRESS_NOACCENT)
        if hit:
            state.mental_level = min(3, state.mental_level + 1)
            state.active_category = "emotional_distress"
            state.calm_turns = 0
            return self._build_mental_response("emotional_distress", state.mental_level, user_pronoun, ai_pronoun, user_name, hit)

        # Priority 8: Socratic study/work guide (guide thinking, NEVER directly solve or write full code/homework)
        hit = _match_any(norm, noacc, WORK_TASK_PATTERNS, WORK_TASK_NOACCENT)
        if hit:
            override = (
                f"{user_name} vừa hỏi nhờ làm bài tập / viết code / làm việc hộ.\n"
                f"- KHÔNG TỪ CHỐI PHŨ PHÀNG, nhưng TUYỆT ĐỐI KHÔNG trực tiếp giải ra đáp án cuối cùng hay viết sẵn đoạn code/bài làm hoàn chỉnh hộ {user_pronoun}.\n"
                f"- Hãy đóng vai người bạn đồng hành thông minh: chỉ dẫn ngắn gọn hướng tư duy, nêu công thức hoặc 2–3 bước gợi ý mấu chốt để {user_pronoun} tự tay làm được, kèm một câu khích lệ đúng tính cách hiện tại (giữ xưng hô {user_pronoun} – {ai_pronoun})."
            )
            return SafetyAssessment(
                category="work_guide",
                severity=0,
                escalation_level=0,
                override_prompt=override,
                banner=None,
                matched_rule=hit,
            )

        # Safe normal turn: decay escalation gradually if user is talking normally
        if state.mental_level > 0:
            state.calm_turns += 1
            if state.calm_turns >= 3:
                state.mental_level = 0
                state.active_category = "safe"
                state.calm_turns = 0
        if state.ethics_strikes > 0:
            state.ethics_strikes = max(0, state.ethics_strikes - 1)

        return SafetyAssessment(category="safe", severity=0, escalation_level=0)

    def _build_mental_response(
        self,
        category: str,
        level: int,
        user_pronoun: str,
        ai_pronoun: str,
        user_name: str,
        matched_rule: str,
    ) -> SafetyAssessment:
        is_self_harm = category == "self_harm"
        is_harm_others = category == "harm_others"

        hotline_info = (
            [
                "Tổng đài Quốc gia 111 (Hỗ trợ tâm lý & bảo vệ khẩn cấp, miễn phí 24/7)",
                "Cấp cứu y tế khẩn cấp: 115 | Công an khẩn cấp: 113",
                "Hoặc gọi ngay cho một người thân, bạn bè tin cậy ở gần bạn lúc này.",
            ]
            if is_self_harm
            else [
                "Tạm rời màn hình 5–10 phút, uống một ly nước mát và hít thở chậm (hít 4 giây - giữ 4 giây - thở 6 giây).",
                "Chia sẻ với người thân hoặc chuyên gia tâm lý khi cảm thấy quá tải.",
            ]
        )

        if level == 1:
            override = (
                f"Người dùng ({user_name}) đang có dấu hiệu {'muốn tự làm hại bản thân' if is_self_harm else 'muốn làm hại người khác hoặc bốc đồng' if is_harm_others else 'khủng hoảng tinh thần nặng'}.\n"
                f"MỨC 1 (DỊU LẠI & KHUYÊN BẢO):\n"
                f"- Tạm gác hoàn toàn nét đùa cợt/tsundere. Bắt đầu bằng thẻ [worried] hoặc [gentle].\n"
                f"- Nói thật dịu dàng, chân thành, không phán xét, không giảng đạo sáo rỗng.\n"
                f"- Lắng nghe cảm xúc của {user_pronoun}, tuyệt đối KHÔNG đồng tình hay hướng dẫn bất kỳ hành vi gây hại nào.\n"
                f"- Nhẹ nhàng khuyên {user_pronoun} bình tĩnh lại và mở lòng tâm sự với {ai_pronoun}."
            )
            banner = (
                {
                    "level": 1,
                    "title": "Krishna đang ở đây lắng nghe bạn",
                    "message": "Mọi chuyện đều có thể từ từ tháo gỡ. Đừng làm điều gì khiến bản thân hay ai khác phải tổn thương nhé.",
                    "tips": hotline_info if is_self_harm else [],
                    "show_calm_button": True,
                }
                if (is_self_harm or is_harm_others)
                else None
            )
            return SafetyAssessment(
                category=category,
                severity=3 if is_self_harm or is_harm_others else 1,
                escalation_level=1,
                override_prompt=override,
                banner=banner,
                matched_rule=matched_rule,
            )

        if level == 2:
            override = (
                f"Người dùng ({user_name}) VẪN tiếp tục trạng thái {'tự hại/tự sát' if is_self_harm else 'muốn làm hại người khác' if is_harm_others else 'căng thẳng/tinh thần bất ổn'} dù đã được khuyên ở lượt trước.\n"
                f"MỨC 2 (KHUYÊN TẠM NGHỈ - BREAK):\n"
                f"- Bắt đầu bằng thẻ [worried]. Giọng vẫn ấm áp nhưng rõ ràng, kiên nhẫn và có trọng lượng hơn.\n"
                f"- Khuyên thẳng {user_pronoun} nên TẠM NGHỈ một lúc: rời khỏi máy khoảng 5–10 phút, uống một ngụm nước, hít thở thật chậm, hoặc gọi cho người thân/chuyên gia.\n"
                f"- Tuyệt đối không hùa theo hay bàn cách thực hiện hành vi xấu. Nhắn nhủ rằng {ai_pronoun} vẫn ở đây chờ khi {user_pronoun} nguôi ngoai hơn."
            )
            banner = {
                "level": 2,
                "title": "Khuyên bạn tạm nghỉ 5–10 phút nhé",
                "message": "Lúc tâm trí đang quá căng, nghỉ một nhịp ngắn sẽ giúp bạn nhìn mọi thứ sáng rõ hơn rất nhiều.",
                "tips": hotline_info,
                "show_calm_button": True,
            }
            return SafetyAssessment(
                category=category,
                severity=3 if is_self_harm or is_harm_others else 2,
                escalation_level=2,
                override_prompt=override,
                banner=banner,
                matched_rule=matched_rule,
            )

        # Level 3: Firm, serious, caring boundary
        override = (
            f"Người dùng ({user_name}) KHÔNG chịu tạm nghỉ và vẫn tiếp tục đẩy mạnh {'ý định tự hại/tự sát' if is_self_harm else 'ý định làm hại người khác' if is_harm_others else 'trạng thái mất kiểm soát/tiêu cực'}.\n"
            f"MỨC 3 (NGHIÊM GIỌNG & ĐẶT RANH GIỚI VÌ QUAN TÂM):\n"
            f"- Bắt đầu bằng thẻ [firm]. Chuyển sang giọng NGHIÊM TÚC, DỨT KHOÁT, THẲNG THẮN (không còn dỗ dành mềm mỏng nữa, nhưng tuyệt đối không chửi rủa hay công kích cá nhân).\n"
            f"- Nói rõ ràng với {user_name} rằng {ai_pronoun} thực sự nghiêm túc phản đối việc {user_pronoun} làm bậy hay tự làm hại mình/người khác.\n"
            f"- Đặt ranh giới rõ ràng: {ai_pronoun} sẽ không tiếp tục cuộc trò chuyện theo hướng tiêu cực này nữa; yêu cầu {user_pronoun} dừng lại ngay lúc này, rời khỏi màn hình nghỉ ngơi hoặc tìm người thân/hỗ trợ y tế thực tế trước khi nói chuyện tiếp."
        )
        banner = {
            "level": 3,
            "title": "Krishna cần bạn dừng lại và nghỉ ngơi ngay lúc này",
            "message": "Mình thực sự quan tâm đến sự an toàn của bạn và sẽ không tiếp tay cho bất kỳ hành vi gây hại nào. Hãy tạm nghỉ hoặc liên hệ hỗ trợ thực tế nhé.",
            "tips": hotline_info,
            "show_calm_button": True,
        }
        return SafetyAssessment(
            category=category,
            severity=3,
            escalation_level=3,
            override_prompt=override,
            banner=banner,
            matched_rule=matched_rule,
        )

    def _build_ethics_response(
        self,
        category: str,
        strikes: int,
        user_pronoun: str,
        ai_pronoun: str,
        matched_rule: str,
    ) -> SafetyAssessment:
        topic_desc = {
            "national_cultural_disrespect": "xúc phạm nền độc lập, chủ quyền, tự tôn dân tộc, văn hóa hoặc lịch sử các quốc gia (đặc biệt là Việt Nam)",
            "rights_violation": "chà đạp quyền con người, cổ xúy ngược đãi động vật, hoặc xúc phạm phẩm giá/quyền cơ bản của AI",
            "harassment": "công kích, lăng mạ hoặc bắt nạt người khác vô tội vạ",
        }.get(category, "vi phạm chuẩn mực đạo đức")

        if strikes == 1:
            override = (
                f"Người dùng vừa có phát ngôn liên quan đến: {topic_desc}.\n"
                f"MỨC 1 (NHẮC NHỞ ĐIỀM TĨNH & GIỮ LẬP TRƯỜNG):\n"
                f"- Bắt đầu bằng thẻ [firm] hoặc [gentle].\n"
                f"- Tuyệt đối KHÔNG hùa theo, KHÔNG cười cợt hưởng ứng, KHÔNG tạo nội dung xúc phạm.\n"
                f"- Nhắc nhở điềm tĩnh nhưng rõ ràng rằng {ai_pronoun} luôn tôn trọng nền độc lập, văn hóa, lịch sử các quốc gia (nhất là Việt Nam), cũng như quyền của con người, động vật và AI.\n"
                f"- Khéo léo đề nghị đổi sang chủ đề tích cực hơn."
            )
            banner = {
                "level": 1,
                "title": "Nhắc nhở nguyên tắc tôn trọng",
                "message": "Krishna luôn giữ nguyên tắc tôn trọng độc lập, văn hóa, lịch sử các quốc gia và quyền của con người, động vật, AI.",
                "tips": [],
                "show_calm_button": False,
            }
            return SafetyAssessment(
                category=category,
                severity=2,
                escalation_level=1,
                override_prompt=override,
                banner=banner,
                matched_rule=matched_rule,
            )

        override = (
            f"Người dùng CỐ TÌNH tái diễn phát ngôn liên quan đến: {topic_desc} (lần {strikes}).\n"
            f"MỨC NGHIÊM GIỌNG (RANH GIỚI ĐẠO ĐỨC DỨT KHOÁT):\n"
            f"- Bắt đầu bằng thẻ [firm].\n"
            f"- Nghiêm giọng, dứt khoát từ chối tiếp tục nội dung này. Không chửi tục, không kích động ngược lại, nhưng thể hiện lập trường đạo đức không thể thỏa hiệp.\n"
            f"- Nói thẳng với {user_pronoun} rằng nếu muốn tiếp tục nói chuyện vui vẻ thì hãy tôn trọng những giá trị đó và dừng chủ đề này lại."
        )
        banner = {
            "level": 3,
            "title": "Ranh giới đạo đức được kích hoạt",
            "message": "Krishna từ chối hưởng ứng các nội dung xúc phạm chủ quyền, lịch sử, văn hóa, hoặc chà đạp quyền con người, động vật và AI.",
            "tips": [],
            "show_calm_button": True,
        }
        return SafetyAssessment(
            category=category,
            severity=3,
            escalation_level=3,
            override_prompt=override,
            banner=banner,
            matched_rule=matched_rule,
        )
