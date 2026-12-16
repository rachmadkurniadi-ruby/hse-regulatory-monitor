import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import time
from bs4 import BeautifulSoup
import requests
import urllib3
from urllib.parse import urljoin


urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

LOG_FILE = "data/regulasi_log.json"
BASELINE_FILE = "data/baseline_indonesia_hse.json"
CSV_FILE = "data/legal_register.csv"
MD_FILE = "LEGAL_REGISTER.md"

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,id;q=0.8",
}

REGULATION_PATTERN = re.compile(
    r"(nomor|no\.?)\s*\d+.*tahun\s*\d{4}", re.IGNORECASE
)

TOPIC_KEYWORDS = {
    "Middle East & GCC HSE": [
        "qatar",
        "uae",
        "united arab emirates",
        "abu dhabi",
        "dubai",
        "saudi",
        "gcc",
        "middle east",
        "oshad",
        "adphc",
        "qcs",
        "kahramaa",
        "moecc",
        "qatarenergy",
        "adnoc",
        "aramco",
        "heat stress",
        "midday break",
    ],
    "Konstruksi & Infrastruktur": [
        "konstruksi",
        "smkk",
        "jasa konstruksi",
        "bangunan",
        "gedung",
        "perancah",
        "scaffolding",
        "ketinggian",
        "working at height",
        "galian",
        "trenching",
        "excavation",
        "crane",
        "pesawat angkat",
        "rigging",
        "lifting",
        "bekisting",
        "formwork",
        "pembongkaran",
        "demolition",
        "jalan tol",
        "jembatan",
        "terowongan",
        "tunneling",
        "construction",
        "fall protection",
        "infrastructure",
        "civil works",
        "cdm",
    ],
    "Pertambangan & Minerba": [
        "pertambangan",
        "minerba",
        "tambang",
        "batubara",
        "mineral",
        "smkp",
        "kepdirjen",
        "alat berat",
        "hauling",
        "peledakan",
        "blasting",
        "tailing",
        "reklamasi",
        "pascatambang",
        "iup",
        "iujp",
        "mining",
        "mine",
        "msha",
        "quarry",
        "surface mine",
        "coal",
        "metal and nonmetal",
    ],
    "Migas, Energi & Kelistrikan": [
        "esdm",
        "energi",
        "migas",
        "minyak dan gas",
        "panas bumi",
        "geothermal",
        "kelistrikan",
        "ketenagalistrikan",
        "kilang",
        "pipa penyalur",
        "oil and gas",
        "refinery",
        "petrochemical",
        "pipeline",
        "offshore",
        "drilling",
        "energy",
        "electrical",
        "high voltage",
        "csb",
    ],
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
        "pfas",
        "epa",
    ],
    "Manufaktur, Kimia & Industri Umum": [
        "manufaktur",
        "pabrik",
        "industri",
        "bahan kimia",
        "b3",
        "bejana tekan",
        "ketel uap",
        "boiler",
        "mesin",
        "loto",
        "lockout",
        "tagout",
        "ruang terbatas",
        "manufacturing",
        "chemical",
        "toxic",
        "machine guarding",
        "confined space",
        "ergonomic",
        "combustible dust",
    ],
    "K3 & Keselamatan Kerja Umum": [
        "keselamatan",
        "kesehatan kerja",
        "k3",
        "smk3",
        "kecelakaan",
        "bahaya",
        "apd",
        "alat pelindung",
        "kebakaran",
        "tanggap darurat",
        "osha",
        "safety",
        "hazard",
        "injury",
        "exposure",
        "violations",
        "penalties",
        "fatality",
    ],
    "Ketenagakerjaan & Hubungan Industrial": [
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

DEFAULT_PIC_MAP = {
    "Middle East & GCC HSE": "HSE & Project Operations",
    "Konstruksi & Infrastruktur": "HSE & Project Engineering",
    "Pertambangan & Minerba": "KTT, Safety Mining & Plant",
    "Migas, Energi & Kelistrikan": "HSE & Process Engineering",
    "Lingkungan & Air Limbah": "Environment / HSE & Utility",
    "Manufaktur, Kimia & Industri Umum": "HSE & Maintenance",
    "K3 & Keselamatan Kerja Umum": "HSE Department",
    "Ketenagakerjaan & Hubungan Industrial": "HRGA & HSE",
}


def get_today_date():
  return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def get_next_review_date(days=180):
  return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")


def ensure_iso_audit_fields(item):
  """Memastikan setiap item memiliki atribut lengkap audit ISO 45001 & ISO 14001."""
  topic = item.get("topic_tag", "K3 & Keselamatan Kerja Umum")
  item.setdefault("obligation_summary", "-")
  item.setdefault(
      "applicable_clause", "Seluruh Klausul Terkait (Perlu Tinjauan Pasal)"
  )
  item.setdefault("internal_reference", "Register K3L / SOP Terkait")
  item.setdefault("pic_department", DEFAULT_PIC_MAP.get(topic, "HSE Department"))
  item.setdefault("last_evaluated", item.get("detected_at", get_today_date()))
  item.setdefault("next_review_date", get_next_review_date(180))
  return item


def fetch_page_excerpt(url, max_chars=3500):
  """Mengambil teks isi utama dari halaman detail regulasi untuk dianalisis AI."""
  try:
    res = requests.get(url, headers=HEADERS, timeout=15, verify=False)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    for tag in soup(["script", "style", "nav", "footer", "header"]):
      tag.decompose()

    paragraphs = [
        re.sub(r"\s+", " ", p.get_text(" ", strip=True))
        for p in soup.find_all(["p", "li", "td"])
        if len(p.get_text(strip=True)) > 35
    ]
    combined = "\n".join(paragraphs)
    return combined[:max_chars]
  except Exception as e:
    print(f"[Page Excerpt] Gagal membaca teks halaman {url}: {e}")
    return ""


def analyze_with_gemini(item):
  """Menggunakan Gemini API untuk mengekstrak ringkasan kewajiban dan dokumen terdampak."""
  if not GEMINI_API_KEY:
    return item

  excerpt = fetch_page_excerpt(item.get("url", ""))
  source_context = (
      excerpt
      if len(excerpt) >= 120
      else "Teks isi detail tidak tersedia di halaman web (hanya judul/metadata)."
  )

  prompt = (
      "Anda adalah Senior HSE Lead Auditor (ISO 45001 & ISO 14001). Analisis"
      " pembaruan regulasi/rilis keselamatan berikut untuk kebutuhan Legal"
      " Register perusahaan.\n\n"
      f"Sumber: {item.get('source')}\n"
      f"Sektor: {item.get('topic_tag')}\n"
      f"Judul: {item.get('title')}\n"
      f"Cuplikan Teks Halaman:\n{source_context}\n\n"
      "Instruksi ketat:\n"
      "1. Jawab HANYA dalam format JSON valid dengan 3 kunci:"
      ' "obligation_summary", "applicable_clause", dan "internal_reference".\n'
      "2. obligation_summary: Ringkasan inti kewajiban, temuan pelanggaran, atau"
      " perubahan aturan dalam 1-2 kalimat Bahasa Indonesia yang padat dan"
      " operasional. Jika cuplikan teks tidak tersedia, rangkum fokus topiknya"
      " secara objektif dan tambahkan catatan perlu unduh dokumen resmi.\n"
      "3. applicable_clause: Sebutkan standar/pasal/regulasi spesifik yang"
      " disebut dalam teks (misal: 29 CFR 1910.147 LOTO, atau PP 22/2021). Jika"
      " tidak tertulis di cuplikan teks, isi persis dengan: 'Perlu verifikasi"
      " pasal pada dokumen sumber'. Jangan mengarang nomor pasal.\n"
      "4. internal_reference: Sebutkan 1-2 contoh dokumen/SOP/izin perusahaan"
      " yang paling terdampak (misal: 'SOP LOTO, HIRADC & Program Inspeksi"
      " Mesin')."
  )

  endpoint = (
      "https://generativelanguage.googleapis.com/v1beta/models/"
      f"gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
  )
  payload = {
      "contents": [{"parts": [{"text": prompt}]}],
      "generationConfig": {
          "temperature": 0.2,
          "responseMimeType": "application/json",
      },
  }

  try:
    res = requests.post(endpoint, json=payload, timeout=25)
    res.raise_for_status()
    data = res.json()
    raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(raw_text)

    if parsed.get("obligation_summary"):
      item["obligation_summary"] = str(parsed["obligation_summary"]).strip()
    if parsed.get("applicable_clause"):
      item["applicable_clause"] = str(parsed["applicable_clause"]).strip()
    if parsed.get("internal_reference"):
      item["internal_reference"] = str(parsed["internal_reference"]).strip()

    print(f"[Gemini AI] Berhasil menganalisis: {item['title'][:55]}...")
    time.sleep(2)  # Jeda aman untuk menghormati rate limit Free Tier
  except Exception as e:
    print(f"[Gemini AI] Dilewati (fallback ke default): {e}")

  return item


def check_kemnaker_legal_status(detail_url):
  try:
    res = requests.get(detail_url, headers=HEADERS, timeout=15, verify=False)
    res.raise_for_status()
    page_text = (
        BeautifulSoup(res.text, "html.parser").get_text(" ", strip=True).lower()
    )

    if any(
        kw in page_text
        for kw in [
            "status : dicabut",
            "status: dicabut",
            "tidak berlaku",
            "telah dicabut",
        ]
    ):
      return "Dicabut / Tidak Berlaku", False
    if any(
        kw in page_text
        for kw in ["status : diubah", "status: diubah", "telah diubah"]
    ):
      return "Aktif (Dengan Perubahan)", True
    return "Aktif / Berlaku", True
  except Exception:
    return "Aktif / Berlaku", True


def classify_regulation(title, source, detail_url=""):
  title_lower = title.lower()

  if any(
      kw in title_lower
      for kw in ["pencabutan", "dicabut", "tidak berlaku", "revoked", "repealed"]
  ):
    return "Regulasi Dicabut / Expired", "Dicabut / Tidak Berlaku", False

  legal_status = "Aktif / Berlaku"
  if source == "JDIH Kemnaker" and "/peraturan/detail/" in detail_url:
    legal_status, is_active = check_kemnaker_legal_status(detail_url)
    if not is_active:
      return "Regulasi Dicabut / Expired", legal_status, False

  for topic, keywords in TOPIC_KEYWORDS.items():
    if any(kw in title_lower for kw in keywords):
      return topic, f"Relevan ({legal_status})", True

  default_source_map = {
      "Middle East HSE (ADPHC/Dubai)": "Middle East & GCC HSE",
      "HSE UK Construction": "Konstruksi & Infrastruktur",
      "JDIH PUPR": "Konstruksi & Infrastruktur",
      "US MSHA": "Pertambangan & Minerba",
      "JDIH ESDM": "Migas, Energi & Kelistrikan",
      "OSHA US": "K3 & Keselamatan Kerja Umum",
      "US EPA": "Lingkungan & Air Limbah",
      "US CSB": "Migas, Energi & Kelistrikan",
  }
  if source in default_source_map:
    return default_source_map[source], f"Relevan ({legal_status})", True

  return "Administratif / Umum", "Tidak Relevan (Administratif)", False


def load_logged_items():
  items = []
  if os.path.exists(LOG_FILE):
    with open(LOG_FILE, "r", encoding="utf-8") as f:
      items = json.load(f)

  existing_ids = {item["id"] for item in items}

  if os.path.exists(BASELINE_FILE):
    with open(BASELINE_FILE, "r", encoding="utf-8") as f:
      baseline_items = json.load(f)
    added_baseline = 0
    for b_item in baseline_items:
      if b_item["id"] not in existing_ids:
        items.append(ensure_iso_audit_fields(b_item))
        existing_ids.add(b_item["id"])
        added_baseline += 1
    if added_baseline > 0:
      print(
          f"[Baseline] Menambahkan {added_baseline} regulasi fundamental ke"
          " database."
      )

  for item in items:
    status = item.get("compliance_status", "")
    if status in ("", "Pending Review", None) or "topic_tag" not in item:
      topic, new_status, _ = classify_regulation(
          item.get("title", ""), item.get("source", ""), item.get("url", "")
      )
      item["topic_tag"] = topic
      item["compliance_status"] = new_status
    ensure_iso_audit_fields(item)

  return items


def save_logged_items(items):
  os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
  with open(LOG_FILE, "w", encoding="utf-8") as f:
    json.dump(items, f, indent=2, ensure_ascii=False)


def export_legal_registers(items):
  active_items = [
      item
      for item in items
      if item.get("compliance_status", "").startswith("Relevan")
  ]
  sorted_items = sorted(
      active_items,
      key=lambda x: (
          0 if "Baseline" in x.get("source", "") else 1,
          x.get("detected_at", ""),
      ),
      reverse=False,
  )

  # 1. Ekspor ke CSV
  os.makedirs(os.path.dirname(CSV_FILE), exist_ok=True)
  with open(CSV_FILE, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f)
    writer.writerow([
        "No",
        "Tanggal Terdeteksi",
        "Sumber",
        "Sektor / Kawasan",
        "Judul Regulasi / Rilis",
        "Ringkasan Kewajiban / Temuan",
        "Pasal / Klausul Berlaku",
        "Referensi Dokumen Internal (SOP/Izin)",
        "PIC Departemen",
        "Status Kepatuhan",
        "Evaluasi Terakhir",
        "Jadwal Tinjauan Berikutnya",
        "Tautan Dokumen",
    ])
    for idx, item in enumerate(sorted_items, start=1):
      writer.writerow([
          idx,
          item.get("detected_at", "-"),
          item.get("source", "-"),
          item.get("topic_tag", "-"),
          item.get("title", "-"),
          item.get("obligation_summary", "-"),
          item.get("applicable_clause", "-"),
          item.get("internal_reference", "-"),
          item.get("pic_department", "-"),
          item.get("compliance_status", "-"),
          item.get("last_evaluated", "-"),
          item.get("next_review_date", "-"),
          item.get("url", "-"),
      ])

  # 2. Ekspor ke Markdown (LEGAL_REGISTER.md)
  lines = [
      "# Daftar Identifikasi & Evaluasi Kepatuhan Peraturan K3L (ISO 45001 &"
      " ISO 14001 Legal Register)",
      "",
      (
          f"*Terakhir diperbarui otomatis: **{get_today_date()} (UTC)** | Total"
          f" regulasi aktif & relevan: **{len(sorted_items)}** dokumen"
          f" (mencakup Regulasi Baseline Nasional & Pembaruan Terkini)*"
      ),
      "",
      (
          "| No | Sektor / Kawasan | Judul Regulasi / Rilis | Ringkasan"
          " Kewajiban / Temuan | Pasal / Klausul Berlaku | Referensi Internal"
          " (SOP/Izin) | PIC | Status Kepatuhan | Tinjauan Berikutnya |"
      ),
      "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
  ]
  for idx, item in enumerate(sorted_items, start=1):
    clean_title = item.get("title", "-").replace("|", "-")
    clean_summary = item.get("obligation_summary", "-").replace("|", "-")
    clean_clause = item.get("applicable_clause", "-").replace("|", "-")
    clean_ref = item.get("internal_reference", "-").replace("|", "-")
    url = item.get("url", "#")
    topic = item.get("topic_tag", "-")
    pic = item.get("pic_department", "-")
    status = item.get("compliance_status", "-")
    next_rev = item.get("next_review_date", "-")
    source = item.get("source", "-")

    lines.append(
        f"| {idx} | {topic} | [{clean_title}]({url}) *({source})* |"
        f" {clean_summary} | {clean_clause} | {clean_ref} | {pic} | {status} |"
        f" {next_rev} |"
    )

  with open(MD_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
  print(
      f"[Export] Berhasil memperbarui {CSV_FILE} dan {MD_FILE}"
      f" ({len(sorted_items)} item aktif ditampilkan)."
  )


def generate_id(text):
  return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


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


def build_scraped_item(source, title, url):
  topic, status, is_relevant = classify_regulation(title, source, url)
  item = {
      "id": generate_id(url),
      "detected_at": get_today_date(),
      "source": source,
      "topic_tag": topic,
      "is_relevant": is_relevant,
      "title": title,
      "url": url,
      "compliance_status": status,
  }
  return ensure_iso_audit_fields(item)


def fetch_construction_safety():
  results = []
  seen_urls = set()

  uk_url = "https://press.hse.gov.uk/category/construction/"
  try:
    res = requests.get(uk_url, headers=HEADERS, timeout=20)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    for a_tag in soup.select("h2 a, h3 a, .entry-title a"):
      title = re.sub(r"\s+", " ", a_tag.get_text(" ", strip=True))
      href = a_tag.get("href", "").strip()
      if len(title) < 20 or not href or href in seen_urls:
        continue

      seen_urls.add(href)
      results.append(build_scraped_item("HSE UK Construction", title, href))
      if len(results) >= 5:
        break
    print(f"[HSE UK Construction] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[HSE UK Construction] Gagal mengambil data: {e}")

  pupr_base = "https://jdih.pu.go.id"
  pupr_count = 0
  try:
    res = requests.get(pupr_base, headers=HEADERS, timeout=15, verify=False)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    for a_tag in soup.find_all("a", href=True):
      href = a_tag["href"].strip()
      parts = [t.strip() for t in a_tag.stripped_strings if t.strip()]
      title = " - ".join(parts)

      if not REGULATION_PATTERN.search(title):
        continue

      full_url = f"{pupr_base}{href}" if href.startswith("/") else href
      if not full_url.startswith("http") or full_url in seen_urls:
        continue

      seen_urls.add(full_url)
      results.append(build_scraped_item("JDIH PUPR", title, full_url))
      pupr_count += 1
      if pupr_count >= 5:
        break
    print(f"[JDIH PUPR] Berhasil menarik {pupr_count} item valid.")
  except Exception as e:
    print(f"[JDIH PUPR] Gagal mengambil data: {e}")

  return results


def fetch_middle_east_hse():
  sources = [
      (
          "https://www.adphc.gov.ae/en/Media-Center/News",
          "https://www.adphc.gov.ae",
      ),
      ("https://www.dm.gov.ae/media-center/news/", "https://www.dm.gov.ae"),
  ]
  results = []
  seen_urls = set()

  for target_url, base_url in sources:
    try:
      res = requests.get(target_url, headers=HEADERS, timeout=20, verify=False)
      res.raise_for_status()
      soup = BeautifulSoup(res.text, "html.parser")

      for a_tag in soup.find_all("a", href=True):
        title = re.sub(r"\s+", " ", a_tag.get_text(" ", strip=True))
        href = a_tag["href"].strip()
        if len(title) < 25:
          continue

        if not any(
            kw in title.lower()
            for kw in [
                "safety",
                "health",
                "oshad",
                "environment",
                "worker",
                "heat",
                "sustainability",
                "waste",
                "regulation",
                "standard",
                "inspection",
                "hazardous",
                "construction",
            ]
        ):
          continue

        full_url = f"{base_url}{href}" if href.startswith("/") else href
        if not full_url.startswith("http") or full_url in seen_urls:
          continue

        seen_urls.add(full_url)
        results.append(
            build_scraped_item("Middle East HSE (ADPHC/Dubai)", title, full_url)
        )
        if len(results) >= 5:
          break
      print(
          f"[Middle East HSE] Berhasil menarik {len(results)} item dari"
          f" {base_url}."
      )
    except Exception as e:
      print(f"[Middle East HSE] Gagal mengakses {base_url}: {e}")

  return results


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
        results.append(build_scraped_item("OSHA US", title, full_url))
    print(f"[OSHA] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[OSHA] Gagal mengambil data: {e}")
  return results


def fetch_msha_mining():
  url = "https://www.msha.gov/news-media/news-releases"
  results = []
  try:
    res = requests.get(url, headers=HEADERS, timeout=20)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    seen_urls = set()
    for a_tag in soup.select(
        ".views-row a, h3 a, .usa-collection__heading a"
    ):
      title = re.sub(r"\s+", " ", a_tag.get_text(" ", strip=True))
      href = a_tag.get("href", "").strip()
      if len(title) < 20 or not href:
        continue

      full_url = f"https://www.msha.gov{href}" if href.startswith("/") else href
      if full_url in seen_urls or "news-releases" == href.strip("/"):
        continue

      seen_urls.add(full_url)
      results.append(build_scraped_item("US MSHA", title, full_url))
      if len(results) >= 5:
        break
    print(f"[US MSHA - Pertambangan] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[US MSHA - Pertambangan] Gagal mengambil data: {e}")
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
      results.append(build_scraped_item("JDIH Kemnaker", title, full_url))
      if len(results) >= 5:
        break
    print(f"[JDIH Kemnaker] Berhasil menarik {len(results)} item valid.")
  except Exception as e:
    print(f"[JDIH Kemnaker] Gagal mengambil data: {e}")
  return results


def fetch_jdih_esdm():
  base_url = "https://jdih.esdm.go.id"
  results = []
  try:
    res = requests.get(base_url, headers=HEADERS, timeout=15, verify=False)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    seen_urls = set()
    for a_tag in soup.find_all("a", href=True):
      href = a_tag["href"].strip()
      parts = [t.strip() for t in a_tag.stripped_strings if t.strip()]
      title = " - ".join(parts)

      if not REGULATION_PATTERN.search(title):
        continue

      full_url = f"{base_url}{href}" if href.startswith("/") else href
      if not full_url.startswith("http") or full_url in seen_urls:
        continue

      seen_urls.add(full_url)
      results.append(build_scraped_item("JDIH ESDM", title, full_url))
      if len(results) >= 5:
        break
    print(f"[JDIH ESDM] Berhasil menarik {len(results)} item valid.")
  except Exception as e:
    print(f"[JDIH ESDM] Gagal mengambil data: {e}")
  return results


def fetch_epa_environment():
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
      results.append(build_scraped_item("US EPA", title, full_url))
      if len(results) >= 5:
        break
    print(f"[US EPA] Berhasil menarik {len(results)} item.")
  except Exception as e:
    print(f"[US EPA] Gagal mengambil data: {e}")
  return results


def fetch_csb_energy_safety():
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
      results.append(build_scraped_item("US CSB", title, full_url))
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
  fetched_items.extend(fetch_construction_safety())
  fetched_items.extend(fetch_middle_east_hse())
  fetched_items.extend(fetch_osha_news())
  fetched_items.extend(fetch_msha_mining())
  fetched_items.extend(fetch_jdih_kemnaker())
  fetched_items.extend(fetch_jdih_esdm())
  fetched_items.extend(fetch_epa_environment())
  fetched_items.extend(fetch_csb_energy_safety())

  new_items = [item for item in fetched_items if item["id"] not in logged_ids]

  for item in new_items:
    is_relevant = item.pop("is_relevant", True)

    if is_relevant:
      item = analyze_with_gemini(item)

    logged_items.append(item)

    if is_relevant:
      summary_line = (
          f"<b>Inti Kewajiban/Temuan:</b> {item['obligation_summary']}\n"
          if item.get("obligation_summary") not in ("-", "", None)
          else ""
      )
      msg = (
          "📋 <b>Pembaruan Regulasi HSE Baru</b>\n"
          f"<b>Sektor:</b> #{item['topic_tag'].replace(' ', '_')}\n"
          f"<b>Sumber:</b> {item['source']}\n"
          f"<b>Judul:</b> {item['title']}\n"
          f"{summary_line}"
          f"<b>Dokumen Terdampak:</b> {item['internal_reference']}\n"
          f"<b>PIC Default:</b> {item['pic_department']} | <b>Tinjauan:</b>"
          f" {item['next_review_date']}\n"
          f"<b>Tautan:</b> {item['url']}"
      )
      send_telegram_alert(msg)
      print(f"Terkirim ke Telegram: [{item['topic_tag']}] {item['title']}")
    else:
      print(
          f"Disembunyikan & Dicatat ({item['compliance_status']}):"
          f" [{item['source']}] {item['title']}"
      )

  save_logged_items(logged_items)
  export_legal_registers(logged_items)


if __name__ == "__main__":
  main()
