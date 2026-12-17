import hashlib
import html
import json
import math
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import requests

OUT_FILE = "vietnam_mood.json"
CACHE_FILE = "analysis_cache.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

# Cấu hình NLP & Clustering
MAX_AGE_DAYS = 16.0          # Đồng bộ khung thời gian (~14 ngày + biên múi giờ)
HALF_LIFE_DAYS = 7.0         # Tin 7 ngày trước còn 50% trọng số
CLUSTER_SIM_THRESHOLD = 0.40 # Ngưỡng cosine TF-IDF để gom bài trùng sự kiện
CLUSTER_MAX_DAY_GAP = 6.0    # Chỉ gom bài gần nhau trong 6 ngày
SHRINKAGE_C = 4.0            # Hệ số Bayesian shrinkage chống nhiễu mẫu nhỏ
QUADRANT_THRESHOLD = 8.0     # Ngưỡng chia 4 góc phần tư (-100..+100)
MAX_EVIDENCE_PER_CELL = 16   # Tối đa bài bằng chứng hiển thị / (ngành × vùng)
MAX_FEED_ITEMS = 120
REQUEST_DELAY = 0.25

# Cấu hình tầng AI ngữ nghĩa (tùy chọn qua GitHub Secrets / env)
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
LLM_ENABLED = bool(LLM_API_KEY and LLM_BASE_URL and LLM_MODEL)
LLM_BATCH_SIZE = 15
LLM_MAX_CLUSTERS_PER_RUN = 120

