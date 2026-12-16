# HSE Regulatory Monitor & Automated Legal Register

[![HSE Regulatory Monitor](https://img.shields.io/badge/Automation-GitHub%20Actions-2088FF?logo=github-actions&logoColor=white)](../../actions)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Telegram Bot API](https://img.shields.io/badge/Alerts-Telegram%20Bot-26A5E4?logo=telegram&logoColor=white)](https://core.telegram.org/bots/api)
[![ISO Compliance](https://img.shields.io/badge/Standard-ISO%2045001%20%7C%20ISO%2014001-009688)](#keterkaitan-audit-iso-45001--iso-14001)

Sistem pemantauan regulasi **K3, Konstruksi, Pertambangan, Lingkungan Hidup, Keselamatan Proses Industri, dan Kawasan Middle East (GCC)** berbasis Python yang berjalan otomatis (*serverless*) menggunakan **GitHub Actions**. Sistem ini menarik pembaruan peraturan dan rilis keselamatan dari sumber nasional maupun internasional, melakukan klasifikasi sektor secara otomatis, mengirimkan peringatan *real-time* ke **Telegram**, serta memperbarui **HSE Legal Register** dalam format Markdown dan CSV untuk kebutuhan audit **ISO 45001:2018** dan **ISO 14001:2015**.

---

## Arsitektur & Alur Kerja Sistem

```text
┌──────────────────────────────────────────────────────────────────────────┐
│                     GitHub Actions (Cron Harian 00:00 UTC)               │
└────────────────────────────────────┬─────────────────────────────────────┘
                                     │
                                     ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                     Multi-Sector Scraper (scraper.py)                    │
│  • Indonesia  : JDIH Kemnaker RI, JDIH ESDM, JDIH PUPR                   │
│  • Middle East: Abu Dhabi Public Health Centre (ADPHC) & Dubai Mun.      │
│  • Global HSE : OSHA US, HSE UK Construction, US MSHA, US EPA, US CSB    │
└────────────────────────────────────┬─────────────────────────────────────┘
                                     │
                                     ▼
┌──────────────────────────────────────────────────────────────────────────┐
│              Deduplikasi SHA-256 & Cross-Sector Classifier               │
│  • Cek riwayat terhadap data/regulasi_log.json                           │
│  • Klasifikasi otomatis ke 8 taksonomi sektor industri & kawasan         │
│  • Filter noise: item administratif dicatat tanpa memicu alert Telegram  │
└───────────────────┬──────────────────────────────────┬───────────────────┘
                    │ (Item Teknis Relevan)            │ (Semua Item Tercatat)
                    ▼                                  ▼
┌───────────────────────────────────┐  ┌───────────────────────────────────┐
│        Telegram Bot Alert         │  │   Auto-Generated Legal Register   │
│  Notifikasi instan dengan tag     │  │  • LEGAL_REGISTER.md (Tabel)      │
│  sektor industri & tautan dokumen │  │  • data/legal_register.csv        │
└───────────────────────────────────┘  └───────────────────────────────────┘
