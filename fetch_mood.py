import html
import json
import os
import re
import statistics
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import requests

GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
OUT_FILE = "vietnam_mood.json"

GDELT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; PhantichdulieuBot/1.0)"
}
RSS_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
}

# Các kênh RSS báo Việt Nam (có thể tự thêm chuyên mục kinh-doanh.rss, so-hoa.rss...)
VN_RSS_FEEDS = [
    {"name": "VnExpress", "domain": "vnexpress.net", "url": "https://vnexpress.net/rss/tin-moi-nhat.rss"},
    {"name": "Tuổi Trẻ", "domain": "tuoitre.vn", "url": "https://tuoitre.vn/rss/tin-moi-nhat.rss"},
    {"name": "Thanh Niên", "domain": "thanhnien.vn", "url": "https://thanhnien.vn/rss/home.rss"},
    {"name": "Dân trí", "domain": "dantri.com.vn", "url": "https://dantri.com.vn/rss/home.rss"},
]

# Một số báo Việt Nam dùng tên miền không kết thúc bằng .vn
VN_EXTRA_DOMAINS = {"vnexpress.net", "e.vnexpress.net"}

MAX_RSS_PER_FEED = 25
MAX_GDELT_ARTICLES = 100
TIMESPAN_TREND = "30d"
TIMESPAN_WORLD = "7d"

