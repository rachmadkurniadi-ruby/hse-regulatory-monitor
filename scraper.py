from datetime import datetime, timezone
import hashlib
import json
import os
import re
from bs4 import BeautifulSoup
import requests
import urllib3

# Nonaktifkan peringatan SSL untuk portal pemerintahan Indonesia
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

LOG_FILE = "data/regulasi_log.json"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
}


def load_logged_items():
  if not os.path.exists(LOG_FILE):
    return []
  with open(LOG_FILE, "r", encoding="utf-8") as f:
    return json.load(f)


def save_logged_items(items):
  os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
  with open(LOG_FILE, "w", encoding="utf-8") as f:
    json.dump(items, f, indent=2, ensure_ascii=False)


def generate_id(text):
  return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


def get_today_date():
  return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def send_telegram_alert(message):
  if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
    print("PERINGATAN: TELEGRAM_TOKEN atau TELEGRAM_CHAT_ID belum diatur.")
    return
  url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
  payload = {
      "chat_id": TELEGRAM_CHAT_ID,
      "text": message,
      "parse_mode": "HTML",
      "disable_web_page_preview": True,
  }
  response = requests.post(url, json=payload, timeout=15)
  response.raise_for_status()


def fetch_osha_news():
  """Mengambil pembaruan terbaru dari OSHA US."""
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
        full_url = (
            f"https://www.osha.gov{href}" if href.startswith("/") else href
        )
        results.append({
            "id": generate_id(full_url),
            "detected_at": get_today_date(),
            "source": "OSHA US",
            "category": "K3 Internasional",
            "title": title,
            "url": full_url,
        })
    print(f"[OSHA] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[OSHA] Gagal mengambil data: {e}")
  return results


def fetch_jdih_kemnaker():
  """Mengambil daftar peraturan terbaru dari JDIH Kemnaker RI."""
  base_url = "https://jdih.kemnaker.go.id"
  results = []
  try:
    res = requests.get(base_url, headers=HEADERS, timeout=25, verify=False)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    seen_urls = set()
    # Cari tautan yang mengarah ke detail peraturan atau mengandung kata kunci regulasi
    for a_tag in soup.find_all("a", href=True):
      title = re.sub(r"\s+", " ", a_tag.get_text(strip=True))
      href = a_tag["href"].strip()

      if len(title) < 20:
        continue

      is_reg_keyword = any(
          kw in title.lower()
          for kw in [
              "peraturan",
              "keputusan",
              "permendagri",
              "permenaker",
              "kepmenaker",
              "undang-undang",
              "pp nomor",
              "surat edaran",
          ]
      )
      is_detail_link = any(
          path in href.lower()
          for path in ["/peraturan/", "/detail", "/dokumen", "katalog"]
      )

      if is_reg_keyword or is_detail_link:
        full_url = f"{base_url}{href}" if href.startswith("/") else href
        if not full_url.startswith("http") or full_url in seen_urls:
          continue
        seen_urls.add(full_url)
        results.append({
            "id": generate_id(full_url),
            "detected_at": get_today_date(),
            "source": "JDIH Kemnaker",
            "category": "K3 & Ketenagakerjaan (ID)",
            "title": title,
            "url": full_url,
        })
        if len(results) >= 5:
          break
    print(f"[JDIH Kemnaker] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[JDIH Kemnaker] Gagal mengambil data: {e}")
  return results


def fetch_jdih_klhk():
  """Mengambil daftar peraturan terbaru dari JDIH KLHK RI."""
  base_url = "https://jdih.menlhk.go.id"
  results = []
  try:
    res = requests.get(base_url, headers=HEADERS, timeout=25, verify=False)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    seen_urls = set()
    for a_tag in soup.find_all("a", href=True):
      title = re.sub(r"\s+", " ", a_tag.get_text(strip=True))
      href = a_tag["href"].strip()

      if len(title) < 20:
        continue

      is_reg_keyword = any(
          kw in title.lower()
          for kw in [
              "peraturan",
              "keputusan",
              "permenlhk",
              "kepmenlhk",
              "undang-undang",
              "pp nomor",
              "instruksi",
              "surat edaran",
          ]
      )
      is_detail_link = any(
          path in href.lower()
          for path in ["/peraturan", "/detail", "/dokumen", "/produk-hukum"]
      )

      if is_reg_keyword or is_detail_link:
        full_url = f"{base_url}{href}" if href.startswith("/") else href
        if not full_url.startswith("http") or full_url in seen_urls:
          continue
        seen_urls.add(full_url)
        results.append({
            "id": generate_id(full_url),
            "detected_at": get_today_date(),
            "source": "JDIH KLHK",
            "category": "Lingkungan Hidup (ID)",
            "title": title,
            "url": full_url,
        })
        if len(results) >= 5:
          break
    print(f"[JDIH KLHK] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[JDIH KLHK] Gagal mengambil data: {e}")
  return results


def main():
  logged_items = load_logged_items()
  logged_ids = {item["id"] for item in logged_items}

  # Kumpulkan dari semua sumber
  fetched_items = []
  fetched_items.extend(fetch_osha_news())
  fetched_items.extend(fetch_jdih_kemnaker())
  fetched_items.extend(fetch_jdih_klhk())

  new_items = [item for item in fetched_items if item["id"] not in logged_ids]

  if not new_items:
    print("Tidak ada pembaruan regulasi baru dari semua sumber.")
    return

  for item in new_items:
    msg = (
        f"📋 <b>Pembaruan Regulasi HSE Baru</b>\n"
        f"<b>Sumber:</b> {item['source']} ({item['category']})\n"
        f"<b>Judul:</b> {item['title']}\n"
        f"<b>Tanggal Deteksi:</b> {item['detected_at']}\n"
        f"<b>Tautan:</b> {item['url']}"
    )
    send_telegram_alert(msg)
    logged_items.append(item)
    print(f"Terkirim: [{item['source']}] {item['title']}")

  save_logged_items(logged_items)


if __name__ == "__main__":
  main()