SECTORS = [
    {
        "id": "ai_data",
        "name": "AI & Dữ liệu",
        "vi_query": '(AI OR "trí tuệ nhân tạo" OR "dữ liệu" OR "data analyst" OR "data engineer") (tuyển OR "nhân lực" OR "việc làm" OR "sa thải" OR "lương") when:14d',
        "en_query": '("artificial intelligence" OR "AI" OR "data science" OR "data engineer" OR "machine learning") (hiring OR jobs OR layoffs OR "talent shortage" OR demand) when:14d',
        "vi_kw": ["trí tuệ nhân tạo", "khoa học dữ liệu", "phân tích dữ liệu", "kỹ sư dữ liệu", "học máy", "dữ liệu lớn", "chatgpt", "openai", "gemini", "claude", "data analyst", "data engineer", "data scientist", "ai engineer", "big data", "mô hình ngôn ngữ"],
        "en_kw": ["artificial intelligence", "machine learning", "data science", "data scientist", "data engineer", "data analyst", "data analytics", "analytics", "genai", "generative ai", "openai", "anthropic", "chatgpt", "deepmind", "ai talent", "ai engineer", "ai model"],
        "abbr": ["AI", "ML", "BI", "LLM", "NLP"],
    },
    {
        "id": "software_it",
        "name": "Phần mềm & CNTT",
        "vi_query": '("công nghệ thông tin" OR "lập trình" OR "phần mềm" OR "an ninh mạng" OR "IT") (tuyển OR "việc làm" OR "sa thải" OR "cắt giảm" OR "lương") when:14d',
        "en_query": '("software engineer" OR "tech jobs" OR cybersecurity OR cloud OR developer) (hiring OR layoffs OR jobs OR recruiting OR cuts) when:14d',
        "vi_kw": ["công nghệ thông tin", "phần mềm", "lập trình", "lập trình viên", "an ninh mạng", "điện toán đám mây", "kỹ sư phần mềm", "chuyển đổi số", "developer", "devops", "cybersecurity", "cloud", "startup công nghệ", "fpt software", "cntt", "kiểm thử phần mềm"],
        "en_kw": ["software", "software engineer", "developer", "programmer", "coding", "cybersecurity", "cloud computing", "aws", "azure", "devops", "saas", "big tech", "tech worker", "tech workers", "tech industry", "tech jobs", "it jobs", "microsoft", "google", "amazon", "meta", "apple", "oracle", "salesforce"],
        "abbr": ["IT", "SaaS", "CTO", "QA"],
    },
    {
        "id": "semiconductor_mfg",
        "name": "Bán dẫn & Sản xuất CNC",
        "vi_query": '("bán dẫn" OR "vi mạch" OR "chip" OR "điện tử" OR "xe điện" OR "robot" OR "nhà máy") (tuyển OR "nhân lực" OR "việc làm" OR "mở rộng" OR "cắt giảm") when:14d',
        "en_query": '(semiconductor OR chipmaker OR "EV" OR robotics OR manufacturing OR factory) (hiring OR jobs OR layoffs OR plant OR workforce OR shortage) when:14d',
        "vi_kw": ["bán dẫn", "vi mạch", "sản xuất", "nhà máy", "công nghiệp công nghệ cao", "linh kiện điện tử", "điện tử", "xe điện", "tự động hóa", "robot", "khu công nghiệp", "vinfast", "samsung", "foxconn", "intel", "nvidia", "chế tạo"],
        "en_kw": ["semiconductor", "semiconductors", "chip", "chipmaker", "chipmaking", "tsmc", "nvidia", "intel", "amd", "micron", "factory", "manufacturing", "plant", "robotics", "robot", "automation", "electric vehicle", "tesla", "industrial", "hardware", "electronics", "foundry"],
        "abbr": ["EV", "IC", "OEM"],
    },
    {
        "id": "finance_banking",
        "name": "Tài chính – Ngân hàng",
        "vi_query": '("ngân hàng" OR "tài chính" OR "fintech" OR "kế toán" OR "kiểm toán" OR "chứng khoán") (tuyển OR "nhân sự" OR "sa thải" OR "thưởng" OR "lương") when:14d',
        "en_query": '(banking OR finance OR fintech OR accounting OR "Wall Street" OR Goldman OR JPMorgan) (hiring OR layoffs OR jobs OR bonus OR cuts) when:14d',
        "vi_kw": ["ngân hàng", "tài chính", "fintech", "kế toán", "kiểm toán", "chứng khoán", "bảo hiểm", "quỹ đầu tư", "tín dụng", "ngân hàng số", "thẩm định", "tư vấn đầu tư"],
        "en_kw": ["bank", "banking", "banks", "finance", "financial", "fintech", "accounting", "accountant", "accountants", "audit", "auditing", "wall street", "goldman", "jpmorgan", "citigroup", "hsbc", "barclays", "hedge fund", "insurance", "wealth management", "asset management", "investment bank"],
        "abbr": ["CFO", "CPA", "VC"],
    },
    {
        "id": "marketing_ecom",
        "name": "Marketing & TMĐT",
        "vi_query": '(marketing OR "thương mại điện tử" OR "bán lẻ" OR "shopee" OR "tiktok shop") (tuyển OR "việc làm" OR "nhân sự" OR "sa thải" OR "tăng trưởng") when:14d',
        "en_query": '(marketing OR "e-commerce" OR ecommerce OR retail OR advertising OR agency) (hiring OR layoffs OR jobs OR cuts OR workforce) when:14d',
        "vi_kw": ["marketing", "thương mại điện tử", "tmđt", "bán lẻ", "truyền thông", "quảng cáo", "shopee", "tiktok shop", "lazada", "livestream", "sáng tạo nội dung", "thương hiệu", "bán hàng", "tiếp thị"],
        "en_kw": ["marketing", "advertising", "ad agency", "ecommerce", "e-commerce", "retail", "retailer", "retailers", "sales jobs", "media", "creator economy", "content creator", "brand", "shopify", "digital marketing"],
        "abbr": ["PR", "SEO", "KOL", "FMCG"],
    },
    {
        "id": "logistics",
        "name": "Logistics & Chuỗi cung ứng",
        "vi_query": '(logistics OR "chuỗi cung ứng" OR "xuất nhập khẩu" OR "cảng biển" OR "hàng không" OR "giao nhận") (tuyển OR "nhân lực" OR "việc làm" OR "mở rộng" OR "cắt giảm") when:14d',
        "en_query": '(logistics OR "supply chain" OR shipping OR freight OR aviation OR airline OR warehouse) (hiring OR layoffs OR jobs OR workers OR expansion) when:14d',
        "vi_kw": ["logistics", "chuỗi cung ứng", "xuất nhập khẩu", "cảng biển", "vận tải", "kho bãi", "giao nhận", "hàng không", "chuyển phát", "shipper", "tài xế", "container", "sân bay"],
        "en_kw": ["logistics", "supply chain", "shipping", "freight", "warehouse", "warehouses", "delivery driver", "airline", "airlines", "aviation", "airport", "cargo", "port", "ups", "fedex", "dhl", "maersk", "trucking"],
        "abbr": ["XNK"],
    },
    {
        "id": "green_energy",
        "name": "Năng lượng xanh & ESG",
        "vi_query": '("năng lượng xanh" OR "năng lượng tái tạo" OR "điện gió" OR "điện mặt trời" OR "ESG" OR "carbon") (tuyển OR "nhân lực" OR "việc làm" OR "đầu tư" OR "dự án") when:14d',
        "en_query": '("clean energy" OR renewable OR solar OR "wind power" OR "green jobs" OR ESG OR sustainability) (hiring OR jobs OR layoffs OR investment OR boom) when:14d',
        "vi_kw": ["năng lượng xanh", "năng lượng tái tạo", "điện gió", "điện mặt trời", "điện hạt nhân", "tín chỉ carbon", "chuyển dịch xanh", "phát triển bền vững", "pin lưu trữ", "hydrogen", "net zero", "môi trường xanh"],
        "en_kw": ["clean energy", "renewable", "renewables", "solar", "wind power", "green energy", "green jobs", "sustainability", "decarbonization", "battery plant", "hydrogen", "carbon", "climate tech", "nuclear energy", "power grid", "net zero"],
        "abbr": ["ESG", "LNG"],
    },
    {
        "id": "healthcare",
        "name": "Y tế, Dược & Sinh học",
        "vi_query": '("y tế" OR "bệnh viện" OR "bác sĩ" OR "dược phẩm" OR "điều dưỡng" OR "công nghệ sinh học") (tuyển OR "nhân lực" OR "thiếu" OR "lương" OR "việc làm") when:14d',
        "en_query": '(healthcare OR hospital OR nursing OR biotech OR pharma OR pharmaceutical) (hiring OR shortage OR jobs OR layoffs OR demand) when:14d',
        "vi_kw": ["y tế", "bệnh viện", "bác sĩ", "điều dưỡng", "dược phẩm", "dược sĩ", "công nghệ sinh học", "y khoa", "chăm sóc sức khỏe", "nha khoa", "xét nghiệm", "phòng khám", "y tá"],
        "en_kw": ["healthcare", "health care", "hospital", "hospitals", "doctor", "doctors", "nurse", "nurses", "nursing", "medical", "pharma", "pharmaceutical", "biotech", "biotechnology", "clinical", "health worker", "therapist", "radiologist", "life sciences"],
        "abbr": [],
    },
]

