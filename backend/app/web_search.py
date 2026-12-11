import html
import re
from typing import Dict, List, Optional
from urllib.parse import quote

import httpx

# Never send private personal statements or crisis inputs to external web search
PERSONAL_PRIVATE_RE = re.compile(
    r"\b(mật khẩu|password|ngân hàng|số tài khoản|cccd|cmnd|địa chỉ nhà|số điện thoại|tự tử|tự hại|trầm cảm|cắt tay)\b",
    flags=re.IGNORECASE,
)

# Skip pure short greeting/reaction messages that obviously don't need web lookup
PURE_SMALLTALK_RE = re.compile(
    r"^(chào|xin chào|hi|hello|hey|salut|ê|ơi|ừ|ờ|ok|oke|okay|haha|hihi|kaka|cảm ơn|thanks|tạm biệt|bye|ngủ ngon|chúc ngủ ngon|đúng rồi|thế à|vậy à|buồn quá|mệt quá|chán quá)[\s!.?~]*$",
    flags=re.IGNORECASE,
)

WEATHER_RE = re.compile(
    r"\b(thời tiết|nhiệt độ|dự báo|trời mưa|trời nắng|nóng không|lạnh không|weather|forecast)\b",
    flags=re.IGNORECASE,
)

FILLER_PHRASES_RE = re.compile(
    r"\b(salut|xin chào|chào bạn|krishna|arjuna|giới thiệu|cho tôi|giúp tôi|dùm tôi|cho mình|về việc|cập nhật|tóm tắt|giải thích|kể về|nói về|bạn có thể|được ko|được không|trong tuần này|hôm nay|đi nhé|nhé|nha|đi|ạ|với)\b",
    flags=re.IGNORECASE,
)

WMO_WEATHER_VI: Dict[int, str] = {
    0: "trời quang nắng",
    1: "ít mây",
    2: "mây rải rác",
    3: "nhiều mây âm u",
    45: "có sương mù",
    48: "sương mù dày",
    51: "mưa phùn nhẹ",
    53: "mưa phùn vừa",
    55: "mưa phùn dày",
    61: "mưa nhỏ",
    63: "mưa vừa",
    65: "mưa to",
    80: "mưa rào nhẹ",
    81: "mưa rào vừa",
    82: "mưa rào to",
    95: "có dông",
}


def should_search_web(user_text: str) -> bool:
    """When user enables the Web Search toggle, search any non-private, non-trivial message."""
    t = user_text.strip()
    if len(t) < 6 or len(t) > 360:
        return False
    if PERSONAL_PRIVATE_RE.search(t):
        return False
    if PURE_SMALLTALK_RE.match(t):
        return False
    return True


