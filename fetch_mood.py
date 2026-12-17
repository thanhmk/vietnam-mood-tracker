import requests
import json
from datetime import datetime, timezone

URL = "https://api.gdeltproject.org/api/v2/doc/doc"
PARAMS = {
    "query": "vietnam",
    "mode": "timelinetone",
    "format": "json",
    "timespan": "30d"
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; PhantichdulieuBot/1.0)"
}

def fetch_gdelt_mood():
    print("Đang kết nối tới GDELT API...")
    response = requests.get(URL, params=PARAMS, headers=HEADERS, timeout=30)
    response.raise_for_status()

    try:
        raw = response.json()
    except ValueError:
        raise RuntimeError(f"GDELT không trả về JSON. Nội dung nhận được: {response.text[:200]}")

    timelines = raw.get("timeline", [])
    if not timelines or "data" not in timelines[0]:
        raise RuntimeError(f"Không có dữ liệu timeline từ GDELT: {raw}")

    cleaned = []
    for item in timelines[0]["data"]:
        raw_date = item["date"]  # Dạng 20261217T000000Z
        date_str = f"{raw_date[0:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
        tone = round(float(item["value"]), 2)
        cleaned.append({"date": date_str, "tone": tone})

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "latest_tone": cleaned[-1]["tone"] if cleaned else 0,
        "data": cleaned
    }

    with open("vietnam_mood.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"THÀNH CÔNG! Đã lưu {len(cleaned)} ngày. Tone mới nhất: {output['latest_tone']}")

if __name__ == "__main__":
    fetch_gdelt_mood()
