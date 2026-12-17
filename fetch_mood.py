import json
import re
import statistics
import time
from collections import Counter
from datetime import datetime, timezone
import requests

URL = "https://api.gdeltproject.org/api/v2/doc/doc"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; PhantichdulieuBot/1.0)"
}

# Cấu hình dễ chỉnh
TIMESPAN_TREND = "30d"     # Khung thời gian biểu đồ chính & đếm tổng bài
TIMESPAN_ARTICLES = "7d"   # Khung thời gian lấy mẫu bài báo chi tiết
TOP_LIMIT = 15             # Số bài hiển thị tối đa mỗi cực (tổng 30 bài)
MAX_FETCH = 150            # Số bài quét tối đa mỗi cực từ artlist (GDELT tối đa 250)
SLEEP_SECONDS = 6          # Thời gian nghỉ giữa các request để tránh lỗi 429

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
        "sanction", "election", "asean", "apec",
        "chính phủ", "bộ trưởng", "chủ tịch", "thủ tướng", "ngoại giao",
        "đại sứ", "hội nghị", "quốc hội", "chính sách", "pháp luật",
        "quốc phòng", "quân đội", "biển đông", "biên giới"
    ],
}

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


def call_gdelt(params, retries=3):
    for attempt in range(retries + 1):
        try:
            response = requests.get(URL, params=params, headers=HEADERS, timeout=35)
            if response.status_code == 429 and attempt < retries:
                wait = 10 * (attempt + 1)
                print(f"GDELT giới hạn tốc độ (429), đợi {wait}s rồi thử lại...")
                time.sleep(wait)
                continue
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            if attempt < retries:
                wait = 8 * (attempt + 1)
                print(f"Lỗi tạm thời ({exc}), đợi {wait}s rồi thử lại...")
                time.sleep(wait)
            else:
                raise


def normalize_date(raw_date):
    # "20261217T000000Z" -> "2026-12-17"
    if not raw_date or len(raw_date) < 8:
        return None
    return f"{raw_date[0:4]}-{raw_date[4:6]}-{raw_date[6:8]}"


def format_seendate(raw_date):
    if not raw_date or len(raw_date) < 8:
        return ""
    return f"{raw_date[6:8]}/{raw_date[4:6]}"


def normalize_domain(domain):
    d = str(domain or "").strip().lower()
    if d.startswith("www."):
        d = d[4:]
    return d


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


def extract_articles(raw_json, limit=TOP_LIMIT):
    unique_articles = []
    seen_titles = set()
    seen_urls = set()

    for art in raw_json.get("articles", []):
        title = art.get("title", "").strip()
        url = art.get("url", "").strip()
        domain = normalize_domain(art.get("domain", ""))
        if not title or not url:
            continue

        norm_title = re.sub(r"\W+", " ", title.lower()).strip()
        if norm_title in seen_titles or url in seen_urls:
            continue

        seen_titles.add(norm_title)
        seen_urls.add(url)

        unique_articles.append({
            "title": title,
            "url": url,
            "domain": domain,
            "date": format_seendate(art.get("seendate", "")),
            "topic": classify_topic(title)
        })

    return unique_articles[:limit], len(unique_articles)


def build_group_summary(pos_articles, neg_articles, key_field, top_n=None):
    stats = {}
    for a in pos_articles:
        k = a.get(key_field) or "Khác"
        stats.setdefault(k, {key_field: k, "total": 0, "positive": 0, "negative": 0})
        stats[k]["total"] += 1
        stats[k]["positive"] += 1

    for a in neg_articles:
        k = a.get(key_field) or "Khác"
        stats.setdefault(k, {key_field: k, "total": 0, "positive": 0, "negative": 0})
        stats[k]["total"] += 1
        stats[k]["negative"] += 1

    result = sorted(stats.values(), key=lambda x: (-x["total"], x[key_field]))
    return result[:top_n] if top_n else result


