# HSE Regulatory Monitor & Interactive Legal Register

[![HSE Regulatory Monitor](https://img.shields.io/badge/Automation-GitHub%20Actions-2088FF?logo=github-actions&logoColor=white)](../../actions)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Telegram Bot API](https://img.shields.io/badge/Bot-Telegram%20Push%20%26%20Search-26A5E4?logo=telegram&logoColor=white)](https://core.telegram.org/bots/api)
[![Google Apps Script](https://img.shields.io/badge/Webhook-Google%20Apps%20Script-4285F4?logo=google&logoColor=white)](https://script.google.com/)
[![ISO Compliance](https://img.shields.io/badge/Standard-ISO%2045001%20%7C%20ISO%2014001-009688)](#keterkaitan-audit-iso-45001--iso-14001)

Sistem manajemen pemantauan regulasi dan evaluasi kepatuhan hukum **K3, Konstruksi, Pertambangan, Lingkungan Hidup, Keselamatan Proses Industri, dan Kawasan Middle East (GCC)** berbasis Python yang berjalan otomatis (*serverless*) menggunakan **GitHub Actions** dan **Google Apps Script**. Sistem ini menggabungkan *baseline* peraturan fundamental nasional dengan pemantauan pembaruan regulasi harian lintas sektor, memverifikasi status keberlakuan, mengirimkan peringatan *real-time* ke **Telegram**, memperbarui **HSE Legal Register** siap audit (`LEGAL_REGISTER.md` & `data/legal_register.csv`) sesuai **ISO 45001:2018** dan **ISO 14001:2015**, serta menyediakan bot pencarian interaktif dua arah di Telegram.

---

## Arsitektur & Alur Kerja Sistem

```text
┌──────────────────────────────────────────────────────────────────────────┐
│                     GitHub Actions (Cron Harian 00:00 UTC)               │
└────────────────────────────────────┬─────────────────────────────────────┘
                                     │
                                     ▼
┌──────────────────────────────────────────────────────────────────────────┐
│               Baseline Merger & Multi-Sector Scraper (scraper.py)        │
│  • Baseline   : data/baseline_indonesia_hse.json (12 Regulasi Inti K3L)  │
│  • Indonesia  : JDIH Kemnaker RI, JDIH ESDM, JDIH PUPR                   │
│  • Middle East: Abu Dhabi Public Health Centre (ADPHC) & Dubai Mun.      │
│  • Global HSE : OSHA US, HSE UK Construction, US MSHA, US EPA, US CSB    │
└────────────────────────────────────┬─────────────────────────────────────┘
                                     │
                                     ▼
┌──────────────────────────────────────────────────────────────────────────┐
│     Deduplikasi SHA-256, Verifikasi Status & ISO Audit Schema Mapping    │
│  • Cek riwayat terhadap data/regulasi_log.json                           │
│  • Verifikasi status hukum (Berlaku / Dicabut / Diubah)                  │
│  • Pemetaan otomatis PIC Departemen, Pasal Berlaku & Jadwal Tinjauan     │
│  • Filter noise: item dicabut/expired/administratif disembunyikan dari   │
│    tabel aktif & tidak memicu notifikasi Telegram                        │
└───────────────────┬──────────────────────────────────┬───────────────────┘
                    │ (Item Aktif & Relevan)           │ (Semua Riwayat Tersimpan)
                    ▼                                  ▼
┌───────────────────────────────────┐  ┌───────────────────────────────────┐
│        Telegram Bot Alert         │  │   Auto-Generated Legal Register   │
│  Notifikasi instan dengan tag     │  │  • LEGAL_REGISTER.md (Tabel Audit)│
│  sektor, PIC & jadwal tinjauan    │  │  • data/legal_register.csv        │
└───────────────────────────────────┘  └─────────────────┬─────────────────┘
                                                         │
                                                         ▼
┌──────────────────────────────────────────────────────────────────────────┐
│         Interactive Telegram Search (Google Apps Script Webhook)         │
│  • Query langsung dari Telegram (/cari, /sektor, /terbaru, /statistik)   │
│  • Membaca data/regulasi_log.json dari GitHub tanpa biaya server 24 jam  │
└──────────────────────────────────────────────────────────────────────────┘