SECTOR_MAP = {s["id"]: s for s in SECTORS}


def google_news_url(query, region):
    q = urllib.parse.quote(query)
    if region == "vn":
        return f"https://news.google.com/rss/search?q={q}&hl=vi&gl=VN&ceid=VN:vi"
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


# Đã gỡ sector_hint="software_it" khỏi các báo công nghệ tổng hợp để tránh thổi phồng số lượng bài CNTT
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
    {"name": "Google News VN (Việc làm)", "url": google_news_url('("tuyển dụng" OR "sa thải" OR "thị trường lao động" OR "cơ hội việc làm" OR "thất nghiệp" OR "tăng lương") when:14d', "vn"), "region": "vn", "sector_hint": None},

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

# --- TỪ ĐIỂN LỌC NHIỄU & LIÊN QUAN VIỆC LÀM ---
SPORTS_NOISE_PATTERNS = [
    r"(?<!\w)đội tuyển(?!\w)", r"(?<!\w)tuyển thủ(?!\w)", r"(?<!\w)tuyển quốc gia(?!\w)",
    r"(?<!\w)sa thải hlv(?!\w)", r"(?<!\w)sa thải huấn luyện viên(?!\w)",
    r"(?<!\w)hlv\s+bị\s+sa thải(?!\w)", r"(?<!\w)tuyển sinh(?!\w)",
    r"(?<!\w)lương thực(?!\w)", r"(?<!\w)lương tâm(?!\w)",
    r"(?<!\w)coach\s+(?:fired|sacked)(?!\w)", r"(?<!\w)manager\s+(?:fired|sacked)(?!\w)",
    r"(?<!\w)(?:sacks?|fires?)\s+(?:head\s+)?coach(?!\w)",
]
SPORTS_NOISE_RE = re.compile("|".join(SPORTS_NOISE_PATTERNS), re.IGNORECASE)

CLAUSE_SPLIT_RE = re.compile(
    r"[;—–!?]|\.\s+|(?<!\w)(?:nhưng|tuy nhiên|trong khi|mặc dù|dù vậy|thay vì|trái ngược|but|while|whereas|however|although|despite|even as|instead of|yet)(?!\w)",
    re.IGNORECASE,
)