TOPIC_RULES = {
    "Kinh tế & Tài chính": [
        "economy", "economic", "trade", "tariff", "export", "import",
        "investment", "investor", "market", "stock", "bank", "banking",
        "inflation", "currency", "gold", "real estate", "property", "housing",
        "revenue", "profit", "business", "company", "supply chain", "tax",
        "kinh tế", "thương mại", "xuất khẩu", "nhập khẩu", "đầu tư",
        "chứng khoán", "cổ phiếu", "ngân hàng", "lạm phát", "tỷ giá",
        "giá vàng", "bất động sản", "doanh nghiệp", "thuế", "lãi suất",
        "thị trường", "tài chính", "lợi nhuận", "tiền tệ", "usd"
    ],
    "Công nghệ & AI": [
        "artificial intelligence", "chatgpt", "openai", "gemini", "claude",
        "semiconductor", "chip", "nvidia", "apple", "google", "microsoft",
        "technology", "software", "cybersecurity", "digital", "fintech",
        "blockchain", "crypto", "robot", "electric vehicle", "vinfast", "5g",
        "trí tuệ nhân tạo", "bán dẫn", "công nghệ", "phần mềm", "an ninh mạng",
        "chuyển đổi số", "xe điện", "dữ liệu", "số hóa", "điện thoại"
    ],
    "Môi trường & Thiên tai": [
        "storm", "typhoon", "flood", "flooding", "rain", "landslide",
        "drought", "earthquake", "heatwave", "pollution", "air quality",
        "climate", "renewable", "solar", "disaster",
        "bão", "lũ", "lụt", "sạt lở", "hạn hán", "động đất", "ô nhiễm",
        "khí hậu", "môi trường", "ngập", "nắng nóng", "thiên tai", "rét", "mưa"
    ],
    "Xã hội & Pháp luật": [
        "hospital", "health", "medical", "doctor", "disease", "education",
        "school", "university", "student", "traffic", "accident", "police",
        "arrest", "court", "crime", "fraud", "scam", "prison", "fire", "rescue",
        "bệnh viện", "y tế", "bác sĩ", "dịch bệnh", "giáo dục", "trường học",
        "đại học", "học sinh", "sinh viên", "giao thông", "tai nạn", "công an",
        "bắt giữ", "tòa án", "truy tố", "khởi tố", "lừa đảo", "cháy", "cứu hộ",
        "tử vong", "tiền lương", "lao động", "tông"
    ],
    "Du lịch & Văn hóa": [
        "tourism", "tourist", "travel", "hotel", "resort", "airline", "flight",
        "airport", "visa", "festival", "culture", "heritage", "coffee", "food",
        "cuisine", "movie", "film", "music", "concert", "unesco", "beach",
        "du lịch", "du khách", "khách sạn", "hàng không", "sân bay", "lễ hội",
        "văn hóa", "di sản", "ẩm thực", "cà phê", "điện ảnh", "âm nhạc", "triển lãm"
    ],
    "Thể thao": [
        "football", "soccer", "match", "coach", "player", "tournament",
        "championship", "cup", "medal", "olympic", "marathon", "sport", "fifa",
        "bóng đá", "huấn luyện viên", "cầu thủ", "giải đấu", "huy chương",
        "thể thao", "trận đấu", "đội tuyển", "marathon", "vận động viên"
    ],
    "Chính trị & Đối ngoại": [
        "government", "minister", "president", "prime minister", "diplomat",
        "embassy", "bilateral", "summit", "treaty", "parliament", "policy",
        "defense", "military", "south china sea", "border", "asean", "apec",
        "chính phủ", "bộ trưởng", "chủ tịch", "thủ tướng", "ngoại giao",
        "đại sứ", "hội nghị", "quốc hội", "chính sách", "pháp luật", "quốc phòng",
        "quân đội", "biển đông", "biên giới", "đề xuất"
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
    "VN": "Chính trị & Đối ngoại",
}


def load_old():
    if os.path.exists(OUT_FILE):
        try:
            with open(OUT_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def normalize_domain(domain):
    d = str(domain or "").strip().lower()
    return d.removeprefix("www.")


def is_vn_source(domain, sourcecountry, language):
    d = normalize_domain(domain)
    sc = str(sourcecountry or "").strip().lower()
    lang = str(language or "").strip().lower()
    return d.endswith(".vn") or d in VN_EXTRA_DOMAINS or sc == "vietnam" or lang == "vietnamese"


def classify_topic(title):
    scores = Counter()
    lower_title = title.lower()
    for topic, keywords in TOPIC_RULES.items():
        for kw in keywords:
            if re.search(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", lower_title):
                scores[topic] += 1
    for abbr, topic in CASE_SENSITIVE_TERMS.items():
        if abbr == "VN":
            continue
        if re.search(r"(?<!\w)" + re.escape(abbr) + r"(?!\w)", title):
            scores[topic] += 1
    return scores.most_common(1)[0][0] if scores else "Khác"


def gdelt_get(params, label):
    r = requests.get(GDELT_URL, params=params, headers=GDELT_HEADERS, timeout=25)
    if r.status_code != 200:
        raise RuntimeError(f"{label}: HTTP {r.status_code} | {r.text[:160]}")
    content_type = r.headers.get("Content-Type", "").lower()
    if "json" not in content_type:
        raise RuntimeError(f"{label}: Không trả JSON ({content_type}) | {r.text[:160]}")
    return r.json()


def norm_iso_date(raw_date):
    if not raw_date or len(raw_date) < 8:
        return None
    return f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"


def fmt_gdelt_display_date(raw_date):
    if not raw_date or len(raw_date) < 8:
        return ""
    return f"{raw_date[6:8]}/{raw_date[4:6]}"


def parse_rss_datetime(raw_pubdate):
    if not raw_pubdate:
        return "", ""
    try:
        dt = parsedate_to_datetime(raw_pubdate.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.strftime("%d/%m"), dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return "", ""


def fetch_vn_rss():
    articles = []
    seen_urls = set()
    seen_titles = set()
    ok_feeds = []
    failed_feeds = []

    for feed in VN_RSS_FEEDS:
        name = feed["name"]
        try:
            r = requests.get(feed["url"], headers=RSS_HEADERS, timeout=20)
            r.raise_for_status()
            root = ET.fromstring(r.content)
            count = 0
            for item in root.findall(".//item"):
                title_raw = item.findtext("title") or ""
                link_raw = item.findtext("link") or ""
                pub_raw = item.findtext("pubDate") or ""

                title = html.unescape(re.sub(r"<[^>]+>", "", title_raw)).strip()
                url = link_raw.strip()
                if not title or not url:
                    continue

                norm_t = re.sub(r"\W+", " ", title.lower()).strip()
                if url in seen_urls or norm_t in seen_titles:
                    continue

                seen_urls.add(url)
                seen_titles.add(norm_t)

                date_disp, sort_ts = parse_rss_datetime(pub_raw)
                articles.append({
                    "title": title,
                    "url": url,
                    "domain": feed["domain"],
                    "source_name": name,
                    "country": "Vietnam",
                    "language": "Vietnamese",
                    "date": date_disp,
                    "sort_ts": sort_ts,
                    "topic": classify_topic(title),
                    "origin": "vn_rss",
                    "is_vn": True
                })
                count += 1
                if count >= MAX_RSS_PER_FEED:
                    break

            ok_feeds.append(name)
            print(f"   RSS {name}: OK ({count} bài)")
        except Exception as e:
            failed_feeds.append(name)
            print(f"   RSS {name}: LỖI ({e})")

    articles.sort(key=lambda x: x.get("sort_ts", ""), reverse=True)
    return articles, ok_feeds, failed_feeds


def fetch_gdelt_world():
    raw = gdelt_get({
        "query": "vietnam",
        "mode": "artlist",
        "sort": "DateDesc",
        "maxrecords": str(MAX_GDELT_ARTICLES),
        "timespan": TIMESPAN_WORLD,
        "format": "json"
    }, "artlist_world")

    articles = []
    seen_urls = set()
    seen_titles = set()
    for art in raw.get("articles", []):
        title = html.unescape(str(art.get("title") or "")).strip()
        url = str(art.get("url") or "").strip()
        domain = normalize_domain(art.get("domain", ""))
        country = str(art.get("sourcecountry") or "Không rõ").strip() or "Không rõ"
        language = str(art.get("language") or "Không rõ").strip() or "Không rõ"
        seendate = str(art.get("seendate") or "")

        if not title or not url:
            continue
        norm_t = re.sub(r"\W+", " ", title.lower()).strip()
        if url in seen_urls or norm_t in seen_titles:
            continue

        seen_urls.add(url)
        seen_titles.add(norm_t)

        iso_ts = ""
        if len(seendate) >= 15:
            iso_ts = f"{seendate[:4]}-{seendate[4:6]}-{seendate[6:8]}T{seendate[9:11]}:{seendate[11:13]}:{seendate[13:15]}Z"

        vn_flag = is_vn_source(domain, country, language)
        articles.append({
            "title": title,
            "url": url,
            "domain": domain,
            "source_name": domain,
            "country": country,
            "language": language,
            "date": fmt_gdelt_display_date(seendate),
            "sort_ts": iso_ts,
            "topic": classify_topic(title),
            "origin": "gdelt",
            "is_vn": vn_flag
        })

    return articles


def count_top(items, key_fn, limit=10):
    c = Counter(key_fn(x) for x in items if key_fn(x))
    return [{"label": k, "count": v} for k, v in c.most_common(limit)]


def main():
    old = load_old()

    # 1. Lấy biểu đồ cảm xúc 30 ngày từ GDELT (toàn cầu)
    tone_series = old.get("data", [])
    tone_updated = False
    try:
        print("1. Đang lấy timelinetone (30 ngày) từ GDELT...")
        raw_tone = gdelt_get({
            "query": "vietnam",
            "mode": "timelinetone",
            "format": "json",
            "timespan": TIMESPAN_TREND
        }, "timelinetone")
        rows = raw_tone.get("timeline", [{}])[0].get("data", [])
        tone_by_date = {}
        for item in rows:
            d = norm_iso_date(item.get("date"))
            if d:
                tone_by_date.setdefault(d, []).append(float(item["value"]))
        if tone_by_date:
            tone_series = [
                {"date": d, "tone": round(sum(v) / len(v), 2)}
                for d, v in sorted(tone_by_date.items())
            ]
            tone_updated = True
            print(f"   OK: {len(tone_series)} ngày.")
    except Exception as e:
        print(f"   CẢNH BÁO timelinetone lỗi, giữ dữ liệu cũ: {e}")

    # Nghỉ 7 giây để tránh giới hạn 1 request / 5 giây của GDELT
    time.sleep(7)

    # 2. Lấy danh sách đầy đủ báo thế giới (đa ngôn ngữ) từ GDELT
    world_articles = old.get("world_articles", [])
    world_status = "kept_old"
    try:
        print("2. Đang lấy danh sách báo thế giới (artlist) từ GDELT...")
        fetched_world = fetch_gdelt_world()
        if fetched_world:
            world_articles = fetched_world
            world_status = "updated"
            print(f"   OK: {len(world_articles)} bài duy nhất từ GDELT.")
    except Exception as e:
        print(f"   CẢNH BÁO artlist lỗi, giữ danh sách cũ: {e}")

    # 3. Lấy báo Việt Nam từ RSS công khai (chạy song song về logic, không ảnh hưởng GDELT)
    print("3. Đang lấy báo Việt Nam qua RSS công khai...")
    vn_rss_articles, ok_feeds, failed_feeds = fetch_vn_rss()
    if vn_rss_articles:
        vn_articles = vn_rss_articles
        rss_status = "updated"
    else:
        vn_articles = old.get("vn_articles", [])
        rss_status = "kept_old"

    # Tính toán thống kê Tone (MA7, σ, Z-score, đỉnh/đáy)
    latest_tone = avg_tone = std_tone = latest_z = 0.0
    hi_day = lo_day = None
    if tone_series:
        tones = [float(x["tone"]) for x in tone_series]
        latest_tone = tones[-1]
        avg_tone = round(sum(tones) / len(tones), 2)
        std_tone = round(statistics.stdev(tones), 2) if len(tones) >= 2 else 0.0
        for i, row in enumerate(tone_series):
            win = tone_series[max(0, i - 6):i + 1]
            row["ma7"] = round(sum(float(w["tone"]) for w in win) / len(win), 2)
            row["z_score"] = round((float(row["tone"]) - avg_tone) / std_tone, 2) if std_tone > 0 else 0.0
        latest_z = tone_series[-1]["z_score"]
        hi = max(tone_series, key=lambda x: float(x["tone"]))
        lo = min(tone_series, key=lambda x: float(x["tone"]))
        hi_day = {"date": hi["date"], "tone": hi["tone"]}
        lo_day = {"date": lo["date"], "tone": lo["tone"]}

    # Gom bài nguồn Việt Nam (RSS + các bài GDELT có nguồn VN, khử trùng URL)
    seen_vn_urls = {a["url"] for a in vn_articles}
    gdelt_vn_extras = [a for a in world_articles if a.get("is_vn") and a["url"] not in seen_vn_urls]
    all_vn_for_stats = vn_articles + gdelt_vn_extras

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "tone_status": "updated" if tone_updated else "kept_old",
        "world_status": world_status,
        "rss_status": rss_status,
        "rss_ok_feeds": ok_feeds,
        "rss_failed_feeds": failed_feeds,
        "days_count": len(tone_series),
        "latest_tone": latest_tone,
        "avg_tone": avg_tone,
        "std_tone": std_tone,
        "latest_z_score": latest_z,
        "highest_tone_day": hi_day,
        "lowest_tone_day": lo_day,

        # Thống kê số lượng bài
        "world_count": len(world_articles),
        "world_intl_only_count": sum(1 for a in world_articles if not a.get("is_vn")),
        "world_vn_overlap_count": sum(1 for a in world_articles if a.get("is_vn")),
        "vn_rss_count": len(vn_articles),
        "vn_total_count": len(all_vn_for_stats),
        "world_countries_count": len({a["country"] for a in world_articles if a.get("country")}),

        # Dữ liệu cho biểu đồ phụ
        "world_country_summary": count_top(world_articles, lambda x: x.get("country"), limit=8),
        "vn_source_summary": count_top(all_vn_for_stats, lambda x: x.get("source_name") or x.get("domain"), limit=8),
        "topic_summary_world": count_top(world_articles, lambda x: x.get("topic"), limit=10),
        "topic_summary_vn": count_top(all_vn_for_stats, lambda x: x.get("topic"), limit=10),

        # Chuỗi & danh sách bài báo
        "data": tone_series,
        "world_articles": world_articles,
        "vn_articles": vn_articles
    }

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(
        f"HOÀN TẤT! Tone={latest_tone} (Z={latest_z}) | "
        f"Thế giới (GDELT): {len(world_articles)} bài ({output['world_countries_count']} quốc gia) | "
        f"VN (RSS): {len(vn_articles)} bài | VN GDELT bổ sung: {len(gdelt_vn_extras)} bài."
    )


if __name__ == "__main__":
    main()
