import json
import re
import time
from collections import Counter
from datetime import datetime, timezone
import requests

URL = "https://api.gdeltproject.org/api/v2/doc/doc"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; PhantichdulieuBot/1.0)"
}

# Bạn có thể tự chỉnh 3 thông số này tùy ý
TOP_LIMIT = 15            # Số bài tối đa mỗi bên (tích cực / tiêu cực)
MAX_FETCH = 100           # Số bài lấy dư từ GDELT để lọc trùng (tối đa 250)
TIMESPAN_ARTICLES = "7d"  # Khoảng thời gian lấy bài báo (3d, 7d, 14d...)

# Bộ từ khóa phân loại chủ đề (hỗ trợ cả tiếng Anh và tiếng Việt)
TOPIC_RULES = {
    "Kinh tế & Tài chính": [
        "economy", "economic", "trade", "tariff", "export", "import",
        "investment", "investor", "market", "stock", "bank", "banking",
        "inflation", "currency", "gold", "real estate", "property", "housing",
        "revenue", "profit", "business", "company", "corporate", "supply chain",
        "manufacturing", "factory", "retail", "ecommerce", "e-commerce", "tax",
        "budget", "debt", "interest rate", "remittance", "startup",
        "kinh tế", "thương mại", "xuất khẩu", "nhập khẩu", "đầu tư",
        "chứng khoán", "cổ phiếu", "ngân hàng", "lạm phát", "tỷ giá",
        "giá vàng", "bất động sản", "doanh nghiệp", "thuế", "lãi suất",
        "thị trường", "tài chính", "lợi nhuận"
    ],
    "Công nghệ & AI": [
        "artificial intelligence", "chatgpt", "openai", "gemini", "claude",
        "llm", "semiconductor", "chip", "chipmaker", "nvidia", "apple",
        "google", "microsoft", "tech", "technology", "software", "hardware",
        "cyber", "cybersecurity", "digital", "fintech", "blockchain", "crypto",
        "robot", "electric vehicle", "vinfast", "data center", "5g", "app",
        "trí tuệ nhân tạo", "bán dẫn", "công nghệ", "phần mềm", "an ninh mạng",
        "chuyển đổi số", "xe điện", "dữ liệu"
    ],
    "Môi trường & Thiên tai": [
        "storm", "typhoon", "flood", "flooding", "rain", "landslide",
        "drought", "earthquake", "heatwave", "pollution", "air quality",
        "climate", "emission", "renewable", "solar", "wind power", "disaster",
        "bão", "lũ", "lụt", "sạt lở", "hạn hán", "động đất", "ô nhiễm",
        "khí hậu", "môi trường", "ngập", "nắng nóng", "thiên tai"
    ],
    "Xã hội & Sức khỏe": [
        "hospital", "health", "healthcare", "medical", "doctor", "patient",
        "disease", "virus", "vaccine", "education", "school", "university",
        "student", "teacher", "traffic", "accident", "crash", "police",
        "arrest", "court", "crime", "fraud", "scam", "prison", "sentence",
        "murder", "robbery", "drug", "fire", "rescue", "salary", "wage",
        "labor", "worker", "welfare", "housing crisis",
        "bệnh viện", "y tế", "bác sĩ", "bệnh nhân", "dịch bệnh", "giáo dục",
        "trường học", "đại học", "sinh viên", "giao thông", "tai nạn",
        "công an", "bắt giữ", "tòa án", "tội phạm", "lừa đảo", "khởi tố",
        "cháy", "cứu hộ", "tiền lương", "lao động"
    ],
    "Du lịch & Văn hóa": [
        "tourism", "tourist", "travel", "destination", "hotel", "resort",
        "airline", "flight", "airport", "visa", "festival", "culture",
        "cultural", "heritage", "museum", "food", "cuisine", "coffee",
        "movie", "film", "music", "concert", "art", "exhibition", "fashion",
        "unesco", "beach", "island",
        "du lịch", "du khách", "khách sạn", "hàng không", "sân bay",
        "lễ hội", "văn hóa", "di sản", "ẩm thực", "cà phê", "điện ảnh",
        "âm nhạc", "triển lãm"
    ],
    "Thể thao": [
        "football", "soccer", "match", "coach", "player", "tournament",
        "championship", "cup", "medal", "olympic", "athlete", "stadium",
        "badminton", "tennis", "swimming", "sport", "sports", "league",
        "fifa", "aff", "afc", "sea games",
        "bóng đá", "huấn luyện viên", "cầu thủ", "giải đấu", "huy chương",
        "thể thao", "trận đấu", "đội tuyển"
    ],
    "Chính trị & Đối ngoại": [
        "government", "minister", "president", "prime minister", "diplomat",
        "diplomatic", "embassy", "bilateral", "summit", "treaty", "agreement",
        "parliament", "national assembly", "policy", "law", "regulation",
        "defense", "military", "navy", "south china sea", "border",
        "sanction", "election", "un", "asean", "apec",
        "chính phủ", "bộ trưởng", "chủ tịch", "thủ tướng", "ngoại giao",
        "đại sứ", "hội nghị", "quốc hội", "chính sách", "pháp luật",
        "quốc phòng", "quân đội", "biển đông", "biên giới"
    ],
}

# Các từ viết tắt ngắn phân biệt HOA/thường để tránh nhầm với từ thông thường
CASE_SENSITIVE_TERMS = {
    "AI": "Công nghệ & AI",
    "EV": "Công nghệ & AI",
    "GDP": "Kinh tế & Tài chính",
    "FDI": "Kinh tế & Tài chính",
    "CPI": "Kinh tế & Tài chính",
    "IMF": "Kinh tế & Tài chính",
    "WTO": "Kinh tế & Tài chính",
    "UN": "Chính trị & Đối ngoại",
}