JOB_RELEVANCE_TERMS = [
    # Tiếng Việt
    "tuyển dụng", "tuyển nhân", "tuyển kỹ sư", "tuyển lao động", "tuyển thêm",
    "tuyển gấp", "tuyển mới", "nhu cầu tuyển", "đang tuyển", "tuyển chuyên gia",
    "việc làm", "lao động", "nhân lực", "nhân sự", "nhân tài", "ứng viên",
    "sa thải", "cắt giảm", "mất việc", "nghỉ việc", "thất nghiệp", "tinh giản",
    "tiền lương", "tăng lương", "giảm lương", "mức lương", "thu nhập", "thưởng tết",
    "nợ lương", "chậm lương", "lương thưởng", "đãi ngộ", "đóng băng tuyển",
    "mở rộng sản xuất", "mở nhà máy", "xây nhà máy", "đóng cửa nhà máy",
    "phá sản", "giải thể", "ngừng hoạt động", "thay thế con người", "tự động hóa lao động",
    "kỹ năng", "nghề nghiệp", "cơ hội nghề", "thị trường lao động", "đào tạo nhân lực",
    "công nhân", "kỹ sư", "lập trình viên", "bác sĩ", "điều dưỡng",
    # Tiếng Anh
    "job", "jobs", "hiring", "hire", "hires", "hired", "recruit", "recruiting",
    "recruitment", "recruiter", "talent", "workforce", "worker", "workers",
    "employee", "employees", "staff", "staffing", "headcount", "layoff", "layoffs",
    "laid off", "lay off", "lays off", "redundancy", "redundancies", "redundant",
    "downsizing", "restructuring", "jobless", "unemployment", "unemployed",
    "salary", "salaries", "wage", "wages", "pay raise", "pay cut", "bonus",
    "compensation", "career", "careers", "vacancies", "openings", "shortage",
    "new plant", "new factory", "plant closure", "factory closure", "bankruptcy",
    "replace workers", "automate away", "upskill", "reskill", "engineering roles",
]

# --- CỤM ĐẢO CHIỀU (QUÉT TRƯỚC CỤM ĐƠN) ---
RELIEF_POSITIVE_PHRASES = [
    ("giảm thất nghiệp", 2.5), ("thất nghiệp giảm", 2.5), ("thất nghiệp ở mức thấp", 2.5),
    ("hạn chế sa thải", 2.0), ("chặn đà sa thải", 2.0), ("giảm sa thải", 2.0),
    ("không sa thải", 2.0), ("chưa sa thải", 1.8), ("chưa có kế hoạch sa thải", 2.0),
    ("tránh sa thải", 2.0), ("thoát khỏi sa thải", 2.0), ("giảm cắt giảm", 2.0),
    ("không còn lo thất nghiệp", 2.0), ("tăng cơ hội việc làm", 3.0),
    ("unemployment falls", 2.5), ("unemployment drops", 2.5), ("unemployment eases", 2.0),
    ("unemployment hits low", 2.5), ("lower unemployment", 2.5), ("fewer layoffs", 2.5),
    ("jobless claims fall", 2.5), ("jobless claims drop", 2.5), ("avoid layoffs", 2.0),
    ("avoids layoffs", 2.0), ("no layoffs", 2.0), ("reversing layoffs", 2.5),
    ("halted layoffs", 2.0), ("halts layoffs", 2.0), ("no job cuts", 2.0),
    ("avoids job cuts", 2.0), ("reverses job cuts", 2.5),
]

NEGATED_POSITIVE_PHRASES = [
    ("ngừng tuyển dụng", 3.0), ("ngừng tuyển", 2.8), ("tạm dừng tuyển dụng", 2.8),
    ("tạm dừng tuyển", 2.5), ("không tuyển thêm", 2.5), ("không tuyển mới", 2.5),
    ("hạn chế tuyển dụng", 2.2), ("chậm tuyển dụng", 2.0), ("siết tuyển dụng", 2.2),
    ("không tăng lương", 2.2), ("đóng băng lương", 2.5), ("ngừng mở rộng", 2.0),
    ("stop hiring", 2.8), ("stops hiring", 2.8), ("stopped hiring", 2.8),
    ("halt hiring", 2.8), ("halts hiring", 2.8), ("halted hiring", 2.8),
    ("pause hiring", 2.6), ("pauses hiring", 2.6), ("paused hiring", 2.6),
    ("not hiring", 2.5), ("no longer hiring", 2.8), ("slow hiring", 2.0),
    ("slowing hiring", 2.0), ("hiring slowdown", 2.2), ("freeze wages", 2.5),
    ("no pay raise", 2.2), ("fewer jobs", 2.2), ("fewer openings", 2.0),
    ("job openings fall", 2.2), ("job openings drop", 2.2), ("hiring drops", 2.2),
]

