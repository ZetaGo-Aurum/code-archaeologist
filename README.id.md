<p align="center">
<a href="./README.md">English</a> | <b>Bahasa Indonesia</b>
</p>

<p align="center">
<img src="./docs/screenshot-overview.png" alt="Ringkasan, tema terang" width="32%">
<img src="./docs/screenshot-dependency-graph.png" alt="Graf dependensi, tema gelap" width="32%">
<img src="./docs/screenshot-complexity.png" alt="Kompleksitas dalam bahasa Indonesia, tema gelap" width="32%">
</p>

<p align="center">
<img src="https://img.shields.io/badge/Versi-1.1.0-1b1a17?style=for-the-badge">
<img src="https://img.shields.io/badge/Oleh-ZetaGo--Aurum-b5851a?style=for-the-badge">
<img src="https://img.shields.io/badge/Python-3.12%2B-3776ab?style=for-the-badge&logo=python&logoColor=white">
</p>
<p align="center">
<img src="https://img.shields.io/badge/Brand-ALEOCROPHIC-6a4ce2?style=flat-square">
<img src="https://img.shields.io/badge/Lokal-tanpa%20upload-0aac23?style=flat-square">
<img src="https://img.shields.io/badge/Hanya%20baca-kode%20tidak%20disentuh-008a17?style=flat-square">
<img src="https://img.shields.io/badge/Termux-didukung-000000?style=flat-square&logo=android&logoColor=white">
<img src="https://img.shields.io/badge/UI-English%20%7C%20Indonesia-257de0?style=flat-square">
<img src="https://img.shields.io/badge/Lisensi-MIT-ec4647?style=flat-square">
</p>

<h1 align="center">Code Archaeologist</h1>
<p align="center"><b>Baca codebase yang asing seperti arkeolog membaca situs galian.</b></p>
<p align="center">Graf dependensi, deteksi kode mati berbasis bukti, tebakan arsitektur, DNA codebase, dampak perubahan, riwayat Git, dan dokumentasi otomatis. Semuanya berjalan di perangkatmu sendiri.</p>

<div align="center">
  <a href="https://trakteer.id/Aleocrophic/tip" target="_blank"><img src="https://img.shields.io/badge/Trakteer-Dukung%20developer-ff5e5b?style=for-the-badge" alt="Trakteer"></a>
  <a href="https://chat.whatsapp.com/KwTSsF7t5868ERksMPamyQ" target="_blank"><img src="https://img.shields.io/badge/WhatsApp-Gabung%20komunitas-25D366?style=for-the-badge" alt="Komunitas WhatsApp"></a>
</div>

---

## Yang baru di 1.1.0

- **Desain dashboard baru.** Tata letak bergaya editorial yang tenang, satu aksen emas, garis tipis, dan tema terang sebagai bawaan. Tema gelap tinggal sekali klik. Tanpa efek kaca buram dan tanpa gradasi.
- **Graf yang lebih enak dipakai.** Semua grafik punya tooltip saat disorot atau difokus dengan keyboard. Graf dependensi menyorot tetangga node yang disentuh, melengkungkan relasi dua arah supaya siklus mudah terlihat, mendukung geser dan cubit (pinch) di layar sentuh, dan punya tombol zoom, pas layar, label, serta jeda. Tata letaknya memakai Barnes-Hut sehingga graf besar tetap lancar.
- **Grafik baru.** Scatter file (ukuran dibanding kompleksitas puncak), perkembangan Git dalam bentuk small multiples dengan crosshair yang sinkron (tidak ada lagi beberapa skala dicampur di satu sumbu), radar dan strip warna untuk DNA codebase, serta tampilan tabel di balik setiap grafik batang.
- **Bahasa Indonesia.** Seluruh antarmuka bisa berganti antara English dan Indonesia. Teks analisis dari server (catatan, alasan, penjelasan) ikut diterjemahkan. Format angka dan tanggal mengikuti bahasa yang dipilih.
- **Dukungan Termux.** `run_server.sh` mengenali Termux, memasang kebutuhan yang kurang, lalu membuka dashboard di browser Android. Tampilannya nyaman di layar HP.
- **Dokumentasi yang dirender.** Laporan ditampilkan sebagai halaman yang rapi, dengan pilihan untuk melihat Markdown mentahnya.
- **Teks lebih bersih.** Laporan, ekspor, dan CLI tidak lagi memakai tanda pisah tipografis atau panah.

