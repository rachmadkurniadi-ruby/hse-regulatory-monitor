import csv
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from bs4 import BeautifulSoup
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

LOG_FILE = "data/regulasi_log.json"
CSV_FILE = "data/legal_register.csv"
MD_FILE = "LEGAL_REGISTER.md"

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
}

REGULATION_PATTERN = re.compile(
    r"(nomor|no\.?)\s*\d+.*tahun\s*\d{4}", re.IGNORECASE
)


def load_logged_items():
  if not os.path.exists(LOG_FILE):
    return []
  with open(LOG_FILE, "r", encoding="utf-8") as f:
    return json.load(f)


def save_logged_items(items):
  os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
  with open(LOG_FILE, "w", encoding="utf-8") as f:
    json.dump(items, f, indent=2, ensure_ascii=False)


def export_legal_registers(items):
  """Menghasilkan file CSV dan tabel Markdown untuk kebutuhan audit ISO 45001 / ISO 14001."""
  # Urutkan dari yang terbaru terdeteksi
  sorted_items = sorted(
      items, key=lambda x: x.get("detected_at", ""), reverse=True
  )

  # 1. Ekspor ke CSV (kompatibel dengan Excel menggunakan utf-8-sig)
  os.makedirs(os.path.dirname(CSV_FILE), exist_ok=True)
  with open(CSV_FILE, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f)
    writer.writerow([
        "No",
        "Tanggal Terdeteksi",
        "Sumber",
        "Kategori",
        "Judul Regulasi / Berita",
        "Tautan Dokumen",
        "Status Evaluasi Kepatuhan",
    ])
    for idx, item in enumerate(sorted_items, start=1):
      writer.writerow([
          idx,
          item.get("detected_at", "-"),
          item.get("source", "-"),
          item.get("category", "-"),
          item.get("title", "-"),
          item.get("url", "-"),
          item.get("compliance_status", "Perlu Tinjauan (Pending Review)"),
      ])

  # 2. Ekspor ke Markdown (LEGAL_REGISTER.md)
  lines = [
      "# Daftar Identifikasi Peraturan K3 & Lingkungan (HSE Legal Register)",
      "",
      (
          f"*Terakhir diperbarui otomatis: **{get_today_date()} (UTC)** | Total"
          f" catatan: **{len(sorted_items)}** dokumen*"
      ),
      "",
      (
          "| No | Tanggal | Sumber | Kategori | Judul Regulasi / Rilis | Status"
          " Audit |"
      ),
      "| :--- | :--- | :--- | :--- | :--- | :--- |",
  ]
  for idx, item in enumerate(sorted_items, start=1):
    clean_title = item.get("title", "-").replace("|", "-")
    url = item.get("url", "#")
    status = item.get("compliance_status", "Pending Review")
    lines.append(
        f"| {idx} | {item.get('detected_at', '-')} | {item.get('source', '-')} |"
        f" {item.get('category', '-')} | [{clean_title}]({url}) | {status} |"
    )

  with open(MD_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
  print(f"[Export] Berhasil memperbarui {CSV_FILE} dan {MD_FILE}.")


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
  url = "https://www.osha.gov/news/newsreleases"
  results = []
  try:
    res = requests.get(url, headers=HEADERS, timeout=20)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    for item in soup.select(".views-row")[:5]:
      link_tag = item.find("a")
      if link_tag:
        title = re.sub(r"\s+", " ", link_tag.get_text(" ", strip=True))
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
            "compliance_status": "Pending Review",
        })
    print(f"[OSHA] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[OSHA] Gagal mengambil data: {e}")
  return results


def fetch_jdih_kemnaker():
  base_url = "https://jdih.kemnaker.go.id"
  results = []
  try:
    res = requests.get(base_url, headers=HEADERS, timeout=25, verify=False)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    seen_urls = set()
    for a_tag in soup.find_all("a", href=True):
      href = a_tag["href"].strip()
      # Kunci hanya pada path detail peraturan resmi Kemnaker
      if "/peraturan/detail/" not in href:
        continue

      # Pisahkan elemen teks anak (tanggal, nomor, judul) dengan " - "
      parts = [t.strip() for t in a_tag.stripped_strings if t.strip()]
      title = " - ".join(parts)

      if not REGULATION_PATTERN.search(title):
        continue

      full_url = f"{base_url}{href}" if href.startswith("/") else href
      if full_url in seen_urls:
        continue

      seen_urls.add(full_url)
      results.append({
          "id": generate_id(full_url),
          "detected_at": get_today_date(),
          "source": "JDIH Kemnaker",
          "category": "K3 & Ketenagakerjaan (ID)",
          "title": title,
          "url": full_url,
          "compliance_status": "Pending Review",
      })
      if len(results) >= 5:
        break
    print(f"[JDIH Kemnaker] Berhasil menarik {len(results)} item valid.")
  except Exception as e:
    print(f"[JDIH Kemnaker] Gagal mengambil data: {e}")
  return results


def main():
  logged_items = load_logged_items()
  logged_ids = {item["id"] for item in logged_items}

  fetched_items = []
  fetched_items.extend(fetch_osha_news())
  fetched_items.extend(fetch_jdih_kemnaker())

  new_items = [item for item in fetched_items if item["id"] not in logged_ids]

  for item in new_items:
    msg = (
        "📋 <b>Pembaruan Regulasi HSE Baru</b>\n"
        f"<b>Sumber:</b> {item['source']} ({item['category']})\n"
        f"<b>Judul:</b> {item['title']}\n"
        f"<b>Tanggal Deteksi:</b> {item['detected_at']}\n"
        f"<b>Tautan:</b> {item['url']}"
    )
    send_telegram_alert(msg)
    logged_items.append(item)
    print(f"Terkirim: [{item['source']}] {item['title']}")

  if new_items:
    save_logged_items(logged_items)
  else:
    print("Tidak ada pembaruan regulasi baru.")

  # Selalu sinkronkan file CSV dan Markdown dari log terbaru
  export_legal_registers(logged_items)


if __name__ == "__main__":
  main()