def fetch_gdelt_mood():
    # 1. Lấy biểu đồ cảm xúc 30 ngày
    print("1. Đang lấy điểm cảm xúc (timelinetone) 30 ngày...")
    raw_tone = call_gdelt({
        "query": "vietnam",
        "mode": "timelinetone",
        "format": "json",
        "timespan": TIMESPAN_TREND
    })

    timelines = raw_tone.get("timeline", [])
    if not timelines or "data" not in timelines[0]:
        raise RuntimeError("Không có dữ liệu timelinetone từ GDELT")

    tone_by_date = {}
    for item in timelines[0]["data"]:
        d_str = normalize_date(item.get("date"))
        if d_str is None:
            continue
        tone_by_date.setdefault(d_str, []).append(float(item["value"]))

    time.sleep(SLEEP_SECONDS)

    # 2. Lấy tổng số lượng bài báo mỗi ngày (timelinevolraw)
    print("2. Đang lấy tổng số lượng bài báo (timelinevolraw) 30 ngày...")
    vol_by_date = {}
    norm_by_date = {}
    volume_available = False
    try:
        raw_vol = call_gdelt({
            "query": "vietnam",
            "mode": "timelinevolraw",
            "format": "json",
            "timespan": TIMESPAN_TREND
        })
        vol_timelines = raw_vol.get("timeline", [])
        if vol_timelines and "data" in vol_timelines[0]:
            for item in vol_timelines[0]["data"]:
                d_str = normalize_date(item.get("date"))
                if d_str is None:
                    continue
                vol_by_date[d_str] = vol_by_date.get(d_str, 0) + int(round(float(item.get("value", 0))))
                norm_val = item.get("norm")
                if norm_val is not None:
                    norm_by_date[d_str] = norm_by_date.get(d_str, 0) + int(round(float(norm_val)))
            volume_available = len(vol_by_date) > 0
    except Exception as exc:
        print(f"Cảnh báo: Không lấy được timelinevolraw ({exc}). Tiếp tục chạy với dữ liệu Tone.")

    # Gộp chuỗi ngày và tính thống kê động (MA7, độ lệch chuẩn, Z-score)
    sorted_dates = sorted(tone_by_date.keys())
    cleaned = []
    for d_str in sorted_dates:
        vals = tone_by_date[d_str]
        avg_day_tone = round(sum(vals) / len(vals), 2)
        cleaned.append({
            "date": d_str,
            "tone": avg_day_tone,
            "volume": vol_by_date.get(d_str, 0) if volume_available else None
        })

    tones_only = [d["tone"] for d in cleaned]
    latest_tone = tones_only[-1] if tones_only else 0.0
    avg_tone = round(sum(tones_only) / len(tones_only), 2) if tones_only else 0.0
    std_tone = round(statistics.stdev(tones_only), 2) if len(tones_only) >= 2 else 0.0

    for i, row in enumerate(cleaned):
        window = cleaned[max(0, i - 6):i + 1]
        row["ma7"] = round(sum(x["tone"] for x in window) / len(window), 2)
        row["z_score"] = round((row["tone"] - avg_tone) / std_tone, 2) if std_tone > 0 else 0.0

    latest_z = cleaned[-1]["z_score"] if cleaned else 0.0
    highest_tone_day = max(cleaned, key=lambda x: x["tone"]) if cleaned else None
    lowest_tone_day = min(cleaned, key=lambda x: x["tone"]) if cleaned else None

    # Chỉ số đếm bài báo
    total_articles_30d = None
    total_articles_7d = None
    avg_articles_per_day = None
    latest_articles = None
    peak_volume_day = None
    total_global_articles = None
    global_share_pct = None

    if volume_available:
        vol_rows = [d for d in cleaned if d["volume"] is not None]
        if vol_rows:
            total_articles_30d = sum(d["volume"] for d in vol_rows)
            total_articles_7d = sum(d["volume"] for d in vol_rows[-7:])
            avg_articles_per_day = round(total_articles_30d / len(vol_rows))
            latest_articles = vol_rows[-1]["volume"]
            peak_row = max(vol_rows, key=lambda x: x["volume"])
            peak_volume_day = {
                "date": peak_row["date"],
                "volume": peak_row["volume"],
                "tone": peak_row["tone"]
            }

            norm_sum = sum(norm_by_date.get(d["date"], 0) for d in vol_rows)
            if norm_sum > 0:
                total_global_articles = norm_sum
                global_share_pct = round((total_articles_30d / norm_sum) * 100, 3)

    time.sleep(SLEEP_SECONDS)

    # 3. Lấy mẫu bài tích cực nhất (7 ngày)
    print(f"3. Đang quét tối đa {MAX_FETCH} bài tích cực ({TIMESPAN_ARTICLES})...")
    raw_pos = call_gdelt({
        "query": "vietnam sourcelang:english",
        "mode": "artlist",
        "sort": "ToneDesc",
        "maxrecords": str(MAX_FETCH),
        "timespan": TIMESPAN_ARTICLES,
        "format": "json"
    })
    positive_articles, pos_unique_scanned = extract_articles(raw_pos, limit=TOP_LIMIT)

    time.sleep(SLEEP_SECONDS)

    # 4. Lấy mẫu bài tiêu cực nhất (7 ngày)
    print(f"4. Đang quét tối đa {MAX_FETCH} bài tiêu cực ({TIMESPAN_ARTICLES})...")
    raw_neg = call_gdelt({
        "query": "vietnam sourcelang:english",
        "mode": "artlist",
        "sort": "ToneAsc",
        "maxrecords": str(MAX_FETCH),
        "timespan": TIMESPAN_ARTICLES,
        "format": "json"
    })
    negative_articles, neg_unique_scanned = extract_articles(raw_neg, limit=TOP_LIMIT)

    # Thống kê chủ đề & nguồn báo trên tập Top hiển thị (khớp tuyệt đối với bộ lọc)
    topic_summary = build_group_summary(positive_articles, negative_articles, "topic")
    domain_summary = build_group_summary(positive_articles, negative_articles, "domain", top_n=8)

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "timespan_trend": TIMESPAN_TREND,
        "timespan_articles": TIMESPAN_ARTICLES,
        "top_limit": TOP_LIMIT,
        "max_fetch_per_side": MAX_FETCH,

        # Chỉ số cảm xúc
        "latest_tone": latest_tone,
        "avg_tone": avg_tone,
        "std_tone": std_tone,
        "latest_z_score": latest_z,
        "highest_tone_day": (
            {"date": highest_tone_day["date"], "tone": highest_tone_day["tone"], "volume": highest_tone_day["volume"]}
            if highest_tone_day else None
        ),
        "lowest_tone_day": (
            {"date": lowest_tone_day["date"], "tone": lowest_tone_day["tone"], "volume": lowest_tone_day["volume"]}
            if lowest_tone_day else None
        ),

        # Chỉ số đếm số lượng bài báo
        "volume_available": volume_available,
        "days_count": len(cleaned),
        "total_articles_30d": total_articles_30d,
        "total_articles_7d": total_articles_7d,
        "avg_articles_per_day": avg_articles_per_day,
        "latest_articles": latest_articles,
        "peak_volume_day": peak_volume_day,
        "total_global_articles": total_global_articles,
        "global_share_pct": global_share_pct,

        # Số lượng bài trong mẫu phân tích artlist (sau khi khử trùng lặp)
        "pos_unique_scanned": pos_unique_scanned,
        "neg_unique_scanned": neg_unique_scanned,
        "sample_unique_total": pos_unique_scanned + neg_unique_scanned,

        # Chuỗi dữ liệu & phân tích
        "data": cleaned,
        "topic_summary": topic_summary,
        "domain_summary": domain_summary,
        "positive_articles": positive_articles,
        "negative_articles": negative_articles
    }

    with open("vietnam_mood.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(
        f"THÀNH CÔNG! Tổng 30 ngày: {total_articles_30d} bài | "
        f"7 ngày: {total_articles_7d} bài | "
        f"Tone hôm nay: {latest_tone} (Z={latest_z}) | "
        f"Quét duy nhất: {pos_unique_scanned + neg_unique_scanned} bài."
    )


if __name__ == "__main__":
    fetch_gdelt_mood()