---

## Tangkapan layar

<table>
<tr>
<td align="center" valign="top"><img src="./docs/screenshot-dead-code.png" alt="Temuan kode mati" width="250"><br><sub>Kode mati dengan keyakinan, alasan, dan bukti</sub></td>
<td align="center" valign="top"><img src="./docs/screenshot-mobile-id.png" alt="Tampilan HP dalam bahasa Indonesia" width="150"><br><sub>Tampilan HP dalam bahasa Indonesia</sub></td>
<td align="center" valign="top"><img src="./docs/screenshot-mobile-graph.png" alt="Graf di HP" width="150"><br><sub>Graf dependensi di HP</sub></td>
</tr>
</table>

Baris paling atas: ringkasan (terang), graf dependensi (gelap), kompleksitas dalam bahasa Indonesia (gelap). Semua tangkapan layar memakai proyek contoh `samples/demo_shop` yang ikut di repositori.

---

## Kenapa Code Archaeologist?

| Pertanyaan | Linter atau alat metrik biasa | Code Archaeologist |
| --- | --- | --- |
| Seperti apa bentuk codebase ini? | Tidak | Graf file, modul, kelas, dan fungsi, plus tebakan arsitektur |
| Siapa yang bergantung pada file ini? | Sebagian | Penelusuran dependensi terbalik dengan penjelasan per file |
| Apakah kode ini mati? | Sering hanya ya atau tidak | Skor keyakinan, alasan, bukti, dan aturan pelindung untuk kode dinamis |
| Ada import yang melingkar? | Tidak | Grup siklus tingkat file dan tingkat kelas |
| Bagaimana strukturnya berubah? | Tidak | Snapshot struktur per commit dari Git |
| Bisa membandingkan dua versi? | Tidak | Sidik jari DNA codebase dan tingkat kemiripan |
| Hasilnya bisa dibagikan? | Sebagian | Ekspor JSON, CSV, Markdown, HTML, dokumentasi, dan graf |
| Kodenya diunggah? | Tergantung | Tidak pernah. Tanpa koneksi keluar, tanpa telemetri |
| Kodenya dijalankan? | Tergantung | Tidak pernah. Hanya parsing statis, hanya baca |

---

## Sepuluh tampilan

| # | Tampilan | Isinya |
| --- | --- | --- |
| 1 | **Ringkasan** | Angka utama, kesehatan arsitektur per metrik, tebakan arsitektur, sebaran kompleksitas, bahasa, kategori file, DNA codebase |
| 2 | **Penjelajah** | Pohon folder, pencarian file dan simbol, simbol dengan signature dan nomor baris, dependensi masuk dan keluar, penampil kode |
| 3 | **Graf dependensi** | Level file atau simbol, sorot hasil pencarian, hanya siklus, kelompok per modul, fokus tetangga, dukungan sentuh dan cubit, panel detail |
| 4 | **Arsitektur** | Skor pola beserta buktinya, peta komponen, lapisan terdeteksi, tabel komponen |
| 5 | **Kode mati** | Temuan dengan keyakinan, tingkat, alasan, bukti, dan saran; filter tingkat, jenis, dan ambang |
| 6 | **Kompleksitas** | Scatter file, sebaran, fungsi paling kompleks, tabel file yang bisa diurutkan, indeks maintainability untuk Python |
| 7 | **Dampak perubahan** | Pilih file yang akan diubah, lihat file terdampak beserta kedalaman, keyakinan, dan penjelasan, plus graf dampaknya |
| 8 | **Riwayat Git** | Perkembangan baris kode, relasi, dan siklus dalam small multiples, penanda struktural, tabel commit |
| 9 | **Dokumentasi** | Laporan analisis, dokumentasi teknis, dan dokumen arsitektur, dalam tampilan rapi atau Markdown, bisa disalin dan diunduh |
| 10 | **Pengaturan** | Bawaan analisis, bahasa, tema, cache, catatan privasi, dan bagian Tentang |

---

## Mulai cepat

### Kebutuhan

- Python 3.12 atau lebih baru
- Windows 10/11, Linux, macOS, atau Android dengan Termux
- Tidak perlu server database, Node.js, maupun internet saat berjalan

### Windows

```bat
run_server.bat
```

