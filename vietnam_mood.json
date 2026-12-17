import html
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import requests

OUT_FILE = "vietnam_mood.json"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

# Chỉ giữ tối đa số bài bằng chứng tiêu biểu trong file JSON để web tải nhanh
# (toàn bộ chỉ số thống kê vẫn tính trên 100% số bài duy nhất đã quét!)
MAX_EVIDENCE_PER_SECTOR_REGION = 18
MAX_FEED_ITEMS = 120
REQUEST_DELAY = 0.25

SECTORS = [
    {
        "id": "ai_data",
        "name": "AI & Dữ liệu",
        "vi_query": '(AI OR "trí tuệ nhân tạo" OR "dữ liệu" OR "data analyst" OR "data engineer") (tuyển OR "nhân lực" OR "việc làm" OR "sa thải" OR "lương") when:14d',
        "en_query": '("artificial intelligence" OR "AI" OR "data science" OR "data engineer" OR "machine learning") (hiring OR jobs OR layoffs OR "talent shortage" OR demand) when:14d',
        "vi_kw": ["trí tuệ nhân tạo", "dữ liệu", "khoa học dữ liệu", "phân tích dữ liệu", "học máy", "chatgpt", "openai", "gemini", "data analyst", "data engineer", "ai engineer", "big data"],
        "en_kw": ["artificial intelligence", "machine learning", "data science", "data scientist", "data engineer", "data analyst", "analytics", "llm", "genai", "generative ai", "openai", "anthropic", "chatgpt", "deepmind"],
        "abbr": ["AI", "ML", "BI", "LLM"],
    },
    {
        "id": "software_it",
        "name": "Phần mềm & CNTT",
        "vi_query": '("công nghệ thông tin" OR "lập trình" OR "phần mềm" OR "an ninh mạng" OR "IT") (tuyển OR "việc làm" OR "sa thải" OR "cắt giảm" OR "lương") when:14d',
        "en_query": '("software engineer" OR "tech jobs" OR cybersecurity OR cloud OR developer) (hiring OR layoffs OR jobs OR recruiting OR cuts) when:14d',
        "vi_kw": ["công nghệ thông tin", "phần mềm", "lập trình", "lập trình viên", "an ninh mạng", "điện toán đám mây", "kỹ sư phần mềm", "chuyển đổi số", "developer", "devops", "cybersecurity", "cloud", "startup công nghệ", "fpt software"],
        "en_kw": ["software", "developer", "programmer", "coding", "engineer", "cybersecurity", "cloud computing", "aws", "azure", "devops", "saas", "big tech", "tech worker", "tech industry", "it jobs", "microsoft", "google", "amazon", "meta", "apple"],
        "abbr": ["IT", "SaaS", "CTO", "QA"],
    },
    {
        "id": "semiconductor_mfg",
        "name": "Bán dẫn & Sản xuất CNC",
        "vi_query": '("bán dẫn" OR "vi mạch" OR "chip" OR "điện tử" OR "xe điện" OR "robot" OR "nhà máy") (tuyển OR "nhân lực" OR "việc làm" OR "mở rộng" OR "cắt giảm") when:14d',
        "en_query": '(semiconductor OR chipmaker OR "EV" OR robotics OR manufacturing OR factory) (hiring OR jobs OR layoffs OR plant OR workforce OR shortage) when:14d',
        "vi_kw": ["bán dẫn", "vi mạch", "chip", "sản xuất", "nhà máy", "công nghiệp công nghệ cao", "điện tử", "xe điện", "tự động hóa", "robot", "vinfast", "samsung", "foxconn", "intel", "nvidia"],
        "en_kw": ["semiconductor", "chip", "chipmaker", "tsmc", "nvidia", "intel", "amd", "micron", "factory", "manufacturing", "plant", "robotics", "robot", "automation", "electric vehicle", "tesla", "industrial", "hardware", "electronics"],
        "abbr": ["EV", "IC", "OEM"],
    },
    {
        "id": "finance_banking",
        "name": "Tài chính – Ngân hàng",
        "vi_query": '("ngân hàng" OR "tài chính" OR "fintech" OR "kế toán" OR "kiểm toán" OR "chứng khoán") (tuyển OR "nhân sự" OR "sa thải" OR "thưởng" OR "lương") when:14d',
        "en_query": '(banking OR finance OR fintech OR accounting OR "Wall Street" OR "Goldman" OR JPMorgan) (hiring OR layoffs OR jobs OR bonus OR cuts) when:14d',
        "vi_kw": ["ngân hàng", "tài chính", "fintech", "kế toán", "kiểm toán", "chứng khoán", "bảo hiểm", "quỹ đầu tư", "tín dụng", "ngân hàng số", "thẩm định"],
        "en_kw": ["bank", "banking", "finance", "financial", "fintech", "accounting", "accountant", "audit", "wall street", "goldman", "jpmorgan", "citigroup", "hsbc", "hedge fund", "insurance", "wealth management", "asset management", "investment bank"],
        "abbr": ["CFO", "CPA", "VC"],
    },
    {
        "id": "marketing_ecom",
        "name": "Marketing & TMĐT",
        "vi_query": '(marketing OR "thương mại điện tử" OR "bán lẻ" OR "sales" OR "shopee" OR "tiktok shop") (tuyển OR "việc làm" OR "nhân sự" OR "sa thải" OR "tăng trưởng") when:14d',
        "en_query": '(marketing OR "e-commerce" OR ecommerce OR retail OR advertising OR agency) (hiring OR layoffs OR jobs OR cuts OR workforce) when:14d',
        "vi_kw": ["marketing", "thương mại điện tử", "tmđt", "bán lẻ", "truyền thông", "quảng cáo", "shopee", "tiktok", "lazada", "sales", "kinh doanh", "livestream", "sáng tạo nội dung", "brand"],
        "en_kw": ["marketing", "advertising", "ad agency", "ecommerce", "e-commerce", "retail", "retailer", "consumer", "sales", "media", "creator", "content", "brand", "shopify", "tiktok"],
        "abbr": ["PR", "SEO", "KOL", "FMCG"],
    },
    {
        "id": "logistics",
        "name": "Logistics & Chuỗi cung ứng",
        "vi_query": '(logistics OR "chuỗi cung ứng" OR "xuất nhập khẩu" OR "cảng biển" OR "hàng không" OR "giao nhận") (tuyển OR "nhân lực" OR "việc làm" OR "mở rộng" OR "cắt giảm") when:14d',
        "en_query": '(logistics OR "supply chain" OR shipping OR freight OR aviation OR airline OR warehouse) (hiring OR layoffs OR jobs OR workers OR expansion) when:14d',
        "vi_kw": ["logistics", "chuỗi cung ứng", "xuất nhập khẩu", "cảng biển", "vận tải", "kho bãi", "giao nhận", "hàng không", "chuyển phát", "shipper", "tài xế", "container"],
        "en_kw": ["logistics", "supply chain", "shipping", "freight", "warehouse", "delivery", "airline", "aviation", "airport", "cargo", "port", "ups", "fedex", "dhl", "maersk", "trucking"],
        "abbr": ["XNK"],
    },
    {
        "id": "green_energy",
        "name": "Năng lượng xanh & ESG",
        "vi_query": '("năng lượng xanh" OR "năng lượng tái tạo" OR "điện gió" OR "điện mặt trời" OR "ESG" OR "carbon") (tuyển OR "nhân lực" OR "việc làm" OR "đầu tư" OR "dự án") when:14d',
        "en_query": '("clean energy" OR renewable OR solar OR "wind power" OR "green jobs" OR ESG OR sustainability) (hiring OR jobs OR layoffs OR investment OR boom) when:14d',
        "vi_kw": ["năng lượng xanh", "năng lượng tái tạo", "điện gió", "điện mặt trời", "điện hạt nhân", "tín chỉ carbon", "chuyển dịch xanh", "phát triển bền vững", "pin lưu trữ", "hydrogen", "net zero"],
        "en_kw": ["clean energy", "renewable", "solar", "wind power", "green energy", "green jobs", "sustainability", "decarbonization", "battery", "hydrogen", "carbon", "climate tech", "nuclear energy", "power grid", "net zero"],
        "abbr": ["ESG", "LNG"],
    },
    {
        "id": "healthcare",
        "name": "Y tế, Dược & Sinh học",
        "vi_query": '("y tế" OR "bệnh viện" OR "bác sĩ" OR "dược phẩm" OR "điều dưỡng" OR "công nghệ sinh học") (tuyển OR "nhân lực" OR "thiếu" OR "lương" OR "việc làm") when:14d',
        "en_query": '(healthcare OR hospital OR nursing OR biotech OR pharma OR pharmaceutical) (hiring OR shortage OR jobs OR layoffs OR demand) when:14d',
        "vi_kw": ["y tế", "bệnh viện", "bác sĩ", "điều dưỡng", "dược phẩm", "dược sĩ", "công nghệ sinh học", "y khoa", "chăm sóc sức khỏe", "nha khoa", "xét nghiệm", "phòng khám"],
        "en_kw": ["healthcare", "hospital", "doctor", "nurse", "nursing", "medical", "pharma", "pharmaceutical", "biotech", "biotechnology", "clinical", "health worker", "therapist", "radiologist", "life sciences"],
        "abbr": [],
    },
]