POS_LEXICON = {
    # Trọng số cao (tín hiệu tuyển dụng / thiếu nhân lực / đãi ngộ mạnh)
    "tuyển dụng ồ ạt": 3.0, "thiếu hụt nhân lực": 3.0, "khát nhân lực": 3.0,
    "thiếu nhân lực": 3.0, "cơn khát nhân lực": 3.0, "mở rộng tuyển dụng": 3.0,
    "tuyển hàng nghìn": 3.0, "tuyển hàng trăm": 2.8, "bùng nổ tuyển dụng": 3.0,
    "săn đón nhân tài": 2.8, "nhu cầu tăng vọt": 2.8, "tăng lương": 2.5,
    "thưởng lớn": 2.5, "thưởng tết cao": 2.5, "lương nghìn đô": 2.5,
    "talent shortage": 3.0, "skills shortage": 3.0, "worker shortage": 3.0,
    "labor shortage": 3.0, "hiring surge": 3.0, "hiring spree": 3.0,
    "hiring boom": 3.0, "mass hiring": 3.0, "record hiring": 3.0,
    "thousands of jobs": 3.0, "job boom": 3.0, "soaring demand": 2.8,
    "hottest jobs": 2.6, "salary hike": 2.6, "pay raise": 2.5, "raises pay": 2.5,
    "record bonus": 2.5, "big bonus": 2.4,

    # Trọng số vừa
    "tuyển dụng": 2.0, "tuyển thêm": 2.2, "tuyển nhân sự": 2.2, "tuyển kỹ sư": 2.2,
    "tuyển gấp": 2.0, "tuyển lao động": 2.0, "tuyển chuyên gia": 2.2, "tuyển mới": 2.0,
    "nhu cầu tuyển": 2.0, "tạo việc làm": 2.2, "việc làm mới": 2.2,
    "cơ hội việc làm": 2.0, "thu nhập cao": 2.0, "thu nhập hấp dẫn": 2.0,
    "đãi ngộ tốt": 2.0, "mở rộng sản xuất": 2.2, "mở nhà máy": 2.3, "xây nhà máy": 2.2,
    "rót vốn": 1.6, "đầu tư tỷ đô": 2.0, "nhân lực chất lượng cao": 2.0,
    "hút nhân tài": 2.2, "tăng thưởng": 2.0, "khởi sắc": 1.6,
    "hiring": 2.0, "hire": 1.6, "hires": 1.8, "hired": 1.5,
    "recruiting": 2.0, "recruitment": 2.0, "job openings": 2.0,
    "job growth": 2.3, "jobs added": 2.4, "adding jobs": 2.4, "create jobs": 2.2,
    "creating jobs": 2.2, "new jobs": 2.2, "new factory": 2.2, "new plant": 2.2,
    "expand workforce": 2.5, "expanding team": 2.2, "in demand": 2.0,
    "high demand": 2.2, "rising demand": 2.2, "demand surges": 2.5,
    "higher wages": 2.2, "wage growth": 2.2, "raises salaries": 2.4,
    "raises $": 1.2, "thriving": 1.8, "booming": 2.0, "resilient": 1.6,

    # Trọng số nhẹ
    "mở rộng": 1.1, "tăng trưởng": 1.0, "tiềm năng": 1.0, "đào tạo": 0.9,
    "upskill": 1.0, "reskill": 1.0, "growth": 1.0, "expansion": 1.2,
    "funding": 1.0, "demand": 0.9, "boom": 1.2, "opportunities": 1.1,
}