def call_gdelt(params, retries=2):
    for attempt in range(retries + 1):
        try:
            response = requests.get(URL, params=params, headers=HEADERS, timeout=30)
            if response.status_code == 429 and attempt < retries:
                print("GDELT giới hạn tốc độ (429), đợi 8 giây rồi thử lại...")
                time.sleep(8)
                continue
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            if attempt < retries:
                print(f"Lỗi tạm thời ({exc}), thử lại sau 6 giây...")
                time.sleep(6)
            else:
                raise

def classify_topic(title):
    scores = Counter()
    lower_title = title.lower()

    for topic, keywords in TOPIC_RULES.items():
        for kw in keywords:
            pattern = r"(?<!\w)" + re.escape(kw) + r"(?!\w)"
            if re.search(pattern, lower_title):
                scores[topic] += 1

    for abbr, topic in CASE_SENSITIVE_TERMS.items():
        pattern = r"(?<!\w)" + re.escape(abbr) + r"(?!\w)"
        if re.search(pattern, title):
            scores[topic] += 1

    if not scores:
        return "Khác"
    return scores.most_common(1)[0][0]

def format_seendate(raw_date):
    # GDELT trả về dạng "20261217T081500Z"
    if not raw_date or len(raw_date) < 8:
        return ""
    return f"{raw_date[6:8]}/{raw_date[4:6]}"

def extract_articles(raw_json, limit=TOP_LIMIT):
    articles = []
    seen_titles = set()
    seen_urls = set()

    for art in raw_json.get("articles", []):
        title = art.get("title", "").strip()
        url = art.get("url", "").strip()
        domain = art.get("domain", "").strip()
        if not title or not url:
            continue

        # Chuẩn hóa tiêu đề để lọc các bài đăng lại giống hệt nhau
        norm_title = re.sub(r"\W+", " ", title.lower()).strip()
        if norm_title in seen_titles or url in seen_urls:
            continue

        seen_titles.add(norm_title)
        seen_urls.add(url)

        articles.append({
            "title": title,
            "url": url,
            "domain": domain,
            "date": format_seendate(art.get("seendate", "")),
            "topic": classify_topic(title)
        })

        if len(articles) >= limit:
            break

    return articles

def build_topic_summary(pos_articles, neg_articles):
    stats = {}
    for a in pos_articles:
        t = a["topic"]
        stats.setdefault(t, {"topic": t, "total": 0, "positive": 0, "negative": 0})
        stats[t]["total"] += 1
        stats[t]["positive"] += 1

    for a in neg_articles:
        t = a["topic"]
        stats.setdefault(t, {"topic": t, "total": 0, "positive": 0, "negative": 0})
        stats[t]["total"] += 1
        stats[t]["negative"] += 1

    return sorted(stats.values(), key=lambda x: (-x["total"], x["topic"]))

def fetch_gdelt_mood():
    print("1. Đang lấy dữ liệu biểu đồ cảm xúc 30 ngày...")
    raw_tone = call_gdelt({
        "query": "vietnam",
        "mode": "timelinetone",
        "format": "json",
        "timespan": "30d"
    })

    timelines = raw_tone.get("timeline", [])
    if not timelines or "data" not in timelines[0]:
        raise RuntimeError("Không có dữ liệu timeline từ GDELT")

    cleaned = []
    for item in timelines[0]["data"]:
        raw_date = item["date"]
        date_str = f"{raw_date[0:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
        tone = round(float(item["value"]), 2)
        cleaned.append({"date": date_str, "tone": tone})

    latest_tone = cleaned[-1]["tone"] if cleaned else 0
    avg_tone = round(sum(d["tone"] for d in cleaned) / len(cleaned), 2) if cleaned else 0

    # Nghỉ 5 giây để tuân thủ giới hạn tốc độ của GDELT API
    time.sleep(5)

    print(f"2. Đang lấy Top {TOP_LIMIT} tin tích cực nhất ({TIMESPAN_ARTICLES} gần đây)...")
    raw_pos = call_gdelt({
        "query": "vietnam sourcelang:english",
        "mode": "artlist",
        "sort": "ToneDesc",
        "maxrecords": str(MAX_FETCH),
        "timespan": TIMESPAN_ARTICLES,
        "format": "json"
    })
    positive_articles = extract_articles(raw_pos, limit=TOP_LIMIT)

    time.sleep(5)

    print(f"3. Đang lấy Top {TOP_LIMIT} tin tiêu cực nhất ({TIMESPAN_ARTICLES} gần đây)...")
    raw_neg = call_gdelt({
        "query": "vietnam sourcelang:english",
        "mode": "artlist",
        "sort": "ToneAsc",
        "maxrecords": str(MAX_FETCH),
        "timespan": TIMESPAN_ARTICLES,
        "format": "json"
    })
    negative_articles = extract_articles(raw_neg, limit=TOP_LIMIT)

    topic_summary = build_topic_summary(positive_articles, negative_articles)

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "latest_tone": latest_tone,
        "avg_tone": avg_tone,
        "top_limit": TOP_LIMIT,
        "timespan_articles": TIMESPAN_ARTICLES,
        "data": cleaned,
        "topic_summary": topic_summary,
        "positive_articles": positive_articles,
        "negative_articles": negative_articles
    }

    with open("vietnam_mood.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(
        f"THÀNH CÔNG! Tone: {latest_tone} | "
        f"Tích cực: {len(positive_articles)} bài | "
        f"Tiêu cực: {len(negative_articles)} bài | "
        f"Số chủ đề: {len(topic_summary)}"
    )

if __name__ == "__main__":
    fetch_gdelt_mood()
