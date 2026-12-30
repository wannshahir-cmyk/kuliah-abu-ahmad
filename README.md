# Kuliah Abu Ahmad

Laman web arkib rakaman kuliah Abu Ahmad: https://kuliahabuahmad.halaqah.space

## Cara ia berfungsi

1. Ustaz muat naik rakaman ke saluran Telegram [@kuliahabuahmad](https://t.me/kuliahabuahmad) seperti biasa.
2. Setiap 2 jam, GitHub Actions menjalankan `scripts/sync.py`:
   - mencari post audio baharu di saluran,
   - memampatkan audio kepada MP3 mono 64 kbps (sekitar 20 MB untuk 45 minit),
   - memuat naik ke Archive.org (item `kuliahabuahmad-<nombor post>`),
   - membaca kapsyen (🎙 📎 📕 🖋 📍 🗓 dan hashtag) dan menambah kuliah ke `site/data/kuliah.json`.
3. GitHub Pages memaparkan folder `site/` (aliran kerja `pages.yml`) dan dikemas kini sendiri selepas setiap larian.

## Fail yang boleh diubah

| Fail | Isi |
|---|---|
| `site/data/siri.json` | Senarai siri/kitab. Kuliah dipadankan ke siri ikut `tags` (hashtag) atau `kata` (perkataan dalam kapsyen). |
| `site/data/kuliah.json` | Senarai kuliah (dikemas kini oleh skrip). Boleh tambah `ringkasan` (teks) dan `nota` (pautan PDF) secara manual. |
| `site/index.html` | Rupa laman, jadual mingguan, biodata. |
| `site/kedai/index.html` | Kedai buku (pratonton, belum dibuka). Harga ikut `harga` dalam `site/data/buku.json`; stok ikut pautan `shopee`, atau `stok` (true/false) jika ditetapkan. |

## Lipatan tajuk dalam buku

`site/buku/lipat.js` dan `lipat.css` menjadikan setiap tajuk dalam halaman buku boleh dibuka dan ditutup. Kedua-duanya dikongsi oleh semua buku; teks penuh kekal dalam HTML setiap buku.

## Enjin carian (SEO)

`scripts/seo.py` dijalankan oleh `pages.yml` setiap kali laman diterbitkan. Ia menjana satu halaman bagi setiap siri (`/kuliah/<url>/`, medan `url` dalam `siri.json`; jangan ubah selepas terbit), data berstruktur buku dan `sitemap.xml`. Fail yang dijana tidak disimpan dalam repo.

## Kiraan pelawat (GoatCounter)

`site/kira.js` mengira halaman yang dibuka, kuliah yang dibuka dan didengar, serta klik Shopee, WhatsApp dan Telegram. Nama akaun GoatCounter ada pada `KOD` di dalam fail itu; jika kosong, tiada apa dikira. `scripts/seo.py` memautkannya pada semua halaman semasa laman diterbitkan.

Untuk tidak mengira lawatan sendiri, buka `https://kuliahabuahmad.halaqah.space/#toggle-goatcounter` sekali pada setiap pelayar.

## Rahsia GitHub Actions

`TG_API_ID`, `TG_API_HASH`, `TG_SESSION` (jana dengan `python scripts/login.py`), `IA_ACCESS`, `IA_SECRET` (dari https://archive.org/account/s3.php).

## Larian manual

Tab **Actions** › **Salin kuliah dari Telegram** › **Run workflow**.