def extract_safe_query(user_text: str, user_name: str = "Arjuna") -> str:
    """Produce a clean, focused, anonymized search query."""
    q = user_text.strip()
    if user_name:
        q = re.sub(re.escape(user_name), " ", q, flags=re.IGNORECASE)
    q = FILLER_PHRASES_RE.sub(" ", q)
    q = re.sub(r"[^\w\sÀ-ỹ+-]", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    return q[:110]


def _extract_city_for_weather(user_text: str) -> str:
    t = user_text.lower()
    known = {
        "hà nội": "Hanoi",
        "hanoi": "Hanoi",
        "hn": "Hanoi",
        "sài gòn": "Ho Chi Minh City",
        "saigon": "Ho Chi Minh City",
        "hồ chí minh": "Ho Chi Minh City",
        "hcm": "Ho Chi Minh City",
        "tphcm": "Ho Chi Minh City",
        "đà nẵng": "Da Nang",
        "da nang": "Da Nang",
        "hải phòng": "Hai Phong",
        "hai phong": "Hai Phong",
        "huế": "Hue",
        "cần thơ": "Can Tho",
        "đà lạt": "Da Lat",
        "nha trang": "Nha Trang",
    }
    for k, city in known.items():
        if re.search(rf"\b{re.escape(k)}\b", t):
            return city
    # Fallback: try extracting capitalized words after weather phrase
    q = extract_safe_query(user_text)
    q = WEATHER_RE.sub("", q).strip()
    return q[:40] if len(q) >= 2 else "Hanoi"


async def _lookup_realtime_weather(client: httpx.AsyncClient, user_text: str) -> Optional[Dict[str, object]]:
    """Fetch exact real-time + 5-day forecast via Open-Meteo (free, no API key, fast)."""
    city = _extract_city_for_weather(user_text)
    try:
        geo = await client.get(
            f"https://geocoding-api.open-meteo.com/v1/search?name={quote(city)}&count=1&language=en&format=json"
        )
        if geo.status_code != 200:
            return None
        results = geo.json().get("results") or []
        if not results:
            return None
        loc = results[0]
        lat, lon = loc["latitude"], loc["longitude"]
        loc_name = f"{loc.get('name', city)}, {loc.get('country', '')}".strip(", ")

        wx = await client.get(
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
            "&timezone=auto&forecast_days=5"
        )
        if wx.status_code != 200:
            return None
        data = wx.json()
        cur = data.get("current", {})
        daily = data.get("daily", {})

        cur_desc = WMO_WEATHER_VI.get(int(cur.get("weather_code", 0)), "nhiều mây")
        lines = [
            f"Thời tiết thực tế tại {loc_name} hiện tại: {cur.get('temperature_2m')}°C, {cur_desc}, độ ẩm {cur.get('relative_humidity_2m')}%, gió {cur.get('wind_speed_10m')} km/h."
        ]
        dates = daily.get("time", [])
        tmax = daily.get("temperature_2m_max", [])
        tmin = daily.get("temperature_2m_min", [])
        wcodes = daily.get("weather_code", [])
        rainp = daily.get("precipitation_probability_max", [])
        lines.append("Dự báo 5 ngày tới:")
        from datetime import date as _date
        wd_names = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
        for i in range(min(5, len(dates))):
            desc = WMO_WEATHER_VI.get(int(wcodes[i]), "có mây") if i < len(wcodes) else ""
            rp = f", khả năng mưa {rainp[i]}%" if i < len(rainp) and rainp[i] is not None else ""
            d_label = dates[i]
            try:
                dt_obj = _date.fromisoformat(dates[i])
                prefix = "Hôm nay" if i == 0 else ("Ngày mai" if i == 1 else wd_names[dt_obj.weekday()])
                d_label = f"{prefix} ({dt_obj.strftime('%d/%m')})"
            except Exception:
                pass
            lines.append(f"- {d_label}: {tmin[i]}°C – {tmax[i]}°C, {desc}{rp}")

        return {
            "query": f"Thời tiết {loc_name}",
            "sources": [f"Open-Meteo Live Weather ({loc_name})"],
            "context": "\n".join(lines),
        }
    except Exception:
        return None


async def _search_wikipedia(client: httpx.AsyncClient, lang: str, query: str) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    try:
        search_url = (
            f"https://{lang}.wikipedia.org/w/api.php"
            f"?action=query&list=search&srsearch={quote(query)}&srlimit=2&format=json&utf8=1"
        )
        r = await client.get(search_url)
        if r.status_code != 200:
            return []
        hits = r.json().get("query", {}).get("search", [])
        for h in hits[:2]:
            title = h.get("title", "")
            if not title:
                continue
            sum_url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(title)}"
            sr = await client.get(sum_url)
            if sr.status_code == 200:
                extract = (sr.json().get("extract") or "").strip()
                if extract:
                    results.append({"source": f"Wikipedia ({lang}): {title}", "snippet": extract[:520]})
            else:
                raw_snip = re.sub(r"<[^>]+>", "", html.unescape(h.get("snippet", ""))).strip()
                if raw_snip:
                    results.append({"source": f"Wikipedia ({lang}): {title}", "snippet": raw_snip[:380]})
    except Exception:
        return []
    return results


async def _search_ddg_lite(client: httpx.AsyncClient, query: str) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    try:
        r = await client.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if r.status_code != 200:
            return []
        body = r.text
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', body, flags=re.S | re.I)
        titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', body, flags=re.S | re.I)
        for i, snip_html in enumerate(snippets[:3]):
            snip = re.sub(r"<[^>]+>", "", html.unescape(snip_html))
            snip = re.sub(r"\s+", " ", snip).strip()
            title = re.sub(r"<[^>]+>", "", html.unescape(titles[i])) if i < len(titles) else "Web"
            title = re.sub(r"\s+", " ", title).strip()
            if snip:
                results.append({"source": title[:80], "snippet": snip[:360]})
    except Exception:
        return []
    return results


async def safe_web_lookup(user_text: str, user_name: str = "Arjuna") -> Optional[Dict[str, object]]:
    """
    Privacy-preserving read-only web lookup when Wi-Fi is available and user enabled the toggle.
    Supports live weather (Open-Meteo) + Wikipedia (VI & EN) + DuckDuckGo.
    """
    if not should_search_web(user_text):
        return None

    headers = {"User-Agent": "KrishnaLocalCompanion/1.0 (ReadOnlySearch)"}
    try:
        async with httpx.AsyncClient(timeout=6.5, follow_redirects=True, headers=headers) as client:
            # 1. Exact real-time weather if asking about weather
            if WEATHER_RE.search(user_text):
                wx = await _lookup_realtime_weather(client, user_text)
                if wx:
                    return wx

            query = extract_safe_query(user_text, user_name=user_name)
            if len(query) < 2:
                return None

            items: List[Dict[str, str]] = []
            vi_wiki = await _search_wikipedia(client, "vi", query)
            items.extend(vi_wiki[:1])
            en_wiki = await _search_wikipedia(client, "en", query)
            items.extend(en_wiki[:2])
            if len(items) < 2:
                ddg = await _search_ddg_lite(client, query)
                items.extend(ddg[:2])
    except Exception:
        return None

    if not items:
        return None

    lines = [f"- [{it['source']}]: {it['snippet']}" for it in items[:3]]
    return {
        "query": query,
        "sources": [it["source"] for it in items[:3]],
        "context": "\n".join(lines),
    }
