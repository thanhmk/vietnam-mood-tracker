import html
import json
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import requests

OUT_FILE = "vietnam_mood.json"
WINDOW_DAYS = 14
MAX_FEED_ITEMS = 100
MAX_FULLTEXT_FETCH = 240
MAX_HTML_BYTES = 260_000
MAX_BODY_CHARS = 3_600
MAX_EVIDENCE_PER_SECTOR_REGION = 24

RSS_WORKERS = 6
ARTICLE_WORKERS = 12

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}

# Các trang khóa trả phí / chặn bot mạnh -> bỏ qua bước tải toàn văn, dùng RSS summary
PAYWALL_DOMAINS = (
    "nytimes.com",
    "wsj.com",
    "ft.com",
    "bloomberg.com",
    "economist.com",
    "barrons.com",
    "businessinsider.com",
)

# Các dòng rác/điều hướng thường lẫn trong thẻ <p>
BOILERPLATE_MARKERS = (
    "cookie", "privacy policy", "terms of service", "all rights reserved",
    "sign up for", "newsletter", "subscribe", "read more:", "advertisement",
    "bản quyền thuộc", "đăng nhập để", "theo dõi chúng tôi", "tải ứng dụng",
    "chính sách bảo mật", "điều khoản sử dụng", "bình luận của bạn",
    "gửi tòa soạn", "email liên hệ", "liên hệ quảng cáo", "giấy phép hoạt động",
)

SECTORS = [
    {
        "id": "ai_data",
        "name": "AI & Dữ liệu",
        "vi_query": '(AI OR "trí tuệ nhân tạo" OR "dữ liệu" OR "data analyst" OR "data engineer") (tuyển OR "nhân lực" OR "việc làm" OR "sa thải" OR "lương") when:14d',
        "en_query": '("artificial intelligence" OR "AI" OR "data science" OR "data engineer" OR "machine learning") (hiring OR jobs OR layoffs OR "talent shortage" OR demand) when:14d',
        "vi_kw": [
            "trí tuệ nhân tạo", "dữ liệu", "khoa học dữ liệu", "phân tích dữ liệu",
            "học máy", "chatgpt", "openai", "gemini", "claude", "data analyst",
            "data engineer", "ai engineer", "big data", "mô hình ngôn ngữ",
        ],
        "en_kw": [
            "artificial intelligence", "machine learning", "data science",
            "data scientist", "data engineer", "data analyst", "analytics",
            "llm", "genai", "generative ai", "openai", "anthropic", "chatgpt",
            "deepmind", "ai agent", "ai model", "ai talent",
        ],
        "abbr": ["AI", "ML", "BI", "LLM"],
    },
    {
        "id": "software_it",
        "name": "Phần mềm & CNTT",
        "vi_query": '("công nghệ thông tin" OR "lập trình" OR "phần mềm" OR "an ninh mạng" OR "IT") (tuyển OR "việc làm" OR "sa thải" OR "cắt giảm" OR "lương") when:14d',
        "en_query": '("software engineer" OR "tech jobs" OR cybersecurity OR cloud OR developer) (hiring OR layoffs OR jobs OR recruiting OR cuts) when:14d',
        "vi_kw": [
            "công nghệ thông tin", "phần mềm", "lập trình", "lập trình viên",
            "an ninh mạng", "điện toán đám mây", "kỹ sư phần mềm", "chuyển đổi số",
            "developer", "devops", "cybersecurity", "cloud", "startup công nghệ",
            "fpt software", "kỹ sư it", "gia công phần mềm",
        ],
        "en_kw": [
            "software", "developer", "programmer", "coding", "software engineer",
            "cybersecurity", "cloud computing", "aws", "azure", "devops", "saas",
            "big tech", "tech worker", "tech workers", "tech industry", "it jobs",
            "tech layoffs", "tech hiring", "microsoft", "google", "amazon", "meta",
        ],
        "abbr": ["IT", "SaaS", "CTO", "QA"],
    },
    {
        "id": "semiconductor_mfg",
        "name": "Bán dẫn & Sản xuất CNC",
        "vi_query": '("bán dẫn" OR "vi mạch" OR "chip" OR "điện tử" OR "xe điện" OR "robot" OR "nhà máy") (tuyển OR "nhân lực" OR "việc làm" OR "mở rộng" OR "cắt giảm") when:14d',
        "en_query": '(semiconductor OR chipmaker OR "EV" OR robotics OR manufacturing OR factory) (hiring OR jobs OR layoffs OR plant OR workforce OR shortage) when:14d',
        "vi_kw": [
            "bán dẫn", "vi mạch", "chip", "sản xuất", "nhà máy",
            "công nghiệp công nghệ cao", "điện tử", "xe điện", "tự động hóa",
            "robot", "vinfast", "samsung", "foxconn", "intel", "nvidia", "khu công nghiệp",
        ],
        "en_kw": [
            "semiconductor", "chip", "chipmaker", "tsmc", "nvidia", "intel", "amd",
            "micron", "factory", "manufacturing", "plant", "robotics", "robot",
            "automation", "electric vehicle", "tesla", "industrial", "hardware",
            "electronics", "foundry", "fab",
        ],
        "abbr": ["EV", "IC", "OEM"],
    },
    {
        "id": "finance_banking",
        "name": "Tài chính – Ngân hàng",
        "vi_query": '("ngân hàng" OR "tài chính" OR "fintech" OR "kế toán" OR "kiểm toán" OR "chứng khoán") (tuyển OR "nhân sự" OR "sa thải" OR "thưởng" OR "lương") when:14d',
        "en_query": '(banking OR finance OR fintech OR accounting OR "Wall Street" OR "Goldman" OR JPMorgan) (hiring OR layoffs OR jobs OR bonus OR cuts) when:14d',
        "vi_kw": [
            "ngân hàng", "tài chính", "fintech", "kế toán", "kiểm toán",
            "chứng khoán", "bảo hiểm", "quỹ đầu tư", "tín dụng", "ngân hàng số",
            "thẩm định", "tư vấn tài chính",
        ],
        "en_kw": [
            "bank", "banking", "finance", "financial", "fintech", "accounting",
            "accountant", "audit", "wall street", "goldman", "jpmorgan", "citigroup",
            "hsbc", "hedge fund", "insurance", "wealth management", "asset management",
            "investment bank", "banker",
        ],
        "abbr": ["CFO", "CPA", "VC"],
    },
    {
        "id": "marketing_ecom",
        "name": "Marketing & TMĐT",
        "vi_query": '(marketing OR "thương mại điện tử" OR "bán lẻ" OR "sales" OR "shopee" OR "tiktok shop") (tuyển OR "việc làm" OR "nhân sự" OR "sa thải" OR "tăng trưởng") when:14d',
        "en_query": '(marketing OR "e-commerce" OR ecommerce OR retail OR advertising OR agency) (hiring OR layoffs OR jobs OR cuts OR workforce) when:14d',
        "vi_kw": [
            "marketing", "thương mại điện tử", "tmđt", "bán lẻ", "truyền thông",
            "quảng cáo", "shopee", "tiktok", "lazada", "sales", "livestream",
            "sáng tạo nội dung", "brand", "tiếp thị", "nhân viên bán hàng",
        ],
        "en_kw": [
            "marketing", "advertising", "ad agency", "ecommerce", "e-commerce",
            "retail", "retailer", "retail jobs", "sales team", "media", "creator",
            "content creator", "brand", "shopify", "tiktok shop",
        ],
        "abbr": ["PR", "SEO", "KOL", "FMCG"],
    },
    {
        "id": "logistics",
        "name": "Logistics & Chuỗi cung ứng",
        "vi_query": '(logistics OR "chuỗi cung ứng" OR "xuất nhập khẩu" OR "cảng biển" OR "hàng không" OR "giao nhận") (tuyển OR "nhân lực" OR "việc làm" OR "mở rộng" OR "cắt giảm") when:14d',
        "en_query": '(logistics OR "supply chain" OR shipping OR freight OR aviation OR airline OR warehouse) (hiring OR layoffs OR jobs OR workers OR expansion) when:14d',
        "vi_kw": [
            "logistics", "chuỗi cung ứng", "xuất nhập khẩu", "cảng biển", "vận tải",
            "kho bãi", "giao nhận", "hàng không", "chuyển phát", "shipper",
            "tài xế", "container", "sân bay",
        ],
        "en_kw": [
            "logistics", "supply chain", "shipping", "freight", "warehouse",
            "delivery", "airline", "aviation", "airport", "cargo", "port",
            "ups", "fedex", "dhl", "maersk", "trucking", "driver",
        ],
        "abbr": ["XNK"],
    },
    {
        "id": "green_energy",
        "name": "Năng lượng xanh & ESG",
        "vi_query": '("năng lượng xanh" OR "năng lượng tái tạo" OR "điện gió" OR "điện mặt trời" OR "ESG" OR "carbon") (tuyển OR "nhân lực" OR "việc làm" OR "đầu tư" OR "dự án") when:14d',
        "en_query": '("clean energy" OR renewable OR solar OR "wind power" OR "green jobs" OR ESG OR sustainability) (hiring OR jobs OR layoffs OR investment OR boom) when:14d',
        "vi_kw": [
            "năng lượng xanh", "năng lượng tái tạo", "điện gió", "điện mặt trời",
            "điện hạt nhân", "tín chỉ carbon", "chuyển dịch xanh", "phát triển bền vững",
            "pin lưu trữ", "hydrogen", "net zero", "kiểm kê khí nhà kính",
        ],
        "en_kw": [
            "clean energy", "renewable", "solar", "wind power", "green energy",
            "green jobs", "sustainability", "decarbonization", "battery plant",
            "hydrogen", "carbon credit", "climate tech", "nuclear energy",
            "power grid", "net zero",
        ],
        "abbr": ["ESG", "LNG"],
    },
    {
        "id": "healthcare",
        "name": "Y tế, Dược & Sinh học",
        "vi_query": '("y tế" OR "bệnh viện" OR "bác sĩ" OR "dược phẩm" OR "điều dưỡng" OR "công nghệ sinh học") (tuyển OR "nhân lực" OR "thiếu" OR "lương" OR "việc làm") when:14d',
        "en_query": '(healthcare OR hospital OR nursing OR biotech OR pharma OR pharmaceutical) (hiring OR shortage OR jobs OR layoffs OR demand) when:14d',
        "vi_kw": [
            "y tế", "bệnh viện", "bác sĩ", "điều dưỡng", "dược phẩm", "dược sĩ",
            "công nghệ sinh học", "y khoa", "chăm sóc sức khỏe", "nha khoa",
            "xét nghiệm", "phòng khám", "y tá",
        ],
        "en_kw": [
            "healthcare", "hospital", "doctor", "nurse", "nursing", "medical",
            "pharma", "pharmaceutical", "biotech", "biotechnology", "clinical",
            "health worker", "therapist", "radiologist", "life sciences",
        ],
        "abbr": [],
    },
]