Saat pertama kali dijalankan, launcher membuat virtual environment di `.venv`, memasang `requirements.txt`, lalu membuka **http://127.0.0.1:8765**.

### Linux dan macOS

```bash
chmod +x run_server.sh
./run_server.sh
```

### Android (Termux)

Pasang Termux dari F-Droid atau rilis resmi di GitHub, lalu:

```bash
pkg update && pkg upgrade
pkg install git
git clone https://github.com/ZetaGo-Aurum/code-archaeologist.git
cd code-archaeologist
bash run_server.sh
```

Yang dilakukan launcher di Termux:

1. Memasang `python`, `python-pip`, `git`, dan `build-essential` lewat `pkg` kalau belum ada.
2. Membuat `.venv` dan memasang `requirements-termux.txt`. Wheel Android yang sudah jadi (misalnya `pydantic-core`) diambil dari indeks [Termux User Repository](https://termux-user-repository.github.io/pypi/), jadi tidak perlu toolchain Rust. SQLAlchemy dipasang dalam mode Python murni.
3. Mencoba membangun grammar tree-sitter (JavaScript, TypeScript, Go, Rust, Java). Ini meng-compile kode C di HP dan bisa makan waktu beberapa menit. Kalau gagal, analisis Python tetap jalan dan bahasa lain tetap dihitung, hanya tidak di-parse menjadi simbol.
4. Menjalankan server di `127.0.0.1:8765` dan membuka dashboard di browser Android lewat `termux-open-url`.

Tips Termux:

- Untuk menganalisis folder di memori HP, jalankan `termux-setup-storage` sekali, lalu pakai path seperti `/storage/emulated/0/Projects/aplikasiku`.
- Jalankan `termux-wake-lock` kalau Android menghentikan server saat Termux ada di latar belakang.
- Ganti port dengan `CA_PORT=9000 bash run_server.sh`.
- Yang lama hanya instalasi pertama. Setelah itu launcher langsung menyalakan server.

### Menjalankan manual

```bash
python -m venv .venv
# Windows: .venv\Scripts\python -m pip install -r requirements.txt
# Linux:   .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m code_archaeologist serve --host 127.0.0.1 --port 8765 --open
```

Buka **http://127.0.0.1:8765**, tempel path folder proyek lokal, lalu tekan **Analisis**. Kalau belum ada proyek, tersedia tombol untuk langsung menganalisis proyek demo.

### Bahasa dan tema

Pakai tombol **EN / ID** di bilah atas dan tombol bulan atau matahari untuk tema. Pilihan keduanya diingat. Bisa juga langsung lewat tautan: `http://127.0.0.1:8765/?lang=id&theme=dark`.

### Maksud "portabel"

| Item | Lokasi |
| --- | --- |
| Virtual environment | `.venv/` di dalam folder proyek (diabaikan git) |
| Database SQLite (proyek, hasil analisis, cache parse) | `data/archaeologist.db` |
| Pengaturan | `data/settings.json` |
| Folder data lain | variabel lingkungan `CODE_ARCHAEOLOGIST_DATA` atau `--data-dir` |
| Frontend | dilayani dari `code_archaeologist/web/`, tanpa CDN, jalan offline |

---

## Baris perintah

```bash
# Analisis proyek dan tulis semua format laporan
python -m code_archaeologist analyze /path/ke/proyek --out-dir ./reports

# Tanpa riwayat Git dan dengan ambang kode mati yang lebih ketat
python -m code_archaeologist analyze /path/ke/proyek --no-git --dead-code-threshold 0.7

# Hanya beberapa format
python -m code_archaeologist analyze /path/ke/proyek --out-dir ./reports --export json markdown html graph

# Pindai struktur cepat (tanpa parsing, tanpa database)
python -m code_archaeologist scan /path/ke/proyek --json

# Nyalakan dashboard
python -m code_archaeologist serve --host 127.0.0.1 --port 8765 --open
```

Setelah `pip install -e .`, perintah yang sama tersedia sebagai `archaeologist analyze|scan|serve`.

---

## REST API

API berjalan di port yang sama dengan dashboard. Dokumentasi interaktif: **http://127.0.0.1:8765/api/docs**.

| Metode | Endpoint | Fungsi |
| --- | --- | --- |
| `GET` | `/api/health` | Versi, folder data, `local_only: true`, `external_calls: "none"` |
| `GET` / `POST` | `/api/projects` | Daftar proyek / daftarkan folder proyek (path divalidasi) |
| `GET` / `DELETE` | `/api/projects/{id}` | Detail proyek / hapus catatan di database (file proyek tidak disentuh) |
| `GET` | `/api/projects/{id}/analyses` | Riwayat analisis (maksimal 20 per proyek) |
| `POST` | `/api/projects/{id}/analyze` | Mulai analisis di latar belakang |
| `GET` | `/api/jobs`, `/api/jobs/{job_id}` | Daftar job, status dan progres job |
| `POST` | `/api/jobs/{job_id}/cancel` | Minta pembatalan |
| `GET` | `/api/projects/{id}/analysis` | Hasil analisis terbaru |
| `GET` | `/api/projects/{id}/section/{name}` | Satu bagian: `summary`, `architecture`, `deadcode`, `complexity`, `dna`, `health`, `git`, `dependencies`, `documentation`, `warnings` |
| `GET` | `/api/projects/{id}/graph` | Data graf (`level=file atau symbol`, `max_nodes`, `cluster`, `only_cycles`) |
| `GET` | `/api/projects/{id}/file?path=...` | Isi file, simbol, import, dan relasi (dilindungi dari path traversal) |
| `GET` | `/api/projects/{id}/search?q=...` | Cari simbol dan file |
| `POST` | `/api/projects/{id}/impact` | Dampak perubahan untuk daftar file |
| `POST` | `/api/dna/compare` | Bandingkan dua hasil analisis |
| `GET` | `/api/projects/{id}/export?format=...` | `json`, `csv`, `symbols-csv`, `deadcode-csv`, `complexity-csv`, `markdown`, `html`, `docs-markdown`, `docs-html`, `architecture-markdown`, `graph` |
| `GET` / `PUT` / `POST .../reset` | `/api/settings` | Baca, validasi, dan simpan bawaan analisis |
| `GET` / `POST` | `/api/cache`, `/api/cache/clear` | Statistik cache parse, hapus cache |

---

## Mesin analisis

| Modul | Tugas |
| --- | --- |
| Pemindai struktur (`scanner.py`) | Menelusuri folder, mengklasifikasi file, pengecualian, deteksi file biner dan hasil generate, proteksi symlink, batas jumlah file dan byte |
| Parser (`parsers/`) | Python lewat `ast`; JavaScript, TypeScript, Go, Rust, dan Java lewat tree-sitter. File rusak tidak pernah menghentikan analisis |
| Dependensi (`analysis/dependencies.py`) | Import antar file, graf simbol dengan pewarisan dan pemanggilan, grup siklus, kedalaman, komponen yang saling terikat, dependensi eksternal |
| Kode mati (`analysis/deadcode.py`) | Menilai fungsi, method, kelas, variabel, import, dan modul yang tak terpakai, dengan pelindung untuk entry point, dekorator, framework, `__all__`, dan pencarian dinamis |
| Kompleksitas (`analysis/complexity.py`) | Kompleksitas siklomatik, sebaran, simbol teratas, indeks maintainability untuk Python, total per file |
| Arsitektur (`analysis/architecture.py`) | Menilai tujuh pola dari folder, nama, arah import, penanda framework, dan manifest. Selalu ditandai sebagai tebakan |
| DNA codebase (`analysis/dna.py`) | 37 fitur struktur di-hash menjadi `dna-<16 hex>`, dengan cosine similarity untuk perbandingan |
| Kesehatan (`analysis/health.py`) | Tujuh metrik berbobot beserta rumus dan detailnya, plus catatan jelas bahwa ini bukan standar industri |
| Dampak perubahan (`analysis/impact.py`) | Penelusuran terbalik lewat import, pewarisan, dan pemanggilan, dengan kedalaman, keyakinan, dan penjelasan |
| Riwayat Git (`analysis/git_history.py`) | Akses GitPython hanya baca, perubahan per commit, snapshot struktur yang dibatasi, penanda |
| Dokumentasi (`analysis/documentation.py`) | Dokumentasi proyek, modul, kelas, dan fungsi, catatan dependensi dan arsitektur, dalam Markdown dan HTML |

### Dashboard

Dashboard ditulis dengan HTML, CSS, dan JavaScript biasa, tanpa framework dan tanpa CDN, sehingga jalan offline dan aman di bawah Content Security Policy yang ketat (`script-src 'self'`). Renderer graf (`web/static/app.js`, kelas `GraphView`) dibuat sendiri di atas canvas. Semua grafik memakai satu palet warna yang sudah divalidasi untuk buta warna di kedua tema, dan setiap nilai di grafik juga bisa dibaca lewat tooltip, tampilan tabel, atau label langsung.

---

## Ekspor

| Format | Isi |
| --- | --- |
| `json` | Amplop lengkap: alat, versi, jenis ekspor, waktu, proyek, pengaturan, dan seluruh hasil |
| `csv`, `symbols-csv`, `deadcode-csv`, `complexity-csv` | File dan metrik, simbol, temuan kode mati, kompleksitas per file |
| `markdown` | Laporan analisis yang mudah dibaca |
| `html` | Laporan mandiri yang sudah diberi gaya (terang dan gelap, bisa dicetak) |
| `docs-markdown`, `docs-html` | Dokumentasi teknis otomatis |
| `architecture-markdown` | Dokumentasi arsitektur dengan catatan bahwa ini tebakan |
| `graph` | JSON graf dengan bentuk yang sama seperti `/api/projects/{id}/graph` |

---

## Struktur proyek

```text
code-archaeologist/
  code_archaeologist/
    __init__.py, __main__.py, cli.py, config.py, models.py
    scanner.py, exporters.py, logging_utils.py
    parsers/          base.py, python_parser.py, treesitter_parser.py
    analysis/         pipeline, dependencies, deadcode, complexity, architecture,
                      dna, health, impact, git_history, documentation, layers
    storage/db.py     SQLAlchemy + SQLite (proyek, hasil analisis, cache parse)
    api/              app.py (FastAPI), jobs.py (job latar belakang)
    web/
      index.html
      static/         app.js, i18n.js (English + Indonesia), boot.js, style.css, favicon.svg
      templates/      template dan gaya laporan HTML
  samples/demo_shop/  proyek contoh dengan temuan yang sudah diketahui
  tests/              rangkaian tes pytest
  docs/               tangkapan layar README
  requirements.txt                  dependensi runtime yang dipin
  requirements-termux.txt           dependensi untuk Termux
  requirements-termux-treesitter.txt  grammar opsional untuk Termux
  requirements-dev.txt              runtime + pytest dan httpx
  run_server.bat                    launcher Windows
  run_server.sh                     launcher Linux, macOS, dan Termux
  LICENSE, LICENSE.id.md
```

---

## Pengujian

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Hasil untuk 1.1.0 di Windows 10 dengan Python 3.13: **96 lulus, 4 dilewati**. Tes yang dilewati butuh symlink file atau pemblokiran baca berbasis chmod, yang ditolak Windows di mesin itu; tes tersebut jalan di platform yang mendukungnya.

---

## Keamanan dan privasi

- **Lokal dulu.** Server terikat ke `127.0.0.1`. Tidak ada koneksi keluar, telemetri, CDN, font, atau script eksternal.
- **Tanpa upload.** Tidak ada yang keluar dari perangkatmu. `/api/health` melaporkan `external_calls: "none"`.
- **Kode tidak dijalankan.** File yang dipindai hanya di-parse sebagai teks atau pohon sintaks, tidak pernah diimpor atau dijalankan.
- **Hanya baca.** Penganalisis tidak pernah menulis, mengganti nama, atau menghapus file proyek, dan Git hanya dibaca.
- **Proteksi path traversal.** Endpoint file menolak `..`, path absolut, dan path drive, serta me-resolve symlink agar tetap di dalam folder proyek. Pendaftaran proyek menolak root sistem berkas, folder home itu sendiri, dan folder sistem Windows.
- **Batas sumber daya.** Ukuran file, jumlah file, anggaran parse, node graf, snapshot Git, dan riwayat dibatasi.
- **Pengamanan browser.** CSP ketat, `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
- **Tanpa integrasi AI.** Endpoint health melaporkan `ai_integration: "not included"`.
- **Tanpa login.** Server hanya untuk loopback. Kalau kamu mengikatnya ke antarmuka lain, CLI menampilkan peringatan; lakukan itu hanya di jaringan tepercaya.

---

## Performa

- Cache parse berbasis hash konten di SQLite: file yang tidak berubah tidak di-parse ulang.
- Parsing paralel dengan parser per thread.
- Job latar belakang dengan progres yang selalu naik dan bisa dibatalkan.
- Tata letak graf Barnes-Hut di browser untuk graf di atas 180 node.

Diukur dengan versi 1.0.0 di mesin pengembangan (Windows 11, Python 3.13, Git dimatikan). Mesin analisis tidak berubah di 1.1.0.

| Beban | Waktu |
| --- | --- |
| `samples/demo_shop` (13 file, 339 LOC) | sekitar 22 sampai 25 ms |
| Repo sintetis 160 file, tanpa cache | 0,58 detik |
| Repo sintetis 160 file, semua dari cache | 0,14 sampai 0,18 detik |
| Repo sintetis 315 file, tanpa cache | 1,56 detik |

Angka ini hasil pengukuran fixture di satu mesin, bukan jaminan.

---

## Batasan

- **Deteksi arsitektur adalah tebakan.** Skornya heuristik antara 0 dan 1, bukan probabilitas.
- **Skor kesehatan bukan standar industri.** Skor ini memakai rumus alat ini sendiri dan bobot yang bisa diatur.
- **Temuan kode mati hanyalah kandidat.** Analisis statis tidak bisa melihat `getattr`, `eval`, dependency injection, registry framework, atau referensi yang dibuat saat runtime. Cek buktinya sebelum menghapus apa pun.
- **Import tak terpakai dan indeks maintainability hanya untuk Python.**
- **Bahasa selain Python, JavaScript, TypeScript, Go, Rust, dan Java hanya dihitung, tidak di-parse.**
- **Dampak perubahan bersifat statis** dan tidak memprediksi efek saat runtime.
- **Snapshot Git dibatasi** (12 commit secara bawaan, paling banyak 60).
- **Terjemahan Indonesia untuk teks analisis** mencakup catatan, alasan, dan penjelasan yang dihasilkan mesin saat ini. Nama identifier, path file, dan pesan error Python tetap seperti aslinya.
- **Termux** bergantung pada paket yang tersedia untuk perangkatmu. Kalau ada dependensi yang gagal dibangun, buka issue beserta output error-nya.
- **Satu pengguna, hanya loopback.** Tanpa autentikasi dan tanpa mode multi-pengguna.

---

## Kredit

<p align="center">
<b>Dibuat oleh ZetaGo-Aurum</b><br>
<i>di bawah brand ALEOCROPHIC</i>
</p>

Dibangun dengan [FastAPI](https://fastapi.tiangolo.com/) dan [Uvicorn](https://www.uvicorn.org/), [tree-sitter](https://tree-sitter.github.io/tree-sitter/), `ast` bawaan Python, [NetworkX](https://networkx.org/), [SQLAlchemy](https://www.sqlalchemy.org/) dengan SQLite, [Pydantic](https://docs.pydantic.dev/), [GitPython](https://gitpython.readthedocs.io/), [Jinja2](https://jinja.palletsprojects.com/), dan [Markdown](https://python-markdown.github.io/). Dashboard-nya memakai HTML, CSS, dan JavaScript biasa.

---

## Dukungan dan komunitas

Kalau Code Archaeologist membantumu, kamu bisa mendukung pengembangannya lewat Trakteer atau bergabung dengan komunitas:

<div align="center">
  <a href="https://trakteer.id/Aleocrophic/tip" target="_blank"><img src="https://img.shields.io/badge/Trakteer-Dukung%20developer-ff5e5b?style=for-the-badge" alt="Trakteer"></a>
  <a href="https://chat.whatsapp.com/KwTSsF7t5868ERksMPamyQ" target="_blank"><img src="https://img.shields.io/badge/WhatsApp-Gabung%20komunitas-25D366?style=for-the-badge" alt="Komunitas WhatsApp"></a>
</div>

---

## Lisensi

Dirilis dengan [Lisensi MIT](./LICENSE). Hak cipta (c) 2026 ZetaGo-Aurum (ALEOCROPHIC). Terjemahan bahasa Indonesia tersedia di [LICENSE.id.md](./LICENSE.id.md); teks bahasa Inggris adalah versi yang mengikat secara hukum.

<p align="center"><b>Kalau Code Archaeologist berguna untukmu, beri bintang di repositori ini.</b></p>