SECTOR_MAP = {s["id"]: s for s in SECTORS}


def google_news_url(query, region):
    q = urllib.parse.quote(query)
    if region == "vn":
        return f"https://news.google.com/rss/search?q={q}&hl=vi&gl=VN&ceid=VN:vi"
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


# Tổng hợp toàn bộ nguồn RSS (trực tiếp + Google News search)
FEED_CONFIGS = [
    # --- Báo Việt Nam trực tiếp ---
    {"name": "VnExpress Kinh doanh", "url": "https://vnexpress.net/rss/kinh-doanh.rss", "region": "vn", "sector_hint": None},
    {"name": "VnExpress Số hóa", "url": "https://vnexpress.net/rss/so-hoa.rss", "region": "vn", "sector_hint": "software_it"},
    {"name": "VnExpress KHCN", "url": "https://vnexpress.net/rss/khoa-hoc-cong-nghe.rss", "region": "vn", "sector_hint": None},
    {"name": "VnExpress Giáo dục", "url": "https://vnexpress.net/rss/giao-duc.rss", "region": "vn", "sector_hint": None},
    {"name": "VnExpress Mới nhất", "url": "https://vnexpress.net/rss/tin-moi-nhat.rss", "region": "vn", "sector_hint": None},
    {"name": "Tuổi Trẻ Kinh doanh", "url": "https://tuoitre.vn/rss/kinh-doanh.rss", "region": "vn", "sector_hint": None},
    {"name": "Tuổi Trẻ Giáo dục", "url": "https://tuoitre.vn/rss/giao-duc.rss", "region": "vn", "sector_hint": None},
    {"name": "Tuổi Trẻ Mới nhất", "url": "https://tuoitre.vn/rss/tin-moi-nhat.rss", "region": "vn", "sector_hint": None},
    {"name": "Thanh Niên Kinh tế", "url": "https://thanhnien.vn/rss/kinh-te.rss", "region": "vn", "sector_hint": None},
    {"name": "Thanh Niên Trang chủ", "url": "https://thanhnien.vn/rss/home.rss", "region": "vn", "sector_hint": None},
    {"name": "Dân trí Trang chủ", "url": "https://dantri.com.vn/rss/home.rss", "region": "vn", "sector_hint": None},

    # --- Google News Việt Nam (thị trường lao động chung) ---
    {"name": "Google News VN (Việc làm)", "url": google_news_url('("tuyển dụng" OR "sa thải" OR "thị trường lao động" OR "cơ hội việc làm" OR "thất nghiệp") when:14d', "vn"), "region": "vn", "sector_hint": None},

    # --- Báo Thế giới trực tiếp ---
    {"name": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml", "region": "global", "sector_hint": None},
    {"name": "BBC Technology", "url": "https://feeds.bbci.co.uk/news/technology/rss.xml", "region": "global", "sector_hint": "software_it"},
    {"name": "The Guardian Business", "url": "https://www.theguardian.com/business/rss", "region": "global", "sector_hint": None},
    {"name": "The Guardian Tech", "url": "https://www.theguardian.com/technology/rss", "region": "global", "sector_hint": "software_it"},
    {"name": "TechCrunch", "url": "https://techcrunch.com/feed/", "region": "global", "sector_hint": "software_it"},
    {"name": "The Verge", "url": "https://www.theverge.com/rss/index.xml", "region": "global", "sector_hint": "software_it"},
    {"name": "NYT Business", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml", "region": "global", "sector_hint": None},
    {"name": "NYT Technology", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml", "region": "global", "sector_hint": "software_it"},
    {"name": "CNBC Top News", "url": "https://www.cnbc.com/id/100003114/device/rss/rss.html", "region": "global", "sector_hint": None},

    # --- Google News Thế giới (thị trường lao động chung) ---
    {"name": "Google News Global (Jobs)", "url": google_news_url('("job market" OR layoffs OR "hiring surge" OR "talent shortage" OR "unemployment") when:14d', "global"), "region": "global", "sector_hint": None},
]

# Tự động thêm 8 truy vấn Google News VN + 8 truy vấn Google News Global theo đúng 8 lĩnh vực
for _sec in SECTORS:
    FEED_CONFIGS.append({
        "name": f"GNews VN ({_sec['name']})",
        "url": google_news_url(_sec["vi_query"], "vn"),
        "region": "vn",
        "sector_hint": _sec["id"],
    })
    FEED_CONFIGS.append({
        "name": f"GNews Global ({_sec['name']})",
        "url": google_news_url(_sec["en_query"], "global"),
        "region": "global",
        "sector_hint": _sec["id"],
    })


# --- BỘ TỪ ĐIỂN CHẤM ĐIỂM VIỆC LÀM (CÓ TRỌNG SỐ + XỬ LÝ ĐẢO NGHĨA) ---
# Cụm đảo nghĩa được quét TRƯỚC và xóa khỏi chuỗi để không bị cộng/trừ nhầm
RELIEF_POSITIVE_PHRASES = [
    ("giảm thất nghiệp", 2), ("thất nghiệp giảm", 2), ("thất nghiệp ở mức thấp", 2),
    ("hạn chế sa thải", 2), ("chặn đà sa thải", 2), ("giảm cắt giảm", 2),
    ("thoát khỏi sa thải", 2), ("tăng cơ hội việc làm", 3), ("không còn lo thất nghiệp", 2),
    ("unemployment falls", 2), ("unemployment drops", 2), ("unemployment falls to", 2),
    ("unemployment hits low", 2), ("lower unemployment", 2), ("fewer layoffs", 2),
    ("jobless claims fall", 2), ("jobless claims drop", 2), ("avoid layoffs", 2),
    ("avoids layoffs", 2), ("reversing layoffs", 2), ("halted layoffs", 2),
]

POS_LEXICON = {
    # Trọng số 3: Tín hiệu tuyển dụng / tăng đãi ngộ rất mạnh
    "tuyển dụng ồ ạt": 3, "thiếu hụt nhân lực": 3, "khát nhân lực": 3,
    "thiếu nhân lực": 3, "cơn khát nhân lực": 3, "tăng lương": 3,
    "thưởng lớn": 3, "thưởng tết cao": 3, "mở rộng tuyển dụng": 3,
    "tuyển hàng nghìn": 3, "tuyển hàng trăm": 3, "nhu cầu tăng vọt": 3,
    "bùng nổ tuyển dụng": 3, "lương nghìn đô": 3, "săn đón nhân tài": 3,
    "talent shortage": 3, "skills shortage": 3, "worker shortage": 3,
    "labor shortage": 3, "hiring surge": 3, "hiring spree": 3,
    "hiring boom": 3, "mass hiring": 3, "record hiring": 3,
    "thousands of jobs": 3, "new jobs": 3, "job boom": 3,
    "salary hike": 3, "pay raise": 3, "raises pay": 3, "big bonus": 3,
    "record bonus": 3, "hottest jobs": 3, "soaring demand": 3,

    # Trọng số 2: Tín hiệu tích cực rõ ràng
    "tuyển dụng": 2, "tuyển thêm": 2, "tạo việc làm": 2, "việc làm mới": 2,
    "cơ hội việc làm": 2, "thu nhập cao": 2, "thu nhập hấp dẫn": 2,
    "đãi ngộ tốt": 2, "mở rộng sản xuất": 2, "mở nhà máy": 2,
    "xây nhà máy": 2, "rót vốn": 2, "đầu tư mạnh": 2, "đầu tư tỷ đô": 2,
    "tuyển nhân sự": 2, "tuyển kỹ sư": 2, "tuyển gấp": 2, "nhu cầu tuyển": 2,
    "nhân lực chất lượng cao": 2, "tăng thưởng": 2, "cơ hội lớn": 2,
    "lợi thế cạnh tranh": 2, "hút nhân tài": 2, "hút vốn": 2,
    "hiring": 2, "hire": 2, "hires": 2, "recruit": 2, "recruiting": 2,
    "recruitment": 2, "job openings": 2, "job growth": 2, "jobs added": 2,
    "adding jobs": 2, "create jobs": 2, "creating jobs": 2, "new factory": 2,
    "new plant": 2, "expand workforce": 2, "expanding team": 2,
    "in demand": 2, "high demand": 2, "rising demand": 2, "demand surges": 2,
    "raises salaries": 2, "higher wages": 2, "wage growth": 2, "outpaces": 2,
    "thriving": 2, "booming": 2, "resilient": 2, "promising": 2,

    # Trọng số 1: Tín hiệu mở rộng nhẹ
    "mở rộng": 1, "tăng trưởng": 1, "phát triển": 1, "đầu tư": 1,
    "đào tạo": 1, "khởi sắc": 1, "tiềm năng": 1, "bùng nổ": 1,
    "tuyển": 1, "tăng": 1, "hưởng lương": 1, "được săn đón": 1,
    "growth": 1, "expand": 1, "expanding": 1, "expansion": 1,
    "investment": 1, "funding": 1, "raises $": 1, "upskill": 1,
    "opportunities": 1, "boost": 1, "surge": 1, "demand": 1, "boom": 1,
    "careers": 1, "salary": 1, "salaries": 1, "bonus": 1,
}

NEG_LEXICON = {
    # Trọng số 3: Tín hiệu cắt giảm / rủi ro việc làm rất mạnh
    "sa thải hàng loạt": 3, "cắt giảm hàng loạt": 3, "cắt giảm nhân sự": 3,
    "cắt giảm lao động": 3, "mất việc làm": 3, "đóng cửa nhà máy": 3,
    "ngừng hoạt động": 3, "phá sản": 3, "đóng băng tuyển dụng": 3,
    "thất nghiệp tăng": 3, "nguy cơ mất việc": 3, "thay thế con người": 3,
    "làn sóng sa thải": 3, "tinh giản biên chế": 3, "nợ lương": 3,
    "mass layoffs": 3, "massive layoffs": 3, "lay off": 3, "lays off": 3,
    "laid off": 3, "job cuts": 3, "cut jobs": 3, "cuts jobs": 3,
    "slashing jobs": 3, "slash workforce": 3, "hiring freeze": 3,
    "freeze hiring": 3, "plant closure": 3, "shutting down": 3,
    "bankruptcy": 3, "bankrupt": 3, "replace workers": 3,
    "replaced by ai": 3, "job losses": 3, "eliminates jobs": 3,

    # Trọng số 2: Tín hiệu tiêu cực rõ ràng
    "sa thải": 2, "cắt giảm": 2, "mất việc": 2, "thất nghiệp": 2,
    "thu hẹp": 2, "giải thể": 2, "chấm dứt hợp đồng": 2, "nghỉ việc hàng loạt": 2,
    "giảm lương": 2, "cắt thưởng": 2, "chậm lương": 2, "khó xin việc": 2,
    "thua lỗ": 2, "đóng cửa": 2, "đình trệ": 2, "sụt giảm": 2,
    "layoff": 2, "layoffs": 2, "redundancies": 2, "redundant": 2,
    "downsizing": 2, "restructuring": 2, "unemployment": 2, "jobless": 2,
    "firing": 2, "fired": 2, "axed": 2, "slashes": 2, "pay cut": 2,
    "wage freeze": 2, "shrinking": 2, "closure": 2, "closes": 2,
    "displace workers": 2, "automate away": 2, "harder to find": 2,

    # Trọng số 1: Tín hiệu chững lại nhẹ
    "khó khăn": 1, "chững lại": 1, "cạnh tranh gay gắt": 1, "ế ẩm": 1,
    "biến động": 1, "thách thức": 1, "cảnh báo": 1, "rủi ro": 1,
    "bất ổn": 1, "lo ngại": 1, "chậm lại": 1, "giảm": 1,
    "slowdown": 1, "slump": 1, "struggling": 1, "tightening": 1,
    "weak": 1, "warning": 1, "fears": 1, "decline": 1, "risk": 1,
    "uncertainty": 1, "turmoil": 1, "cutback": 1, "cutbacks": 1,
}


def local_tag(tag):
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def strip_html(raw):
    return html.unescape(re.sub(r"<[^>]+>", " ", str(raw or ""))).replace("\xa0", " ").strip()


def clean_google_title(title, source_name):
    t = strip_html(title)
    if source_name and t.endswith(f" - {source_name}"):
        t = t[: -(len(source_name) + 3)].strip()
    return t


def parse_pubdate(raw_date):
    if not raw_date:
        return "", ""
    s = raw_date.strip()
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.strftime("%d/%m"), dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        # Hỗ trợ định dạng ISO (Atom)
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            dt_utc = dt.astimezone(timezone.utc)
            return dt_utc.strftime("%d/%m"), dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            return "", ""


def parse_feed_items(xml_bytes, default_source):
    root = ET.fromstring(xml_bytes)
    items = []
    for elem in root.iter():
        tag = local_tag(elem.tag)
        if tag not in ("item", "entry"):
            continue

        title = ""
        link = ""
        pub_raw = ""
        src_name = default_source

        for child in elem:
            ctag = local_tag(child.tag)
            if ctag == "title" and not title:
                title = child.text or ""
            elif ctag == "link":
                href = child.attrib.get("href")
                if href and (not link or child.attrib.get("rel", "alternate") == "alternate"):
                    link = href.strip()
                elif child.text and not link:
                    link = child.text.strip()
            elif ctag in ("pubdate", "published", "updated") and not pub_raw:
                pub_raw = child.text or ""
            elif ctag == "source" and child.text:
                src_name = child.text.strip()

        title = clean_google_title(title, src_name)
        link = link.strip()
        if not title or not link:
            continue

        date_disp, sort_ts = parse_pubdate(pub_raw)
        items.append({
            "title": title,
            "url": link,
            "source": strip_html(src_name) or default_source,
            "date": date_disp,
            "sort_ts": sort_ts,
        })
        if len(items) >= MAX_FEED_ITEMS:
            break
    return items


def classify_sector(title, region, sector_hint):
    scores = Counter()
    lower = title.lower()
    kw_key = "vi_kw" if region == "vn" else "en_kw"

    for sec in SECTORS:
        for kw in sec[kw_key]:
            if re.search(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", lower):
                scores[sec["id"]] += 1
        for abbr in sec["abbr"]:
            if re.search(r"(?<!\w)" + re.escape(abbr) + r"(?!\w)", title):
                scores[sec["id"]] += 1

    if scores:
        return scores.most_common(1)[0][0]
    return sector_hint


def score_job_sentiment(title):
    text = title.lower()
    pos_score = 0
    neg_score = 0
    pos_hits = []
    neg_hits = []

    # 1. Xử lý cụm đảo nghĩa tích cực trước
    for phrase, w in RELIEF_POSITIVE_PHRASES:
        if phrase in text:
            pos_score += w
            pos_hits.append(phrase)
            text = text.replace(phrase, " ")

    # 2. Quét từ khóa dài trước để tránh trùng lặp (ví dụ "sa thải hàng loạt" trước "sa thải")
    for phrase, w in sorted(POS_LEXICON.items(), key=lambda x: -len(x[0])):
        pat = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
        if re.search(pat, text):
            pos_score += w
            pos_hits.append(phrase)
            text = re.sub(pat, " ", text)

    for phrase, w in sorted(NEG_LEXICON.items(), key=lambda x: -len(x[0])):
        pat = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
        if re.search(pat, text):
            neg_score += w
            neg_hits.append(phrase)
            text = re.sub(pat, " ", text)

    net = pos_score - neg_score
    if net > 0:
        label = "positive"
    elif net < 0:
        label = "negative"
    else:
        label = "neutral"

    return {
        "label": label,
        "net": net,
        "pos_score": pos_score,
        "neg_score": neg_score,
        "pos_hits": pos_hits[:3],
        "neg_hits": neg_hits[:3],
    }


def smoothed_score(pos_count, neg_count, smoothing=3):
    return round(((pos_count - neg_count) / (pos_count + neg_count + smoothing)) * 100, 1)


def quadrant_label(global_score, vn_score):
    if global_score >= 10 and vn_score >= 10:
        return {"code": "aligned_growth", "label": "Tăng trưởng đồng pha", "advice": "Cả Thế giới & VN đều khát nhân lực — cơ hội chắc tay."}
    if global_score >= 10 and vn_score < 10:
        return {"code": "wave_coming", "label": "Sóng sắp về VN", "advice": "Quốc tế tăng mạnh nhưng VN chưa nóng — đi trước học kỹ năng sẽ lợi thế."}
    if global_score < 10 and vn_score >= 10:
        return {"code": "local_strength", "label": "Lợi thế bản địa VN", "advice": "Quốc tế chững nhưng VN vẫn hút lao động (dịch chuyển sản xuất/nội địa)."}
    return {"code": "caution", "label": "Cẩn trọng / Sàng lọc cao", "advice": "Nhiều tin thắt chặt — cần chuyên môn sâu hoặc kỹ năng AI mới an toàn."}


def main():
    seen_urls = set()
    seen_titles = set()
    articles = []
    ok_feeds = 0
    failed_feeds = []

    print(f"Bắt đầu quét {len(FEED_CONFIGS)} nguồn RSS (Việt Nam + Thế giới)...")
    for cfg in FEED_CONFIGS:
        try:
            r = requests.get(cfg["url"], headers=HEADERS, timeout=16)
            r.raise_for_status()
            parsed = parse_feed_items(r.content, cfg["name"])
            added = 0
            for it in parsed:
                norm_t = re.sub(r"\W+", " ", it["title"].lower()).strip()
                if not norm_t or it["url"] in seen_urls or norm_t in seen_titles:
                    continue
                seen_urls.add(it["url"])
                seen_titles.add(norm_t)

                sector_id = classify_sector(it["title"], cfg["region"], cfg["sector_hint"])
                sent = score_job_sentiment(it["title"])

                articles.append({
                    "title": it["title"],
                    "url": it["url"],
                    "source": it["source"],
                    "date": it["date"],
                    "sort_ts": it["sort_ts"],
                    "region": cfg["region"],
                    "sector_id": sector_id,
                    "sector_name": SECTOR_MAP[sector_id]["name"] if sector_id else "Thị trường chung",
                    "sentiment": sent["label"],
                    "net": sent["net"],
                    "pos_hits": sent["pos_hits"],
                    "neg_hits": sent["neg_hits"],
                })
                added += 1
            ok_feeds += 1
            print(f"  [OK] {cfg['name']}: +{added} bài mới")
        except Exception as e:
            failed_feeds.append(cfg["name"])
            print(f"  [LỖI] {cfg['name']}: {e}")
        time.sleep(REQUEST_DELAY)

    # Sắp xếp mới nhất trước
    articles.sort(key=lambda x: x.get("sort_ts", ""), reverse=True)

    # Tổng hợp theo 8 lĩnh vực
    vn_sector_totals = Counter()
    global_sector_totals = Counter()
    bucket = {s["id"]: {"vn": Counter(), "global": Counter()} for s in SECTORS}
    evidence_pool = {s["id"]: {"vn": [], "global": []} for s in SECTORS}

    for a in articles:
        sid = a["sector_id"]
        if not sid or sid not in bucket:
            continue
        reg = a["region"]
        bucket[sid][reg][a["sentiment"]] += 1
        if reg == "vn":
            vn_sector_totals[sid] += 1
        else:
            global_sector_totals[sid] += 1
        evidence_pool[sid][reg].append(a)

    max_vn_vol = max(vn_sector_totals.values(), default=1) or 1
    max_gl_vol = max(global_sector_totals.values(), default=1) or 1

    sectors_summary = []
    evidence_articles = []

    for s in SECTORS:
        sid = s["id"]
        vn_c = bucket[sid]["vn"]
        gl_c = bucket[sid]["global"]

        vn_pos, vn_neg, vn_neu = vn_c["positive"], vn_c["negative"], vn_c["neutral"]
        gl_pos, gl_neg, gl_neu = gl_c["positive"], gl_c["negative"], gl_c["neutral"]
        vn_tot = vn_pos + vn_neg + vn_neu
        gl_tot = gl_pos + gl_neg + gl_neu

        vn_score = smoothed_score(vn_pos, vn_neg)
        gl_score = smoothed_score(gl_pos, gl_neg)

        # Chỉ số Tiềm năng Tương lai (0–100) kết hợp sức khỏe việc làm + độ nóng toàn cầu & VN
        gl_norm = (gl_score + 100) / 2
        vn_norm = (vn_score + 100) / 2
        gl_vol_norm = (gl_tot / max_gl_vol) * 100
        vn_vol_norm = (vn_tot / max_vn_vol) * 100
        potential_index = round(
            0.35 * gl_norm + 0.30 * vn_norm + 0.20 * gl_vol_norm + 0.15 * vn_vol_norm,
            1
        )

        quad = quadrant_label(gl_score, vn_score)
        sectors_summary.append({
            "id": sid,
            "name": s["name"],
            "global_total": gl_tot,
            "global_pos": gl_pos,
            "global_neg": gl_neg,
            "global_neu": gl_neu,
            "global_score": gl_score,
            "vn_total": vn_tot,
            "vn_pos": vn_pos,
            "vn_neg": vn_neg,
            "vn_neu": vn_neu,
            "vn_score": vn_score,
            "gap_global_minus_vn": round(gl_score - vn_score, 1),
            "potential_index": potential_index,
            "quadrant_code": quad["code"],
            "quadrant_label": quad["label"],
            "advice": quad["advice"],
        })

        # Chọn các bài bằng chứng rõ nét nhất (ưu tiên bài có điểm tín hiệu cao, sau đó mới nhất)
        for reg in ("vn", "global"):
            pool = evidence_pool[sid][reg]
            pool.sort(key=lambda x: (0 if x["sentiment"] != "neutral" else 1, -abs(x["net"]), x.get("sort_ts", "") == ""))
            for art in pool[:MAX_EVIDENCE_PER_SECTOR_REGION]:
                evidence_articles.append({
                    "title": art["title"],
                    "url": art["url"],
                    "source": art["source"],
                    "date": art["date"],
                    "region": art["region"],
                    "sector_id": art["sector_id"],
                    "sector_name": art["sector_name"],
                    "sentiment": art["sentiment"],
                    "net": art["net"],
                    "hits": art["pos_hits"] if art["sentiment"] == "positive" else (art["neg_hits"] if art["sentiment"] == "negative" else []),
                })

    # Sắp xếp bảng ngành theo Chỉ số Tiềm năng Tương lai giảm dần
    sectors_summary.sort(key=lambda x: -x["potential_index"])

    # Tổng quan toàn thị trường
    vn_all = [a for a in articles if a["region"] == "vn"]
    gl_all = [a for a in articles if a["region"] == "global"]
    vn_pos_all = sum(1 for a in vn_all if a["sentiment"] == "positive")
    vn_neg_all = sum(1 for a in vn_all if a["sentiment"] == "negative")
    gl_pos_all = sum(1 for a in gl_all if a["sentiment"] == "positive")
    gl_neg_all = sum(1 for a in gl_all if a["sentiment"] == "negative")

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "feeds_total": len(FEED_CONFIGS),
        "feeds_ok": ok_feeds,
        "feeds_failed": failed_feeds,

        "total_scanned": len(articles),
        "vn_scanned": len(vn_all),
        "global_scanned": len(gl_all),

        "vn_overall_pos": vn_pos_all,
        "vn_overall_neg": vn_neg_all,
        "vn_overall_score": smoothed_score(vn_pos_all, vn_neg_all),

        "global_overall_pos": gl_pos_all,
        "global_overall_neg": gl_neg_all,
        "global_overall_score": smoothed_score(gl_pos_all, gl_neg_all),

        "top_potential_sector": sectors_summary[0] if sectors_summary else None,
        "wave_coming_sectors": [s["name"] for s in sectors_summary if s["quadrant_code"] == "wave_coming"],
        "sectors": sectors_summary,
        "evidence_articles": evidence_articles,
    }

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(
        f"HOÀN TẤT! Quét được {len(articles)} bài duy nhất "
        f"(VN: {len(vn_all)}, Thế giới: {len(gl_all)}) | "
        f"Top tiềm năng: {sectors_summary[0]['name'] if sectors_summary else '--'} "
        f"({ok_feeds}/{len(FEED_CONFIGS)} nguồn OK)"
    )


if __name__ == "__main__":
    main()