SECTOR_MAP = {s["id"]: s for s in SECTORS}


def google_news_url(query, region):
    q = urllib.parse.quote(query)
    if region == "vn":
        return f"https://news.google.com/rss/search?q={q}&hl=vi&gl=VN&ceid=VN:vi"
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


# Không còn gán cứng sector_hint = "software_it" cho các trang công nghệ tổng hợp
FEED_CONFIGS = [
    # --- Báo Việt Nam trực tiếp ---
    {"name": "VnExpress Kinh doanh", "url": "https://vnexpress.net/rss/kinh-doanh.rss", "region": "vn", "sector_hint": None},
    {"name": "VnExpress Số hóa", "url": "https://vnexpress.net/rss/so-hoa.rss", "region": "vn", "sector_hint": None},
    {"name": "VnExpress KHCN", "url": "https://vnexpress.net/rss/khoa-hoc-cong-nghe.rss", "region": "vn", "sector_hint": None},
    {"name": "VnExpress Giáo dục", "url": "https://vnexpress.net/rss/giao-duc.rss", "region": "vn", "sector_hint": None},
    {"name": "VnExpress Mới nhất", "url": "https://vnexpress.net/rss/tin-moi-nhat.rss", "region": "vn", "sector_hint": None},
    {"name": "Tuổi Trẻ Kinh doanh", "url": "https://tuoitre.vn/rss/kinh-doanh.rss", "region": "vn", "sector_hint": None},
    {"name": "Tuổi Trẻ Giáo dục", "url": "https://tuoitre.vn/rss/giao-duc.rss", "region": "vn", "sector_hint": None},
    {"name": "Tuổi Trẻ Mới nhất", "url": "https://tuoitre.vn/rss/tin-moi-nhat.rss", "region": "vn", "sector_hint": None},
    {"name": "Thanh Niên Kinh tế", "url": "https://thanhnien.vn/rss/kinh-te.rss", "region": "vn", "sector_hint": None},
    {"name": "Thanh Niên Trang chủ", "url": "https://thanhnien.vn/rss/home.rss", "region": "vn", "sector_hint": None},
    {"name": "Dân trí Trang chủ", "url": "https://dantri.com.vn/rss/home.rss", "region": "vn", "sector_hint": None},
    {"name": "Google News VN (Việc làm)", "url": google_news_url('("tuyển dụng" OR "sa thải" OR "thị trường lao động" OR "cơ hội việc làm" OR "thất nghiệp") when:14d', "vn"), "region": "vn", "sector_hint": None},

    # --- Báo Thế giới trực tiếp ---
    {"name": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml", "region": "global", "sector_hint": None},
    {"name": "BBC Technology", "url": "https://feeds.bbci.co.uk/news/technology/rss.xml", "region": "global", "sector_hint": None},
    {"name": "The Guardian Business", "url": "https://www.theguardian.com/business/rss", "region": "global", "sector_hint": None},
    {"name": "The Guardian Tech", "url": "https://www.theguardian.com/technology/rss", "region": "global", "sector_hint": None},
    {"name": "TechCrunch", "url": "https://techcrunch.com/feed/", "region": "global", "sector_hint": None},
    {"name": "The Verge", "url": "https://www.theverge.com/rss/index.xml", "region": "global", "sector_hint": None},
    {"name": "NYT Business", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml", "region": "global", "sector_hint": None},
    {"name": "NYT Technology", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml", "region": "global", "sector_hint": None},
    {"name": "CNBC Top News", "url": "https://www.cnbc.com/id/100003114/device/rss/rss.html", "region": "global", "sector_hint": None},
    {"name": "Google News Global (Jobs)", "url": google_news_url('("job market" OR layoffs OR "hiring surge" OR "talent shortage" OR "unemployment") when:14d', "global"), "region": "global", "sector_hint": None},
]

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


# =========================================================================
# TỪ ĐIỂN CHẤM ĐIỂM VIỆC LÀM (PHÂN TẦNG CỐT LÕI + ĐẢO NGHĨA + BỔ TRỢ)
# =========================================================================

# 1. Cụm đảo nghĩa: Tiêu cực bị phủ định -> thành Tích cực (Cốt lõi)
RELIEF_TO_POS = {
    "giảm thất nghiệp": 2.5, "thất nghiệp giảm": 2.5, "thất nghiệp ở mức thấp": 2.5,
    "tỷ lệ thất nghiệp thấp": 2.5, "không sa thải": 2.5, "chưa sa thải": 2.0,
    "tránh sa thải": 2.5, "hạn chế sa thải": 2.0, "chặn đà sa thải": 2.5,
    "ngừng sa thải": 2.5, "không cắt giảm nhân sự": 2.5, "giảm cắt giảm": 2.0,
    "giữ nguyên nhân sự": 2.0, "tăng cơ hội việc làm": 3.0, "thoát khỏi sa thải": 2.5,
    "unemployment falls": 2.5, "unemployment drops": 2.5, "unemployment declined": 2.5,
    "unemployment hits low": 2.5, "lower unemployment": 2.5, "fewer layoffs": 2.5,
    "no layoffs": 2.5, "without layoffs": 2.0, "avoid layoffs": 2.5,
    "avoids layoffs": 2.5, "avoided layoffs": 2.5, "rules out layoffs": 2.5,
    "ruled out layoffs": 2.5, "no job cuts": 2.5, "not cutting jobs": 2.5,
    "halted layoffs": 2.5, "reversing layoffs": 2.5, "jobless claims fall": 2.0,
    "jobless claims drop": 2.0,
}

# 2. Cụm đảo nghĩa: Tích cực bị phủ định -> thành Tiêu cực (Cốt lõi)
NEGATED_TO_NEG = {
    "đóng băng tuyển dụng": 3.0, "ngừng tuyển dụng": 3.0, "tạm dừng tuyển dụng": 2.5,
    "dừng tuyển dụng": 2.5, "không tuyển dụng": 2.5, "ngừng tuyển": 2.5,
    "tạm dừng tuyển": 2.5, "hạn chế tuyển dụng": 2.0, "chưa tuyển dụng": 2.0,
    "giảm tuyển dụng": 2.5, "sụt giảm tuyển dụng": 2.5, "khó tuyển dụng": 1.5,
    "hiring freeze": 3.0, "freeze hiring": 3.0, "freezes hiring": 3.0,
    "stopped hiring": 2.5, "stop hiring": 2.5, "stops hiring": 2.5,
    "paused hiring": 2.5, "pause hiring": 2.5, "halts hiring": 2.5,
    "halted hiring": 2.5, "no longer hiring": 2.5, "not hiring": 2.5,
    "slows hiring": 2.0, "slowing hiring": 2.0, "fewer job openings": 2.5,
    "no new hires": 2.5, "cut hiring": 2.5, "cuts hiring": 2.5,
}

# 3. Tín hiệu việc làm cốt lõi — Tích cực
CORE_POS = {
    "tuyển dụng ồ ạt": 3.0, "thiếu hụt nhân lực": 3.0, "khát nhân lực": 3.0,
    "cơn khát nhân lực": 3.0, "bùng nổ tuyển dụng": 3.0, "mở rộng tuyển dụng": 3.0,
    "tuyển hàng nghìn": 3.0, "tuyển hàng trăm": 3.0, "săn đón nhân tài": 3.0,
    "tăng lương": 2.5, "tăng thưởng": 2.5, "thưởng tết cao": 2.5, "lương nghìn đô": 2.5,
    "tuyển dụng": 2.0, "tuyển thêm": 2.0, "tuyển nhân sự": 2.0, "tuyển kỹ sư": 2.0,
    "tạo việc làm": 2.0, "việc làm mới": 2.0, "cơ hội việc làm": 2.0,
    "nhu cầu tuyển dụng": 2.5, "nhu cầu nhân lực": 2.0, "thiếu nhân lực": 2.5,
    "nhân lực chất lượng cao": 2.0, "thu nhập hấp dẫn": 2.0, "thu nhập cao": 2.0,
    "đãi ngộ tốt": 2.0, "hút nhân tài": 2.0, "mở rộng sản xuất": 2.0,
    "mở nhà máy": 2.0, "xây nhà máy": 2.0, "mở rộng quy mô": 2.0,
    "lương tăng": 2.5, "tuyển gấp": 2.0, "được săn đón": 2.0,

    "talent shortage": 3.0, "skills shortage": 3.0, "worker shortage": 3.0,
    "labor shortage": 3.0, "hiring surge": 3.0, "hiring spree": 3.0,
    "hiring boom": 3.0, "mass hiring": 3.0, "record hiring": 3.0,
    "thousands of jobs": 3.0, "job boom": 3.0, "salary hike": 3.0,
    "pay raise": 2.5, "raises pay": 2.5, "record bonus": 2.5, "big bonus": 2.5,
    "hottest jobs": 2.5, "soaring demand for": 2.5,
    "hiring": 2.0, "hire": 1.5, "hires": 1.8, "recruiting": 2.0,
    "recruitment": 2.0, "job openings": 2.0, "job growth": 2.5,
    "jobs added": 2.5, "adding jobs": 2.5, "create jobs": 2.0, "creating jobs": 2.0,
    "new jobs": 2.0, "expand workforce": 2.5, "expanding workforce": 2.5,
    "expanding team": 2.0, "new factory": 2.0, "new plant": 2.0,
    "high demand": 2.0, "rising demand": 2.0, "wage growth": 2.0, "higher wages": 2.0,
    "raises salaries": 2.5,
}

# 4. Tín hiệu việc làm cốt lõi — Tiêu cực
CORE_NEG = {
    "sa thải hàng loạt": 3.0, "làn sóng sa thải": 3.0, "cắt giảm hàng loạt": 3.0,
    "cắt giảm nhân sự": 3.0, "cắt giảm lao động": 3.0, "cắt giảm việc làm": 3.0,
    "mất việc làm": 3.0, "nguy cơ mất việc": 2.5, "đóng cửa nhà máy": 3.0,
    "thất nghiệp tăng": 3.0, "nghỉ việc hàng loạt": 3.0, "tinh giản biên chế": 2.5,
    "thay thế con người": 2.5, "nợ lương": 2.5, "phá sản": 2.5, "giải thể": 2.5,
    "sa thải": 2.2, "cắt giảm": 1.8, "mất việc": 2.5, "thất nghiệp": 2.2,
    "chấm dứt hợp đồng": 2.5, "giảm lương": 2.5, "lương giảm": 2.5,
    "cắt thưởng": 2.5, "chậm lương": 2.0, "khó xin việc": 2.5,
    "thu hẹp sản xuất": 2.5, "dư thừa nhân lực": 2.0, "cắt giảm chi phí nhân sự": 2.5,

    "mass layoffs": 3.0, "massive layoffs": 3.0, "lay off": 2.5, "lays off": 2.5,
    "laid off": 2.5, "job cuts": 3.0, "cut jobs": 3.0, "cuts jobs": 3.0,
    "slashing jobs": 3.0, "slash jobs": 3.0, "slash workforce": 3.0,
    "eliminates jobs": 3.0, "eliminate jobs": 3.0, "job losses": 3.0,
    "plant closure": 3.0, "factory closure": 3.0, "replaced by ai": 3.0,
    "replace workers": 2.5, "displace workers": 2.5, "bankruptcy": 2.5,
    "layoff": 2.2, "layoffs": 2.2, "redundancies": 2.5, "downsizing": 2.5,
    "restructuring": 1.6, "unemployment": 2.0, "jobless": 2.2,
    "pay cut": 2.5, "wage freeze": 2.5, "harder to find a job": 2.5,
    "workforce reduction": 3.0, "headcount reduction": 3.0, "headcount cuts": 3.0,
    "shutting down": 2.2, "axed jobs": 2.5, "firing": 2.0,
}

# 5. Từ bổ trợ ngữ cảnh (chỉ cộng điểm khi bài ĐÃ có ít nhất 1 tín hiệu cốt lõi)
SUPPORT_POS = {
    "rót vốn": 1.0, "đầu tư tỷ đô": 1.0, "đầu tư mạnh": 1.0, "khởi sắc": 1.0,
    "tăng trưởng mạnh": 1.0, "đào tạo": 0.8, "mở rộng": 0.6, "tiềm năng": 0.6,
    "bùng nổ": 0.8, "phục hồi": 0.8, "lãi lớn": 0.8, "tuyển": 0.8,
    "funding": 0.8, "investment": 0.7, "expansion": 0.8, "expand": 0.6,
    "booming": 1.0, "thriving": 1.0, "resilient": 0.8, "upskill": 0.8,
    "strong demand": 1.0, "recovery": 0.8, "record profit": 0.8, "boost": 0.6,
}

SUPPORT_NEG = {
    "thua lỗ": 1.0, "đình trệ": 1.0, "sụt giảm": 0.8, "khó khăn": 0.6,
    "chững lại": 0.8, "ế ẩm": 0.8, "cảnh báo": 0.6, "bất ổn": 0.6,
    "cắt lỗ": 0.8, "đóng cửa": 1.0, "chậm lại": 0.7, "thu hẹp": 0.8,
    "slowdown": 0.9, "slump": 0.9, "shrinking": 0.9, "struggling": 0.8,
    "tightening": 0.7, "weak demand": 1.0, "turmoil": 0.7, "cutback": 0.9,
    "cutbacks": 0.9, "bankrupt": 1.0, "losses": 0.7, "recession": 0.9,
}

# Pre-compile regex theo thứ tự cụm dài -> ngắn
def _compile_lexicon(lex):
    return [
        (phrase, float(weight), re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"))
        for phrase, weight in sorted(lex.items(), key=lambda x: -len(x[0]))
    ]

RX_RELIEF_POS = _compile_lexicon(RELIEF_TO_POS)
RX_NEGATED_NEG = _compile_lexicon(NEGATED_TO_NEG)
RX_CORE_POS = _compile_lexicon(CORE_POS)
RX_CORE_NEG = _compile_lexicon(CORE_NEG)
RX_SUP_POS = _compile_lexicon(SUPPORT_POS)
RX_SUP_NEG = _compile_lexicon(SUPPORT_NEG)

# Pre-compile keyword regexes phân ngành
for _sec in SECTORS:
    _sec["_vi_rx"] = [(kw, re.compile(r"(?<!\w)" + re.escape(kw) + r"(?!\w)")) for kw in _sec["vi_kw"]]
    _sec["_en_rx"] = [(kw, re.compile(r"(?<!\w)" + re.escape(kw) + r"(?!\w)")) for kw in _sec["en_kw"]]
    _sec["_ab_rx"] = [(ab, re.compile(r"(?<!\w)" + re.escape(ab) + r"(?!\w)")) for ab in _sec["abbr"]]


# =========================================================================
# PARSER HTML NỘI DUNG BÀI BÁO (DÙNG THƯ VIỆN CHUẨN PYTHON)
# =========================================================================
class ArticleHTMLParser(HTMLParser):
    SKIP_TAGS = {
        "script", "style", "noscript", "svg", "iframe",
        "header", "footer", "nav", "aside", "form", "button",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip_stack = []
        self.in_article_depth = 0
        self.in_p = False
        self.cur_buf = []
        self.article_paras = []
        self.all_paras = []
        self.meta_desc = ""
        self.total_chars = 0

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        attrs_dict = {k.lower(): (v or "") for k, v in attrs}

        if t == "meta" and not self.meta_desc:
            key = (attrs_dict.get("property") or attrs_dict.get("name") or "").lower()
            if key in ("og:description", "description", "twitter:description"):
                val = clean_whitespace(attrs_dict.get("content", ""))
                if len(val) >= 45:
                    self.meta_desc = val

        if t in self.SKIP_TAGS:
            self.skip_stack.append(t)
            return
        if self.skip_stack:
            return

        if t in ("article", "main"):
            self.in_article_depth += 1
        if t == "p":
            self.in_p = True
            self.cur_buf = []

    def handle_endtag(self, tag):
        t = tag.lower()
        if self.skip_stack:
            if t == self.skip_stack[-1]:
                self.skip_stack.pop()
            elif t in self.skip_stack:
                while self.skip_stack and self.skip_stack[-1] != t:
                    self.skip_stack.pop()
                if self.skip_stack:
                    self.skip_stack.pop()
            return

        if t == "p" and self.in_p:
            self.in_p = False
            text = clean_whitespace("".join(self.cur_buf))
            self.cur_buf = []
            if is_valid_paragraph(text) and self.total_chars < MAX_BODY_CHARS:
                self.all_paras.append(text)
                if self.in_article_depth > 0:
                    self.article_paras.append(text)
                self.total_chars += len(text)
        elif t in ("article", "main") and self.in_article_depth > 0:
            self.in_article_depth -= 1

    def handle_data(self, data):
        if self.in_p and not self.skip_stack:
            self.cur_buf.append(data)


def clean_whitespace(raw):
    return re.sub(r"\s+", " ", html.unescape(str(raw or "")).replace("\xa0", " ")).strip()


def strip_html_text(raw):
    return clean_whitespace(re.sub(r"<[^>]+>", " ", str(raw or "")))


def is_valid_paragraph(text):
    if len(text) < 42 or len(text.split()) < 8:
        return False
    low = text.lower()
    if any(m in low for m in BOILERPLATE_MARKERS):
        return False
    return True


def local_tag(tag):
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def clean_google_title(title, source_name):
    t = strip_html_text(title)
    if source_name and t.endswith(f" - {source_name}"):
        t = t[: -(len(source_name) + 3)].strip()
    return t


def normalize_for_cmp(text):
    return re.sub(r"\W+", " ", text.lower()).strip()


def clean_rss_summary(raw_summary, title):
    txt = strip_html_text(raw_summary)
    if len(txt) < 35:
        return ""
    norm_t = normalize_for_cmp(title)
    norm_s = normalize_for_cmp(txt)
    if not norm_s:
        return ""
    # Loại bỏ trường hợp Google News chỉ lặp lại tiêu đề + tên báo
    if norm_s == norm_t or (norm_s.startswith(norm_t) and len(norm_s) - len(norm_t) < 45):
        return ""
    return txt[:1200]


def is_google_news_url(url):
    return "news.google.com/" in str(url or "").lower()


def is_paywalled(url):
    u = str(url or "").lower()
    return any(dom in u for dom in PAYWALL_DOMAINS)


def parse_pubdate(raw_date):
    if not raw_date:
        return "", None
    s = raw_date.strip()
    dt = None
    try:
        dt = parsedate_to_datetime(s)
    except Exception:
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return "", None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt_utc = dt.astimezone(timezone.utc)
    return dt_utc.strftime("%d/%m"), dt_utc


# Thread-local Session giúp tăng tốc keep-alive an toàn đa luồng
_tls = threading.local()

def get_session():
    if not hasattr(_tls, "session"):
        s = requests.Session()
        s.headers.update(HEADERS)
        _tls.session = s
    return _tls.session


def fetch_rss_feed(cfg):
    s = get_session()
    r = s.get(cfg["url"], timeout=(5, 14))
    r.raise_for_status()
    root = ET.fromstring(r.content)
    cutoff = datetime.now(timezone.utc) - timedelta(days=WINDOW_DAYS)
    items = []

    for elem in root.iter():
        tag = local_tag(elem.tag)
        if tag not in ("item", "entry"):
            continue

        title = link = pub_raw = desc_raw = content_raw = ""
        src_name = cfg["name"]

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
            elif ctag in ("description", "summary") and not desc_raw:
                desc_raw = child.text or ""
            elif ctag in ("encoded", "content") and not content_raw:
                content_raw = child.text or ""
            elif ctag == "source" and child.text:
                src_name = child.text.strip()

        title = clean_google_title(title, src_name)
        link = link.strip()
        if not title or not link:
            continue

        date_disp, dt_utc = parse_pubdate(pub_raw)
        if dt_utc and dt_utc < cutoff:
            continue

        raw_sum = content_raw if len(content_raw) > len(desc_raw) else desc_raw
        summary = clean_rss_summary(raw_sum, title)

        items.append({
            "title": title,
            "url": link,
            "source": strip_html_text(src_name) or cfg["name"],
            "date": date_disp,
            "sort_ts": dt_utc.isoformat() if dt_utc else "",
            "region": cfg["region"],
            "sector_hint": cfg["sector_hint"],
            "rss_summary": summary,
            "body_text": "",
            "analysis_level": "summary" if summary else "title",
        })
        if len(items) >= MAX_FEED_ITEMS:
            break

    return items


def fetch_article_body(url):
    """Tải tối đa 260KB HTML sạch để trích xuất đoạn <p> nội dung chính."""
    s = get_session()
    with s.get(url, timeout=(4, 6), stream=True, allow_redirects=True) as r:
        if r.status_code != 200:
            return "", ""
        ctype = r.headers.get("Content-Type", "").lower()
        if "html" not in ctype and "text" not in ctype:
            return "", ""

        chunks = []
        total = 0
        for chunk in r.iter_content(chunk_size=16_384):
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total >= MAX_HTML_BYTES:
                break

        raw_bytes = b"".join(chunks)
        enc = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else "utf-8"
        try:
            html_str = raw_bytes.decode(enc, errors="ignore")
        except LookupError:
            html_str = raw_bytes.decode("utf-8", errors="ignore")

    parser = ArticleHTMLParser()
    parser.feed(html_str)

    # Ưu tiên thẻ <p> bên trong <article>/<main> nếu đủ dài
    paras = parser.article_paras if len(parser.article_paras) >= 2 else parser.all_paras
    dedup = []
    seen_p = set()
    for p in paras:
        key = p[:60].lower()
        if key not in seen_p:
            seen_p.add(key)
            dedup.append(p)

    body = " ".join(dedup)[:MAX_BODY_CHARS]
    return body, parser.meta_desc


# =========================================================================
# PHÂN LOẠI NGÀNH & CHẤM ĐIỂM NỘI DUNG CÓ TRỌNG SỐ
# =========================================================================
def classify_sector_with_content(title, content, region, sector_hint):
    scores = Counter()
    t_low = title.lower()
    c_low = (content or "").lower()[:2500]
    kw_key = "_vi_rx" if region == "vn" else "_en_rx"

    for sec in SECTORS:
        s_val = 0
        for _, rx in sec[kw_key]:
            if rx.search(t_low):
                s_val += 3
            elif c_low and rx.search(c_low):
                s_val += 1
        for _, rx in sec["_ab_rx"]:
            if rx.search(title):
                s_val += 3
            elif content and rx.search(content[:2500]):
                s_val += 1
        if s_val > 0:
            scores[sec["id"]] = s_val

    if scores:
        best_id, best_score = scores.most_common(1)[0]
        # Nếu bài từ feed chung, yêu cầu điểm khớp đủ rõ (>= 2) hoặc có gợi ý từ khóa
        if sector_hint is None and best_score < 2:
            return None
        return best_id
    return sector_hint


def _scan_zone(text, zone_weight, is_body, core_pos_hits, core_neg_hits, sup_pos_hits, sup_neg_hits):
    """Quét 1 vùng văn bản: xử lý đảo nghĩa trước -> tín hiệu cốt lõi -> từ bổ trợ."""
    if not text:
        return 0.0, 0.0, False

    buf = text.lower()
    pos_pts = 0.0
    neg_pts = 0.0
    has_core = False

    def apply_group(compiled, target, hit_list, marks_core):
        nonlocal buf, pos_pts, neg_pts, has_core
        for phrase, w, rx in compiled:
            if is_body:
                matches = rx.findall(buf)
                if matches:
                    cnt = min(len(matches), 2)
                    # Lần lặp thứ 2 chỉ tính nửa trọng số để không thổi phồng điểm
                    eff_mult = 1.0 if cnt == 1 else 1.5
                    pts = w * zone_weight * eff_mult
                    if target == "pos":
                        pos_pts += pts
                    else:
                        neg_pts += pts
                    if marks_core:
                        has_core = True
                    hit_list.append(phrase)
                    buf = rx.sub(" ", buf)
            else:
                if rx.search(buf):
                    pts = w * zone_weight
                    if target == "pos":
                        pos_pts += pts
                    else:
                        neg_pts += pts
                    if marks_core:
                        has_core = True
                    hit_list.append(phrase)
                    buf = rx.sub(" ", buf)

    apply_group(RX_RELIEF_POS, "pos", core_pos_hits, True)
    apply_group(RX_NEGATED_NEG, "neg", core_neg_hits, True)
    apply_group(RX_CORE_POS, "pos", core_pos_hits, True)
    apply_group(RX_CORE_NEG, "neg", core_neg_hits, True)
    apply_group(RX_SUP_POS, "pos", sup_pos_hits, False)
    apply_group(RX_SUP_NEG, "neg", sup_neg_hits, False)

    return pos_pts, neg_pts, has_core


def unique_keep_order(seq, limit=4):
    seen = set()
    out = []
    for x in seq:
        if x not in seen:
            seen.add(x)
            out.append(x)
        if len(out) >= limit:
            break
    return out


def extract_evidence_snippet(lead, body, priority_hits):
    """Trích xuất đúng 1 câu chứa từ khóa chấm điểm để người đọc kiểm chứng ngay."""
    source_text = clean_whitespace(f"{lead} {body}")
    if not source_text:
        return ""
    sentences = re.split(r"(?<=[.!?…])\s+", source_text)
    if priority_hits:
        hits_low = [h.lower() for h in priority_hits]
        for sent in sentences:
            s_clean = sent.strip()
            if 38 <= len(s_clean) <= 240:
                sl = s_clean.lower()
                if any(h in sl for h in hits_low):
                    return s_clean
    # Fallback: lấy câu đầu tiên đủ nghĩa
    for sent in sentences:
        s_clean = sent.strip()
        if len(s_clean) >= 45:
            return s_clean[:220] + ("…" if len(s_clean) > 220 else "")
    return source_text[:200] + ("…" if len(source_text) > 200 else "")


def score_article_content(art):
    title = art["title"]
    summary = art.get("rss_summary", "")
    body = art.get("body_text", "")
    level = art.get("analysis_level", "title")

    # Tách lead (sapo hoặc 360 ký tự đầu thân bài) và phần thân còn lại
    lead = summary[:450] if summary else body[:380]
    if body:
        body_tail = body[380:] if (not summary and len(body) > 380) else body
        # Tránh chấm lặp lại đoạn sapo nếu sapo trùng ngay đầu thân bài
        if summary and body[:120].lower().startswith(summary[:60].lower()):
            body_tail = body[len(summary):].strip()
    else:
        body_tail = summary[450:] if len(summary) > 450 else ""

    c_pos_hits, c_neg_hits, s_pos_hits, s_neg_hits = [], [], [], []

    tp, tn, tc = _scan_zone(title, 2.5, False, c_pos_hits, c_neg_hits, s_pos_hits, s_neg_hits)
    lp, ln, lc = _scan_zone(lead, 1.5, False, c_pos_hits, c_neg_hits, s_pos_hits, s_neg_hits)
    bp, bn, bc = _scan_zone(body_tail, 1.0, True, c_pos_hits, c_neg_hits, s_pos_hits, s_neg_hits)

    has_core = tc or lc or bc
    total_pos = round(tp + lp + bp, 2)
    total_neg = round(tn + ln + bn, 2)
    net = round(total_pos - total_neg, 2)
    denom = total_pos + total_neg
    dominance = (abs(net) / denom) if denom > 0 else 0.0

    # Chuẩn hóa điểm từng bài về [-100, +100]
    norm_score = round((net / (denom + 3.0)) * 100, 1) if denom > 0 else 0.0

    # Yêu cầu có tín hiệu cốt lõi + vượt ngưỡng + ưu thế rõ ràng để tránh nhiễu bài trung lập
    min_net = 2.0 if level == "full_text" else 1.5
    if has_core and net >= min_net and dominance >= 0.22:
        label = "positive"
    elif has_core and net <= -min_net and dominance >= 0.22:
        label = "negative"
    else:
        label = "neutral"

    pos_hits = unique_keep_order(c_pos_hits + (s_pos_hits if has_core else []), 4)
    neg_hits = unique_keep_order(c_neg_hits + (s_neg_hits if has_core else []), 4)
    snippet_hits = (c_pos_hits + c_neg_hits) if label != "neutral" else (c_pos_hits + c_neg_hits + s_pos_hits + s_neg_hits)
    snippet = extract_evidence_snippet(lead, body, snippet_hits)

    return {
        "sentiment": label,
        "has_core_signal": has_core,
        "net": net,
        "article_score": norm_score,
        "pos_pts": total_pos,
        "neg_pts": total_neg,
        "pos_hits": pos_hits,
        "neg_hits": neg_hits,
        "snippet": snippet,
        "content_chars": len(body) if body else len(summary),
    }


def smoothed_score(pos_count, neg_count, smoothing=3):
    return round(((pos_count - neg_count) / (pos_count + neg_count + smoothing)) * 100, 1)


def quadrant_label(global_score, vn_score):
    if global_score >= 10 and vn_score >= 10:
        return {
            "code": "aligned_growth",
            "label": "Tăng trưởng đồng pha",
            "advice": "Cả Thế giới & Việt Nam đều phát tín hiệu tuyển dụng tích cực.",
        }
    if global_score >= 10 and vn_score < 10:
        return {
            "code": "wave_coming",
            "label": "Sóng sắp về VN",
            "advice": "Quốc tế tăng mạnh hơn VN — cơ hội đón đầu kỹ năng mới.",
        }
    if global_score < 10 and vn_score >= 10:
        return {
            "code": "local_strength",
            "label": "Lợi thế bản địa VN",
            "advice": "Quốc tế chững nhưng thị trường trong nước vẫn hút nhân lực.",
        }
    return {
        "code": "caution",
        "label": "Cẩn trọng / Sàng lọc cao",
        "advice": "Nhiều tín hiệu thắt chặt — cần chuyên môn sâu hoặc kết hợp AI.",
    }


def main():
    t0 = time.time()
    print(f"1. Đang quét song song {len(FEED_CONFIGS)} nguồn RSS...")

    raw_items = []
    ok_feeds = 0
    failed_feeds = []

    with ThreadPoolExecutor(max_workers=RSS_WORKERS) as ex:
        fut_map = {ex.submit(fetch_rss_feed, cfg): cfg["name"] for cfg in FEED_CONFIGS}
        for fut in as_completed(fut_map):
            name = fut_map[fut]
            try:
                items = fut.result()
                raw_items.extend(items)
                ok_feeds += 1
            except Exception as e:
                failed_feeds.append(name)
                print(f"   [LỖI RSS] {name}: {e}")

    # Khử trùng lặp theo URL và tiêu đề chuẩn hóa
    seen_urls = set()
    seen_titles = set()
    articles = []
    for it in raw_items:
        nt = normalize_for_cmp(it["title"])
        if not nt or it["url"] in seen_urls or nt in seen_titles:
            continue
        seen_urls.add(it["url"])
        seen_titles.add(nt)
        articles.append(it)

    # Sắp xếp mới nhất trước
    articles.sort(key=lambda x: x.get("sort_ts", ""), reverse=True)
    print(f"   OK: {ok_feeds}/{len(FEED_CONFIGS)} nguồn | {len(articles)} bài duy nhất trong {WINDOW_DAYS} ngày.")

    # Bước 2: Phân loại sơ bộ để chọn đúng các bài trực tiếp đáng tải toàn văn
    candidates = []
    for a in articles:
        sid = classify_sector_with_content(a["title"], a["rss_summary"], a["region"], a["sector_hint"])
        a["sector_id"] = sid
        if (
            not is_google_news_url(a["url"])
            and not is_paywalled(a["url"])
            and (sid is not None or a["sector_hint"] is not None)
        ):
            candidates.append(a)

    targets = candidates[:MAX_FULLTEXT_FETCH]
    print(f"2. Đang tải toàn văn nội dung song song cho {len(targets)} bài báo trực tiếp...")

    fulltext_ok = 0
    if targets:
        with ThreadPoolExecutor(max_workers=ARTICLE_WORKERS) as ex:
            fut_map = {ex.submit(fetch_article_body, a["url"]): a for a in targets}
            for fut in as_completed(fut_map):
                art = fut_map[fut]
                try:
                    body, meta_desc = fut.result()
                    if len(body) >= 180:
                        art["body_text"] = body
                        art["analysis_level"] = "full_text"
                        fulltext_ok += 1
                    elif meta_desc and len(meta_desc) > len(art.get("rss_summary", "")):
                        art["rss_summary"] = meta_desc
                        art["analysis_level"] = "summary"
                except Exception:
                    pass

    print(f"   Đã đọc được toàn văn: {fulltext_ok}/{len(targets)} bài.")

    # Bước 3: Phân loại lại & chấm điểm dựa trên TOÀN BỘ NỘI DUNG
    depth_counts = Counter()
    bucket = {s["id"]: {"vn": Counter(), "global": Counter()} for s in SECTORS}
    art_scores_bucket = {s["id"]: {"vn": [], "global": []} for s in SECTORS}
    fulltext_bucket = {s["id"]: {"vn": 0, "global": 0} for s in SECTORS}
    evidence_pool = {s["id"]: {"vn": [], "global": []} for s in SECTORS}
    vn_sec_vol = Counter()
    gl_sec_vol = Counter()

    for a in articles:
        content_all = f"{a.get('rss_summary', '')} {a.get('body_text', '')}".strip()
        sid = classify_sector_with_content(a["title"], content_all, a["region"], a["sector_hint"])
        a["sector_id"] = sid
        a["sector_name"] = SECTOR_MAP[sid]["name"] if sid else "Thị trường chung"

        scored = score_article_content(a)
        a.update(scored)
        depth_counts[a["analysis_level"]] += 1

        if not sid or sid not in bucket:
            continue

        reg = a["region"]
        bucket[sid][reg][a["sentiment"]] += 1
        if a["has_core_signal"]:
            bucket[sid][reg]["job_relevant"] += 1
            art_scores_bucket[sid][reg].append(a["article_score"])
        if a["analysis_level"] == "full_text":
            fulltext_bucket[sid][reg] += 1
        if reg == "vn":
            vn_sec_vol[sid] += 1
        else:
            gl_sec_vol[sid] += 1

        evidence_pool[sid][reg].append(a)

    max_vn_vol = max(vn_sec_vol.values(), default=1) or 1
    max_gl_vol = max(gl_sec_vol.values(), default=1) or 1

    sectors_summary = []
    evidence_articles = []

    for s in SECTORS:
        sid = s["id"]
        vc = bucket[sid]["vn"]
        gc = bucket[sid]["global"]

        vn_pos, vn_neg, vn_neu = vc["positive"], vc["negative"], vc["neutral"]
        gl_pos, gl_neg, gl_neu = gc["positive"], gc["negative"], gc["neutral"]
        vn_tot = vn_pos + vn_neg + vn_neu
        gl_tot = gl_pos + gl_neg + gl_neu

        vn_score = smoothed_score(vn_pos, vn_neg)
        gl_score = smoothed_score(gl_pos, gl_neg)

        vn_avg_art = round(sum(art_scores_bucket[sid]["vn"]) / len(art_scores_bucket[sid]["vn"]), 1) if art_scores_bucket[sid]["vn"] else 0.0
        gl_avg_art = round(sum(art_scores_bucket[sid]["global"]) / len(art_scores_bucket[sid]["global"]), 1) if art_scores_bucket[sid]["global"] else 0.0

        gl_norm = (gl_score + 100) / 2
        vn_norm = (vn_score + 100) / 2
        gl_vol_norm = (gl_tot / max_gl_vol) * 100
        vn_vol_norm = (vn_tot / max_vn_vol) * 100
        potential_index = round(
            0.35 * gl_norm + 0.30 * vn_norm + 0.20 * gl_vol_norm + 0.15 * vn_vol_norm,
            1,
        )
        quad = quadrant_label(gl_score, vn_score)

        sectors_summary.append({
            "id": sid,
            "name": s["name"],
            "global_total": gl_tot,
            "global_pos": gl_pos,
            "global_neg": gl_neg,
            "global_neu": gl_neu,
            "global_job_relevant": gc["job_relevant"],
            "global_full_text": fulltext_bucket[sid]["global"],
            "global_score": gl_score,
            "global_avg_article_score": gl_avg_art,
            "vn_total": vn_tot,
            "vn_pos": vn_pos,
            "vn_neg": vn_neg,
            "vn_neu": vn_neu,
            "vn_job_relevant": vc["job_relevant"],
            "vn_full_text": fulltext_bucket[sid]["vn"],
            "vn_score": vn_score,
            "vn_avg_article_score": vn_avg_art,
            "gap_global_minus_vn": round(gl_score - vn_score, 1),
            "potential_index": potential_index,
            "quadrant_code": quad["code"],
            "quadrant_label": quad["label"],
            "advice": quad["advice"],
        })

        # Ưu tiên bài đọc được toàn văn & tín hiệu rõ nét làm bằng chứng
        depth_rank = {"full_text": 0, "summary": 1, "title": 2}
        for reg in ("vn", "global"):
            pool = evidence_pool[sid][reg]
            pool.sort(
                key=lambda x: (
                    0 if x["sentiment"] != "neutral" else 1,
                    depth_rank.get(x["analysis_level"], 3),
                    -abs(x["article_score"]),
                )
            )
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
                    "score": art["article_score"],
                    "net": art["net"],
                    "analysis_level": art["analysis_level"],
                    "content_chars": art["content_chars"],
                    "snippet": art["snippet"],
                    "pos_hits": art["pos_hits"],
                    "neg_hits": art["neg_hits"],
                })

    sectors_summary.sort(key=lambda x: -x["potential_index"])

    vn_all = [a for a in articles if a["region"] == "vn"]
    gl_all = [a for a in articles if a["region"] == "global"]
    vn_pos_all = sum(1 for a in vn_all if a["sentiment"] == "positive")
    vn_neg_all = sum(1 for a in vn_all if a["sentiment"] == "negative")
    vn_neu_all = sum(1 for a in vn_all if a["sentiment"] == "neutral")
    vn_job_rel = sum(1 for a in vn_all if a["has_core_signal"])
    gl_pos_all = sum(1 for a in gl_all if a["sentiment"] == "positive")
    gl_neg_all = sum(1 for a in gl_all if a["sentiment"] == "negative")
    gl_neu_all = sum(1 for a in gl_all if a["sentiment"] == "neutral")
    gl_job_rel = sum(1 for a in gl_all if a["has_core_signal"])

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "window_days": WINDOW_DAYS,
        "feeds_total": len(FEED_CONFIGS),
        "feeds_ok": ok_feeds,
        "feeds_failed": failed_feeds,
        "runtime_sec": round(time.time() - t0, 1),

        "total_scanned": len(articles),
        "vn_scanned": len(vn_all),
        "global_scanned": len(gl_all),

        "depth_counts": {
            "full_text": depth_counts["full_text"],
            "summary": depth_counts["summary"],
            "title": depth_counts["title"],
        },

        "vn_overall_pos": vn_pos_all,
        "vn_overall_neg": vn_neg_all,
        "vn_overall_neu": vn_neu_all,
        "vn_job_relevant": vn_job_rel,
        "vn_overall_score": smoothed_score(vn_pos_all, vn_neg_all),

        "global_overall_pos": gl_pos_all,
        "global_overall_neg": gl_neg_all,
        "global_overall_neu": gl_neu_all,
        "global_job_relevant": gl_job_rel,
        "global_overall_score": smoothed_score(gl_pos_all, gl_neg_all),

        "top_potential_sector": sectors_summary[0] if sectors_summary else None,
        "wave_coming_sectors": [s["name"] for s in sectors_summary if s["quadrant_code"] == "wave_coming"],
        "sectors": sectors_summary,
        "evidence_articles": evidence_articles,
    }

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(
        f"HOÀN TẤT sau {output['runtime_sec']}s! Quét {len(articles)} bài "
        f"(Toàn văn: {depth_counts['full_text']} | Tóm tắt: {depth_counts['summary']} | Tiêu đề: {depth_counts['title']}) | "
        f"Top ngành: {sectors_summary[0]['name'] if sectors_summary else '--'}"
    )


if __name__ == "__main__":
    main()