NEG_LEXICON = {
    # Trọng số cao (sa thải / mất việc / đóng cửa / thay thế nhân sự)
    "sa thải hàng loạt": 3.0, "cắt giảm hàng loạt": 3.0, "làn sóng sa thải": 3.0,
    "cắt giảm nhân sự": 3.0, "cắt giảm lao động": 3.0, "giảm nhân sự": 2.5,
    "giảm lao động": 2.5, "giảm biên chế": 2.5, "tinh giản biên chế": 2.6,
    "mất việc làm": 3.0, "nguy cơ mất việc": 2.6, "đóng cửa nhà máy": 3.0,
    "đóng băng tuyển dụng": 3.0, "thất nghiệp tăng": 3.0, "phá sản": 3.0,
    "ngừng hoạt động": 2.8, "thay thế con người": 2.8, "nợ lương": 2.8,
    "mass layoffs": 3.0, "massive layoffs": 3.0, "lay off": 2.8, "lays off": 2.8,
    "laid off": 2.8, "job cuts": 3.0, "cut jobs": 3.0, "cuts jobs": 3.0,
    "slashing jobs": 3.0, "slash workforce": 3.0, "hiring freeze": 3.0,
    "freeze hiring": 3.0, "plant closure": 3.0, "factory closure": 3.0,
    "shutting down": 2.8, "bankruptcy": 3.0, "bankrupt": 2.8,
    "replace workers": 2.8, "replaced by ai": 2.8, "job losses": 3.0,
    "eliminates jobs": 3.0, "eliminating jobs": 3.0,

    # Trọng số vừa
    "sa thải": 2.2, "cắt giảm": 2.0, "mất việc": 2.2, "thất nghiệp": 2.0,
    "thu hẹp": 1.8, "giải thể": 2.4, "chấm dứt hợp đồng": 2.3,
    "nghỉ việc hàng loạt": 2.6, "giảm lương": 2.3, "cắt thưởng": 2.3,
    "giảm thưởng": 2.0, "giảm thu nhập": 2.0, "giảm giờ làm": 2.0,
    "chậm lương": 2.2, "khó xin việc": 2.2, "thua lỗ": 1.8, "đóng cửa": 1.8,
    "giảm tuyển": 2.0, "khó tìm việc": 2.2, "sụt giảm": 1.5,
    "layoff": 2.2, "layoffs": 2.4, "redundancies": 2.4, "redundant": 2.2,
    "downsizing": 2.4, "restructuring": 1.8, "unemployment": 2.0, "jobless": 2.0,
    "firing": 2.0, "fired": 1.9, "axed": 2.2, "slashes": 2.0, "pay cut": 2.3,
    "pay cuts": 2.3, "wage freeze": 2.4, "shrinking": 1.8, "closure": 2.0,
    "closes": 1.8, "displace workers": 2.5, "automate away": 2.5,
    "harder to find": 2.0, "cutback": 1.8, "cutbacks": 1.8,

    # Trọng số nhẹ
    "khó khăn": 1.0, "chững lại": 1.2, "cạnh tranh gay gắt": 1.2,
    "chậm lại": 1.0, "rủi ro": 0.9, "lo ngại": 0.9, "cảnh báo": 0.9,
    "slowdown": 1.2, "slump": 1.4, "struggling": 1.2, "tightening": 1.1,
    "warning": 0.9, "fears": 0.9, "uncertainty": 0.9, "weak hiring": 1.8,
}

NEGATION_WORDS = {
    "không", "chưa", "chẳng", "khỏi", "tránh", "thoát", "ngừng", "dừng",
    "not", "no", "never", "without", "avoid", "avoids", "avoided",
    "halt", "halts", "halted", "pause", "pauses", "paused", "stop", "stops",
    "unlikely", "deny", "denies", "denied", "fewer", "less",
}

STOPWORDS = {
    # Tiếng Việt
    "và", "của", "cho", "với", "từ", "tại", "trên", "dưới", "trong", "ngoài",
    "là", "có", "được", "các", "những", "một", "này", "đó", "đã", "đang", "sẽ",
    "về", "khi", "đến", "theo", "như", "vì", "bị", "do", "bởi", "ra", "vào",
    "lên", "xuống", "lại", "nhiều", "ít", "hơn", "nhất", "rất", "cùng", "hay",
    "hoặc", "nhưng", "tuy", "nếu", "thì", "mà", "để", "năm", "tháng", "ngày",
    "việt", "nam", "người", "ông", "bà", "anh", "chị", "tin", "mới",
    # Tiếng Anh
    "the", "and", "for", "with", "from", "that", "this", "are", "was", "were",
    "have", "has", "had", "will", "would", "could", "should", "into", "over",
    "after", "before", "about", "more", "most", "than", "amid", "says", "said",
    "new", "how", "why", "what", "who", "its", "their", "our", "your", "out",
    "off", "not", "but", "all", "can", "may", "year", "years", "now", "as",
}


