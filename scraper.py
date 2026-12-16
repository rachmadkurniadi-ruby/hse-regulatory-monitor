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

TOPIC_KEYWORDS = {
    "Lingkungan & Air Limbah": [
        "lingkungan",
        "air limbah",
        "baku mutu",
        "pertek",
        "ipal",
        "limbah b3",
        "amdal",
        "ukl-upl",
        "emisi",
        "pencemaran",
        "konservasi",
        "wastewater",
        "effluent",
        "water",
        "clean water",
        "hazardous waste",
        "environmental",
        "emission",
        "air quality",
        "chemical",
        "pfas",
        "epa",
    ],
    "Energi, Migas & Pertambangan": [
        "esdm",
        "energi",
        "minerba",
        "pertambangan",
        "migas",
        "minyak dan gas",
        "panas bumi",
        "kelistrikan",
        "smkp",
        "alat berat",
        "mining",
        "oil and gas",
        "refinery",
        "petrochemical",
        "pipeline",
        "energy",
        "trenching",
        "excavation",
        "explosion",
        "fire",
        "csb",
    ],
    "K3 & Keselamatan Kerja": [
        "keselamatan",
        "kesehatan kerja",
        "k3",
        "smk3",
        "kecelakaan",
        "bahaya",
        "loto",
        "lockout",
        "tagout",
        "ruang terbatas",
        "ketinggian",
        "apd",
        "alat pelindung",
        "kebakaran",
        "osha",
        "safety",
        "hazard",
        "injury",
        "toxic",
        "exposure",
        "violations",
        "penalties",
        "fatality",
        "construction",
        "confined space",
    ],
    "Ketenagakerjaan Umum": [
        "ketenagakerjaan",
        "upah",
        "pekerja",
        "buruh",
        "serikat",
        "perselisihan",
        "jaminan sosial",
        "bpjs",
        "pelatihan kerja",
        "kompetensi",
    ],
}


def classify_regulation(title, source):
  title_lower = title.lower()

  for topic, keywords in TOPIC_KEYWORDS.items():
    if any(kw in title_lower for kw in keywords):
      return topic, True

  if source in ("OSHA US", "US EPA", "US CSB"):
    default_map = {
        "OSHA US": "K3 & Keselamatan Kerja",
        "US EPA": "Lingkungan & Air Limbah",
        "US CSB": "Energi, Migas & Pertambangan",
    }
    return default_map[source], True

  return "Administratif / Umum", False


def load_logged_items():
  if not os.path.exists(LOG_FILE):
    return []
  with open(LOG_FILE, "r", encoding="utf-8") as f:
    items = json.load(f)

  for item in items:
    if "topic_tag" not in item:
      topic, is_relevant = classify_regulation(
          item.get("title", ""), item.get("source", "")
      )
      item["topic_tag"] = topic
      if not is_relevant and item.get("compliance_status") in (
          None,
          "Pending Review",
      ):
        item["compliance_status"] = "Tidak Relevan (Administratif)"
  return items


def save_logged_items(items):
  os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
  with open(LOG_FILE, "w", encoding="utf-8") as f:
    json.dump(items, f, indent=2, ensure_ascii=False)


