import hashlib
import json
import os
import requests
from bs4 import BeautifulSoup
import urllib3

# Nonaktifkan peringatan SSL untuk beberapa portal pemerintahan
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

LOG_FILE = "data/regulasi_log.json"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def load_logged_items():
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_logged_items(items):
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)

def generate_id(text):
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]

def send_telegram_alert(message):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Token atau Chat ID Telegram belum diatur.")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    response = requests.post(url, json=payload, timeout=15)
    response.raise_for_status()

def fetch_osha_news():
    """Mengambil pembaruan terbaru dari OSHA News Releases."""
    url = "https://www.osha.gov/news/newsreleases"
    results = []
    try:
        res = requests.get(url, headers=HEADERS, timeout=20)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        
        for item in soup.select(".views-row")[:5]:
            link_tag = item.find("a")
            if link_tag:
                title = link_tag.get_text(strip=True)
                href = link_tag.get("href", "")
                full_url = f"https://www.osha.gov{href}" if href.startswith("/") else href
                results.append({
                    "id": generate_id(full_url),
                    "source": "OSHA US",
                    "title": title,
                    "url": full_url
                })
    except Exception as e:
        print(f"Gagal mengambil data OSHA: {e}")
    return results

def main():
    logged_items = load_logged_items()
    logged_ids = {item["id"] for item in logged_items}
    
    fetched_items = fetch_osha_news()
    new_items = [item for item in fetched_items if item["id"] not in logged_ids]
    
    if not new_items:
        print("Tidak ada pembaruan regulasi/berita baru.")
        return

    for item in new_items:
        msg = (
            f"🚨 <b>Pembaruan Regulasi / K3 Baru</b>\n"
            f"<b>Sumber:</b> {item['source']}\n"
            f"<b>Judul:</b> {item['title']}\n"
            f"<b>Tautan:</b> {item['url']}"
        )
        send_telegram_alert(msg)
        logged_items.append(item)
        print(f"Terkirim: {item['title']}")

    save_logged_items(logged_items)

if __name__ == "__main__":
    main()