def compile_phrase_pattern(phrase):
    start_b = r"(?<!\w)" if re.match(r"^\w", phrase) else ""
    end_b = r"(?!\w)" if re.search(r"\w$", phrase) else ""
    return re.compile(start_b + re.escape(phrase) + end_b, re.IGNORECASE)


COMPILED_JOB_RE = [compile_phrase_pattern(p) for p in JOB_RELEVANCE_TERMS]
COMPILED_RELIEF = [(compile_phrase_pattern(p), p, w) for p, w in sorted(RELIEF_POSITIVE_PHRASES, key=lambda x: -len(x[0]))]
COMPILED_NEG_POS = [(compile_phrase_pattern(p), p, w) for p, w in sorted(NEGATED_POSITIVE_PHRASES, key=lambda x: -len(x[0]))]
COMPILED_POS = [(compile_phrase_pattern(p), p, w) for p, w in sorted(POS_LEXICON.items(), key=lambda x: -len(x[0]))]
COMPILED_NEG = [(compile_phrase_pattern(p), p, w) for p, w in sorted(NEG_LEXICON.items(), key=lambda x: -len(x[0]))]

SECTOR_PATTERNS = {}
for _s in SECTORS:
    SECTOR_PATTERNS[_s["id"]] = {
        "vn": [compile_phrase_pattern(k) for k in _s["vi_kw"]],
        "global": [compile_phrase_pattern(k) for k in _s["en_kw"]],
        "abbr": [(re.compile(r"(?<!\w)" + re.escape(a) + r"(?!\w)"), a) for a in _s["abbr"]],
    }


def local_tag(tag):
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def strip_html(raw):
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", str(raw or ""), flags=re.IGNORECASE | re.DOTALL)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def clean_google_title(title, source_name):
    t = strip_html(title)
    if source_name and t.endswith(f" - {source_name}"):
        t = t[: -(len(source_name) + 3)].strip()
    return t


def clean_description(raw_desc, title, source_name):
    d = strip_html(raw_desc)
    if not d:
        return ""
    # Loại bỏ boilerplate phổ biến của RSS
    d = re.sub(r"The post .*? appeared first on .*$", "", d, flags=re.IGNORECASE).strip()
    d = re.sub(r"(?:Đọc tiếp|Xem thêm|Read more)\.?$", "", d, flags=re.IGNORECASE).strip()
    # Bỏ qua nếu description của Google News chỉ lặp lại đúng tiêu đề + tên báo
    norm_d = re.sub(r"\W+", " ", d.lower()).strip()
    norm_t = re.sub(r"\W+", " ", title.lower()).strip()
    norm_s = re.sub(r"\W+", " ", (source_name or "").lower()).strip()
    if norm_d == norm_t:
        return ""
    if norm_s and norm_d.endswith(norm_s):
        norm_d_no_src = norm_d[: -len(norm_s)].strip()
        if norm_d_no_src == norm_t or len(norm_d_no_src) < len(norm_t) + 12:
            return ""
    return d[:360]


def parse_pubdate(raw_date):
    if not raw_date:
        return "", None
    s = raw_date.strip()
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


def parse_feed_items(xml_bytes, default_source):
    root = ET.fromstring(xml_bytes)
    items = []
    for elem in root.iter():
        if local_tag(elem.tag) not in ("item", "entry"):
            continue
        title = link = pub_raw = desc_raw = ""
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
            elif ctag in ("description", "summary", "content") and not desc_raw:
                desc_raw = child.text or ""
            elif ctag in ("pubdate", "published", "updated") and not pub_raw:
                pub_raw = child.text or ""
            elif ctag == "source" and child.text:
                src_name = child.text.strip()

        clean_src = strip_html(src_name) or default_source
        clean_title = clean_google_title(title, clean_src)
        clean_link = link.strip()
        if not clean_title or not clean_link:
            continue
        clean_desc = clean_description(desc_raw, clean_title, clean_src)
        date_disp, dt_utc = parse_pubdate(pub_raw)
        items.append({
            "title": clean_title,
            "description": clean_desc,
            "url": clean_link,
            "source": clean_src,
            "date": date_disp,
            "dt_utc": dt_utc,
        })
        if len(items) >= MAX_FEED_ITEMS:
            break
    return items