def export_legal_registers(items):
  sorted_items = sorted(
      items, key=lambda x: x.get("detected_at", ""), reverse=True
  )

  # 1. Ekspor ke CSV
  os.makedirs(os.path.dirname(CSV_FILE), exist_ok=True)
  with open(CSV_FILE, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f)
    writer.writerow([
        "No",
        "Tanggal Terdeteksi",
        "Sumber",
        "Topik Teknis",
        "Judul Regulasi / Berita",
        "Tautan Dokumen",
        "Status Evaluasi Kepatuhan",
    ])
    for idx, item in enumerate(sorted_items, start=1):
      writer.writerow([
          idx,
          item.get("detected_at", "-"),
          item.get("source", "-"),
          item.get("topic_tag", "-"),
          item.get("title", "-"),
          item.get("url", "-"),
          item.get("compliance_status", "Pending Review"),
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
          "| No | Tanggal | Sumber | Topik Teknis | Judul Regulasi / Rilis |"
          " Status Audit |"
      ),
      "| :--- | :--- | :--- | :--- | :--- | :--- |",
  ]
  for idx, item in enumerate(sorted_items, start=1):
    clean_title = item.get("title", "-").replace("|", "-")
    url = item.get("url", "#")
    topic = item.get("topic_tag", "-")
    status = item.get("compliance_status", "Pending Review")
    lines.append(
        f"| {idx} | {item.get('detected_at', '-')} | {item.get('source', '-')} |"
        f" {topic} | [{clean_title}]({url}) | {status} |"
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
        topic, is_relevant = classify_regulation(title, "OSHA US")
        results.append({
            "id": generate_id(full_url),
            "detected_at": get_today_date(),
            "source": "OSHA US",
            "topic_tag": topic,
            "is_relevant": is_relevant,
            "title": title,
            "url": full_url,
            "compliance_status": (
                "Pending Review"
                if is_relevant
                else "Tidak Relevan (Administratif)"
            ),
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
      if "/peraturan/detail/" not in href:
        continue

      parts = [t.strip() for t in a_tag.stripped_strings if t.strip()]
      title = " - ".join(parts)

      if not REGULATION_PATTERN.search(title):
        continue

      full_url = f"{base_url}{href}" if href.startswith("/") else href
      if full_url in seen_urls:
        continue

      seen_urls.add(full_url)
      topic, is_relevant = classify_regulation(title, "JDIH Kemnaker")
      results.append({
          "id": generate_id(full_url),
          "detected_at": get_today_date(),
          "source": "JDIH Kemnaker",
          "topic_tag": topic,
          "is_relevant": is_relevant,
          "title": title,
          "url": full_url,
          "compliance_status": (
              "Pending Review"
              if is_relevant
              else "Tidak Relevan (Administratif)"
          ),
      })
      if len(results) >= 5:
        break
    print(f"[JDIH Kemnaker] Berhasil menarik {len(results)} item valid.")
  except Exception as e:
    print(f"[JDIH Kemnaker] Gagal mengambil data: {e}")
  return results


def fetch_epa_environment():
  """Mengambil rilis regulasi & penegakan lingkungan (air limbah, emisi, B3) dari US EPA."""
  url = "https://www.epa.gov/newsreleases/search"
  results = []
  try:
    res = requests.get(url, headers=HEADERS, timeout=20)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    seen_urls = set()
    for a_tag in soup.select("h3 a, .usa-collection__heading a"):
      title = re.sub(r"\s+", " ", a_tag.get_text(" ", strip=True))
      href = a_tag.get("href", "").strip()
      if not href or len(title) < 20:
        continue

      full_url = f"https://www.epa.gov{href}" if href.startswith("/") else href
      if full_url in seen_urls:
        continue

      seen_urls.add(full_url)
      topic, is_relevant = classify_regulation(title, "US EPA")
      results.append({
          "id": generate_id(full_url),
          "detected_at": get_today_date(),
          "source": "US EPA",
          "topic_tag": topic,
          "is_relevant": is_relevant,
          "title": title,
          "url": full_url,
          "compliance_status": "Pending Review",
      })
      if len(results) >= 5:
        break
    print(f"[US EPA] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[US EPA] Gagal mengambil data: {e}")
  return results


def fetch_csb_energy_safety():
  """Mengambil buletin investigasi keselamatan proses industri & energi dari US CSB."""
  url = "https://www.csb.gov/news/"
  results = []
  try:
    res = requests.get(url, headers=HEADERS, timeout=20)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    seen_urls = set()
    for a_tag in soup.find_all("a", href=True):
      href = a_tag["href"].strip()
      title = re.sub(r"\s+", " ", a_tag.get_text(" ", strip=True))
      if len(title) < 25 or "read more" in title.lower():
        continue
      if not any(
          seg in href.lower()
          for seg in ["/news/", "/investigations/", "csb.gov"]
      ):
        continue

      full_url = f"https://www.csb.gov{href}" if href.startswith("/") else href
      if full_url in seen_urls or full_url.rstrip("/") == url.rstrip("/"):
        continue

      seen_urls.add(full_url)
      topic, is_relevant = classify_regulation(title, "US CSB")
      results.append({
          "id": generate_id(full_url),
          "detected_at": get_today_date(),
          "source": "US CSB",
          "topic_tag": topic,
          "is_relevant": is_relevant,
          "title": title,
          "url": full_url,
          "compliance_status": "Pending Review",
      })
      if len(results) >= 5:
        break
    print(f"[US CSB] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[US CSB] Gagal mengambil data: {e}")
  return results


def main():
  logged_items = load_logged_items()
  logged_ids = {item["id"] for item in logged_items}

  fetched_items = []
  fetched_items.extend(fetch_osha_news())
  fetched_items.extend(fetch_jdih_kemnaker())
  fetched_items.extend(fetch_epa_environment())
  fetched_items.extend(fetch_csb_energy_safety())

  new_items = [item for item in fetched_items if item["id"] not in logged_ids]

  for item in new_items:
    is_relevant = item.pop("is_relevant", True)
    logged_items.append(item)

    if is_relevant:
      msg = (
          "📋 <b>Pembaruan Regulasi HSE Baru</b>\n"
          f"<b>Topik:</b> #{item['topic_tag'].replace(' ', '_')}\n"
          f"<b>Sumber:</b> {item['source']}\n"
          f"<b>Judul:</b> {item['title']}\n"
          f"<b>Tanggal Deteksi:</b> {item['detected_at']}\n"
          f"<b>Tautan:</b> {item['url']}"
      )
      send_telegram_alert(msg)
      print(f"Terkirim ke Telegram: [{item['topic_tag']}] {item['title']}")
    else:
      print(
          f"Dicatat (Skip Alert - Administratif): [{item['source']}]"
          f" {item['title']}"
      )

  save_logged_items(logged_items)
  export_legal_registers(logged_items)


if __name__ == "__main__":
  main()