def detect_sectors_in_text(text, region):
    scores = Counter()
    for s in SECTORS:
        sid = s["id"]
        pats = SECTOR_PATTERNS[sid]
        for pat in pats[region]:
            if pat.search(text):
                scores[sid] += 1
        for pat, _ in pats["abbr"]:
            if pat.search(text):
                scores[sid] += 1
    return scores


def is_job_relevant(full_text):
    if SPORTS_NOISE_RE.search(full_text):
        # Vẫn giữ nếu có từ tuyển dụng doanh nghiệp cực rõ
        if not re.search(r"(?:tuyển dụng|nhân sự|công ty|doanh nghiệp|corporate|layoffs|workforce)", full_text, re.IGNORECASE):
            return False
    return any(pat.search(full_text) for pat in COMPILED_JOB_RE)


def has_negation_before(text, match_start):
    prefix = text[:match_start].lower()
    tokens = re.findall(r"[^\W\d_]+", prefix, flags=re.UNICODE)[-4:]
    return any(t in NEGATION_WORDS for t in tokens)


def score_clause(clause_text):
    """Chấm điểm một mệnh đề: cụm đảo nghĩa -> cụm phủ định -> từ điển có kiểm tra phủ định."""
    work = clause_text
    pos = 0.0
    neg = 0.0
    hits = []

    # 1. Cụm đảo nghĩa tích cực ("giảm thất nghiệp", "chưa sa thải", "fewer layoffs"...)
    for pat, label, w in COMPILED_RELIEF:
        if pat.search(work):
            pos += w
            hits.append(f"+{label}")
            work = pat.sub(" ", work)

    # 2. Cụm phủ định tích cực ("ngừng tuyển", "not hiring", "freeze wages"...)
    for pat, label, w in COMPILED_NEG_POS:
        if pat.search(work):
            neg += w
            hits.append(f"-{label}")
            work = pat.sub(" ", work)

    # 3. Từ điển tích cực (kiểm tra phủ định phía trước)
    for pat, label, w in COMPILED_POS:
        m = pat.search(work)
        if m:
            if has_negation_before(work, m.start()):
                neg += round(w * 0.7, 2)
                hits.append(f"-phủ định: {label}")
            else:
                pos += w
                hits.append(f"+{label}")
            work = work[: m.start()] + " " * (m.end() - m.start()) + work[m.end():]

    # 4. Từ điển tiêu cực (kiểm tra phủ định phía trước)
    for pat, label, w in COMPILED_NEG:
        m = pat.search(work)
        if m:
            if has_negation_before(work, m.start()):
                pos += round(w * 0.6, 2)
                hits.append(f"+phủ định: {label}")
            else:
                neg += w
                hits.append(f"-{label}")
            work = work[: m.start()] + " " * (m.end() - m.start()) + work[m.end():]

    return pos, neg, hits


def analyze_article_nlp_v2(title, description, region, sector_hint):
    """Phân tích đa mệnh đề & đa lĩnh vực bằng NLP v2."""
    doc_text = f"{title} {description}".strip()
    doc_sector_scores = detect_sectors_in_text(doc_text, region)

    # Giữ tối đa 3 ngành liên quan rõ nhất của cả bài; nếu không khớp mới dùng sector_hint từ truy vấn GNews
    if doc_sector_scores:
        doc_sectors = [sid for sid, _ in doc_sector_scores.most_common(3)]
    elif sector_hint:
        doc_sectors = [sector_hint]
    else:
        doc_sectors = []

    if not doc_sectors:
        return None  # Không thuộc 8 lĩnh vực theo dõi

    sector_nets = defaultdict(float)
    sector_hits = defaultdict(list)
    sector_touched = set(doc_sectors)

    # Duyệt từng mệnh đề từ title (trọng số 1.0) và description (trọng số 0.55)
    parts = [(title, 1.0)]
    if description:
        parts.append((description, 0.55))

    for part_text, weight in parts:
        clauses = [c.strip() for c in CLAUSE_SPLIT_RE.split(part_text) if c.strip()]
        if not clauses:
            clauses = [part_text]
        for clause in clauses:
            c_pos, c_neg, c_hits = score_clause(clause)
            c_net = (c_pos - c_neg) * weight
            c_secs_scores = detect_sectors_in_
