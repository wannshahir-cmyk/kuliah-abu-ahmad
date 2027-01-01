#!/usr/bin/env python3
"""Jana halaman dan maklumat untuk enjin carian (Google, Bing).

Dijalankan oleh pages.yml sebelum laman diterbitkan, selepas carian.py:

    python3 scripts/seo.py site

  * site/kuliah/<url>/index.html: satu halaman bagi setiap siri kuliah, supaya
    tajuk kuliah boleh dijumpai di Google (laman utama dilukis oleh JavaScript);
  * pautan dan senarai buku dimasukkan terus ke dalam HTML laman utama;
  * canonical, og:url, gambar kongsi dan data berstruktur untuk setiap buku;
  * kotak "Suka naskhah cetak?" (Shopee atau WhatsApp) pada setiap halaman buku;
  * site/kuliah/<siri>/<id>/index.html: satu halaman bagi setiap kuliah yang ada
    isi kandungan (data/isi.json, disalin dari Telegram oleh isi_sync.py);
  * site/tanya-syeikh/: soal jawab daripada data/tanya.json (lihat tanya_laman.py);
  * site/sitemap.xml;
  * skrip kiraan pelawat (site/kira.js) pada semua halaman.

Hasilnya tidak disimpan dalam repo. Selamat dijalankan berulang kali.
"""
import json
import re
import sys
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote

import tanya_laman

ASAS = "https://kuliahabuahmad.halaqah.space/"
NAMA = "Kuliah Abu Ahmad"
HARI = ["Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad"]
BULAN = ["Januari", "Februari", "Mac", "April", "Mei", "Jun", "Julai", "Ogos",
         "September", "Oktober", "November", "Disember"]
MULA, TAMAT = "<!-- seo -->", "<!-- /seo -->"
KIRA = '<script defer src="/kira.js"></script>'
BELI, BELI_TAMAT = "<!-- beli -->", "<!-- /beli -->"
WA_KEDAI = "60194790952"        # sama seperti WA_KEDAI dalam index.html
GAYA_BELI = """<style>
.beli{display:flex;flex-wrap:wrap;align-items:center;gap:12px 18px;font:.9375rem/1.5 Montserrat,sans-serif;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:20px 0}
.beli div{flex:1 1 15em}.beli b{display:block;font-size:1.0625rem}.beli span{color:var(--mut)}
.beli a{display:inline-flex;align-items:center;justify-content:center;min-height:46px;padding:6px 20px;border-radius:999px;background:var(--deep);color:#fff;font-weight:600;text-decoration:none}
.beli.akhir{margin:48px 0 0}
@media(max-width:520px){.beli a{flex:1 1 100%}}
</style>"""
ORANG = {"@type": "Person", "@id": ASAS + "#abu-ahmad", "name": "Abu Ahmad Wan Shahir bin Wan Perwira"}


def baca(p):
    return json.loads(p.read_text(encoding="utf-8"))


def ld(*graf):
    s = json.dumps({"@context": "https://schema.org", "@graph": list(graf)},
                   ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{s}</script>'


def remah(nama, url):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": NAMA, "item": ASAS},
        {"@type": "ListItem", "position": 2, "name": nama, "item": url}]}


def buang_kosong(d):
    return {k: v for k, v in d.items() if v}


def ringkas(s, n=300):
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"


def tarikh(s):
    d = date.fromisoformat(s)
    return f"{HARI[d.weekday()]}, {d.day} {BULAN[d.month - 1]} {d.year}"


# --- Label dan kumpulan: ikut cara yang sama seperti laman utama (index.html) ---

def bab(x):
    t = " & ".join(filter(None, [x.get("hal"), x.get("bab")]))
    t = re.sub(r"\(\s*kuliah\s*\d+\s*\)", " ", t, flags=re.I)
    r = []
    for b in re.split(r"\s*(?:,|&|\+|/|\bdan\b)\s*(?=bab\b)", t, flags=re.I):
        b = re.sub(r"\s+", " ", b).strip()
        if re.match(r"bab\b", b, re.I) and b.lower() not in [y.lower() for y in r]:
            r.append(b)
    return r


def hadis(x):
    r = set()

    def tambah(a, b):
        a, b = int(a), int(b or 0)
        r.update(range(a, (b if a < b < a + 20 else a) + 1))
    for t in x.get("tags") or []:
        m = re.match(r"hadis_(\d+)(?:_(\d+))?_", t + "_")
        if m:
            tambah(*m.groups())
    for m in re.finditer(r"hadis\s*(?:no\.?\s*)?(\d+)(?:\s*[-–]\s*(\d+))?",
                         f"{x.get('hal') or ''} {x.get('bab') or ''}", re.I):
        tambah(*m.groups())
    return sorted(r)


def kitab(x):
    if re.match(r"kitab\b", x.get("bab") or "", re.I):
        return x["bab"].strip()
    for t in x.get("tags") or []:
        if t.startswith("kitab_"):
            return "Kitab " + " ".join(w.capitalize() for w in t[6:].split("_"))
    return ""


def bahagian(s, x):
    hay = " ".join(x.get(k) or "" for k in ("tajuk", "bab", "bidang")).lower()
    bh = s.get("bahagian") or []
    for b in bh:
        if any(k.lower() in hay for k in b.get("kata") or []):
            return b["n"]
    for b in bh:
        if set(b.get("tags") or []) & set(x.get("tags") or []):
            return b["n"]
    return ""


def tajuk_kuliah(x):
    return re.sub(r"^rakaman kuliah\s*:\s*", "", x.get("tajuk") or "", flags=re.I) or "Rakaman kuliah"


def label(s, x):
    if s.get("kumpul") == "bab":
        m = re.search(r"\(\s*kuliah\s*(\d+)\s*\)", x.get("hal") or "", re.I)
        return f"Kuliah {m[1]}" if m else x.get("hal") or tajuk_kuliah(x)
    if s.get("kumpul") == "hadis":
        h = hadis(x)
        n = f"Hadis {h[0]}" + (f"–{h[-1]}" if len(h) > 1 else "") if h else ""
        return " · ".join(filter(None, [n, x.get("hal")])) or tajuk_kuliah(x)
    return x.get("hal") or tajuk_kuliah(x)


def kumpulan(s, it):
    g, lain = {}, []
    for x in it:
        if s.get("kumpul") == "bab":
            ks = bab(x)
        elif s.get("kumpul") == "hadis":
            ks = [kitab(x)]
        else:
            ks = [bahagian(s, x)]
        ks = [k for k in ks if k]
        if not ks:
            lain.append(x)
        for k in ks:
            g.setdefault(k.lower(), (k, []))[1].append(x)
    r = list(g.values())
    if lain:
        r.append(("Lain-lain" if r else "Senarai kuliah", lain))
    return r


# --- Isi kandungan ---
MASA = re.compile(r"\(\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*\)")


def saat(a, b, c):
    return int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b)


def arab(l):
    return len(re.findall(r"[\u0600-\u06FF]", l)) > len(re.findall(r"[A-Za-z]", l))


def isi_html(t):
    """Teks isi kandungan -> HTML. Baris Arab (matan hadis) dipapar kanan ke kiri;
    (04:41) menjadi butang yang melompat ke minit itu."""
    def butang(m):
        a, b, c = m.groups()
        n = f"{a}:{b}" + (f":{c}" if c else "")
        return f'<button class="ts" data-ts="{saat(a, b, c)}" aria-label="Dengar dari {n}">▶ {n}</button>'
    blok, cur = [], None
    for l in t.splitlines():
        l = l.strip()
        if not l:
            cur = None
            continue
        ar = arab(l)
        if not cur or cur[0] != ar:
            cur = (ar, [])
            blok.append(cur)
        cur[1].append(l)
    out = []
    for ar, ls in blok:
        if ar:
            out.append('<p class="ar" dir="rtl" lang="ar">'
                       + "<br>".join(re.sub(r"([\u060C\u061B\u061F])", r'<span class="pk">\1</span>', escape(l)) for l in ls) + "</p>")
        else:
            out.append("<p>" + MASA.sub(butang, "<br>".join(escape(l) for l in ls)) + "</p>")
    return "\n".join(out)


def isi_teks(t):
    """Teks biasa tanpa masa, untuk meta description."""
    t = "\n".join(l for l in t.splitlines() if not arab(l))
    return re.sub(r"\s+", " ", MASA.sub("", t)).strip()


def url_kuliah(s, x):
    return f"{url_siri(s)}{x['id']}/"


def halaman_kuliah(s, x, isi, jiran, templat):
    url = ASAS + url_kuliah(s, x)
    lb = label(s, x)
    h1 = lb
    if x.get("bab") and x["bab"] not in h1:
        h1 += f" · {x['bab']}"
    tajuk = f"{h1} · {s['n']} · {NAMA}"
    desc = ringkas(isi_teks(isi), 155)
    au, tg = x.get("audio") or "", x.get("tg") or ""
    meta = [("Tarikh", tarikh(x["d"])), ("Tempat", x.get("tempat")),
            ("Kitab", " · ".join(filter(None, [tajuk_kuliah(x), x.get("pengarang")]))),
            ("Tempoh", f"{x['minit']} minit" if x.get("minit") else "")]
    data = ld({"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": NAMA, "item": ASAS},
        {"@type": "ListItem", "position": 2, "name": s["n"], "item": ASAS + url_siri(s)},
        {"@type": "ListItem", "position": 3, "name": h1, "item": url}]},
        buang_kosong({"@type": "AudioObject", "@id": url, "url": url, "name": h1, "description": ringkas(isi_teks(isi), 500),
                      "contentUrl": au if au.startswith("https://") else None, "encodingFormat": "audio/mpeg",
                      "dateCreated": x["d"], "duration": f"PT{x['minit']}M" if x.get("minit") else None,
                      "inLanguage": "ms", "creator": {"@id": ORANG["@id"]}, "isPartOf": {"@id": ASAS + url_siri(s)}}),
        ORANG)
    nilai = {
        "TITLE": escape(tajuk), "DESC": escape(desc), "URL": url, "LD": data, "H1": escape(h1),
        "SIRI": escape(s["n"]),
        "META": "".join(f"<dt>{k}</dt><dd>{escape(v)}</dd>" for k, v in meta if v),
        "AUDIO": (f'<div class="dengar"><audio controls preload="none" src="{escape(au)}"></audio></div>'
                  if au.startswith("https://") else ""),
        "ISI": isi_html(isi),
        "TEKAN": '<p class="m">Tekan masa untuk mendengar dari bahagian itu.</p>\n' if MASA.search(isi) else "",
        "TG": f'<p><a href="{escape(tg)}">Buka di Telegram</a></p>' if tg.startswith("https://") else "",
        "LAIN": "".join(f'<li><a href="../{y["id"]}/">{escape(label(s, y))}</a></li>' for y in jiran),
    }
    return re.sub(r"\{([A-Z0-9]+)\}", lambda m: nilai[m[1]], templat)


# --- Halaman ---

def url_siri(s):
    return f"kuliah/{s.get('url') or s['k']}/"


def halaman_siri(s, it, siri, templat, isi=None):
    isi = isi or {}
    url, n = ASAS + url_siri(s), s["n"]
    di = s.get("tempat") or ""
    nama = n if re.match(r"(kuliah|tafsir|tadabbur)\b", n, re.I) else f"Kuliah {n}"
    tajuk = f"{nama}, {di.split(',')[0]} · {NAMA}" if di else f"{nama} · {NAMA}"
    desc = ringkas(f"Dengar {len(it)} rakaman {nama[0].lower() + nama[1:]} bersama Abu Ahmad"
                   + (f" di {di}, Perlis" if di else "") + f". {s.get('by') or ''}".rstrip(". ") + ".")
    isi, siap, bil = [], set(), kumpulan(s, it)
    for nm, xs in bil:
        isi.append(f"<h2>{escape(nm)}</h2>\n<ol>")
        for x in xs:
            i = "" if x["id"] in siap else f' id="k{x["id"]}"'
            siap.add(x["id"])
            minit = f" · {x['minit']} minit" if x.get("minit") else ""
            au, tg = x.get("audio") or "", x.get("tg") or ""
            isi.append(
                f'<li{i}><h3>' + (f'<a href="{x["id"]}/">{escape(label(s, x))}</a>' if str(x["id"]) in isi
                                  else escape(label(s, x))) + f'</h3><p class="m">{tarikh(x["d"])}{minit}</p>'
                + (f'<audio controls preload="none" src="{escape(au)}"></audio>' if au.startswith("https://") else "")
                + (f'<p class="m"><a href="{x["id"]}/">Isi kandungan ›</a></p>' if str(x["id"]) in isi else "")
                + (f'<p class="m"><a href="{escape(tg)}">Buka di Telegram</a></p>' if tg.startswith("https://") else "")
                + "</li>")
        isi.append("</ol>")
    data = ld(remah(n, url), {
        "@type": "CollectionPage", "@id": url, "url": url, "name": nama, "description": desc,
        "inLanguage": "ms", "isPartOf": {"@id": ASAS + "#laman"},
        "mainEntity": {"@type": "ItemList", "numberOfItems": len(it), "itemListElement": [
            {"@type": "ListItem", "position": i, "item": buang_kosong({
                "@type": "AudioObject", "name": f"{tajuk_kuliah(x)}: {label(s, x)}" if label(s, x) != tajuk_kuliah(x) else tajuk_kuliah(x),
                "contentUrl": x.get("audio"), "encodingFormat": "audio/mpeg", "dateCreated": x["d"],
                "duration": f"PT{x['minit']}M" if x.get("minit") else None,
                "inLanguage": "ms", "creator": {"@id": ORANG["@id"]}})}
            for i, x in enumerate(it, 1)]}}, ORANG)
    nilai = {
        "TITLE": escape(tajuk), "DESC": escape(desc), "URL": url, "LD": data, "H1": escape(nama),
        "AR": f'<div class="ar" lang="ar">{escape(s["ar"])}</div>' if s.get("ar") else "",
        "BY": escape(s.get("by") or ""),
        "JADUAL": escape(" · ".join(filter(None, [s.get("hari"), di, s.get("jadual")]))),
        "BIL": str(len(it)), "ISI": "\n".join(isi),
        "LAIN": "".join(f'<li><a href="../../{url_siri(y)}">{escape(y["n"])}</a></li>' for y in siri if y is not s),
    }
    return re.sub(r"\{([A-Z0-9]+)\}", lambda m: nilai[m[1]], templat)


def ganti_seo(html, blok):
    """Masukkan blok sebelum </head>, menggantikan blok lama jika ada."""
    html = re.sub(re.escape(MULA) + r".*?" + re.escape(TAMAT) + r"\n?", "", html, flags=re.S)
    return html.replace("</head>", f"{MULA}\n{blok}\n{TAMAT}\n</head>", 1)


def kotak_beli(b, akhir=False):
    """Peraturan stok sama seperti laman utama: ada pautan Shopee = ada stok."""
    shopee = b.get("shopee") or ""
    if shopee.startswith("https://shopee.com.my/") and b.get("stok") is not False:
        nota, url, butang = "Beli buku ini dan dihantar ke rumah anda.", shopee, "Beli di Shopee ↗"
    else:
        teks = f'Assalamu\'alaikum, saya berminat dengan naskhah cetak buku "{b["t"]}". Boleh saya tempah?'
        nota, butang = "Tiada stok buat masa ini. Tanya kami jika mahu tempah.", "Tanya di WhatsApp ↗"
        url = f"https://wa.me/{WA_KEDAI}?text={quote(teks)}"
    kelas, tajuk = ("beli akhir", "Sudah habis membaca? Dapatkan naskhah cetak") if akhir else ("beli", "Suka naskhah cetak?")
    return (f'{BELI}<aside class="{kelas}" aria-label="Naskhah cetak"><div><b>{tajuk}</b><span>{nota}</span></div>'
            f'<a href="{escape(url)}" target="_blank" rel="noopener">{butang}</a></aside>{BELI_TAMAT}')


def letak_beli(b, html):
    """Satu kotak sebelum isi kandungan dan satu lagi di hujung buku."""
    html = re.sub(re.escape(BELI) + r".*?" + re.escape(BELI_TAMAT), "", html, flags=re.S)
    html = re.sub(r'<p class="notice">.*?</p>', lambda m: m[0] + kotak_beli(b), html, count=1, flags=re.S)
    i = html.rindex("</main>")
    return html[:i] + kotak_beli(b, True) + html[i:]


def halaman_buku(b, html):
    url = ASAS + b["baca"]
    gambar = url + "kulit.jpg"
    html = html.replace('<meta property="og:image" content="kulit.jpg">',
                        f'<meta property="og:image" content="{gambar}">')
    penulis = [{"@type": "Person", "name": p.strip()} for p in (b.get("pengarang") or "").split(" & ") if p.strip()]
    th = re.search(r"\b(?:19|20)\d\d\b", b.get("tahun") or "")
    buku = buang_kosong({
        "@type": "Book", "@id": url, "url": url, "name": b["t"], "alternateName": b.get("asal"),
        "description": b.get("sinopsis"), "image": gambar, "inLanguage": "ms", "isbn": b.get("isbn"),
        "author": penulis, "translator": ORANG, "datePublished": th and th[0],
        "publisher": {"@type": "Organization", "name": "Maktabah Ahmad Publisher"},
        "isAccessibleForFree": True})
    return ganti_seo(letak_beli(b, html), "\n".join([
        f'<link rel="canonical" href="{url}">', f'<meta property="og:url" content="{url}">',
        '<meta property="og:type" content="book">', f'<meta property="og:site_name" content="{NAMA}">',
        '<meta property="og:locale" content="ms_MY">', '<meta name="twitter:card" content="summary">',
        ld(remah(b["t"], url), buku), GAYA_BELI]))


def isi_bekas(html, buka, isi):
    """Ganti isi <div id=...> laman utama; JavaScript akan melukis semula kemudian."""
    corak = re.escape(buka) + r"(?:<!-- statik -->.*?<!-- /statik -->|.*?)</div>"
    baru, n = re.subn(corak, lambda _: f"{buka}<!-- statik -->{isi}<!-- /statik --></div>", html, count=1, flags=re.S)
    if n != 1:
        raise SystemExit(f"seo: {buka} tidak dijumpai dalam index.html")
    return baru


def letak_tanya(html, bahagian):
    """Bahagian Tanya Syeikh dan pautannya pada menu laman utama."""
    menu = '<!-- menu-tanya --><a href="#tanya">Tanya</a><!-- /menu-tanya -->' if bahagian else ""
    html = re.sub(r"<!-- menu-tanya -->(?:.*?<!-- /menu-tanya -->)?", lambda _: menu or "<!-- menu-tanya -->", html, count=1)
    isi = f"<!-- tanya -->{bahagian}<!-- /tanya -->" if bahagian else "<!-- tanya -->"
    return re.sub(r"<!-- tanya -->(?:.*?<!-- /tanya -->)?", lambda _: isi, html, count=1, flags=re.S)


def letak_kira(akar):
    """Pautkan kira.js pada setiap halaman, termasuk yang baru dijana."""
    n = 0
    for f in sorted(akar.rglob("*.html")):
        t = f.read_text(encoding="utf-8")
        if KIRA not in t and "</body>" in t:
            kepala, ekor = t.rsplit("</body>", 1)
            f.write_text(f"{kepala}{KIRA}\n</body>{ekor}", encoding="utf-8")
        n += KIRA in t or "</body>" in t
    return n


def main(akar):
    akar = Path(akar)
    siri, buku = baca(akar / "data/siri.json"), baca(akar / "data/buku.json")
    kuliah = sorted((x for x in baca(akar / "data/kuliah.json") if x.get("id") and x.get("d")),
                    key=lambda x: (x["d"], x["id"]))
    templat = (Path(__file__).parent / "siri_template.html").read_text(encoding="utf-8")
    templat_k = (Path(__file__).parent / "kuliah_template.html").read_text(encoding="utf-8")
    f_isi = akar / "data/isi.json"
    isi = baca(f_isi) if f_isi.exists() else {}
    isi = {k: v for k, v in isi.items() if isinstance(v, str) and v.strip()} if isinstance(isi, dict) else {}
    ikut = {s["k"]: [x for x in kuliah if x.get("s") == s["k"]] for s in siri}
    siri = [s for s in siri if ikut[s["k"]]]
    buku = [b for b in buku if b.get("st") == "terbit" and re.fullmatch(r"buku/[\w-]+/", b.get("baca") or "")
            and (akar / b["baca"] / "index.html").exists()]

    tulis, alamat_k = {}, []
    for s in siri:
        tulis[akar / url_siri(s) / "index.html"] = halaman_siri(s, ikut[s["k"]], siri, templat, isi)
        it = ikut[s["k"]]
        for i, x in enumerate(it):
            if str(x["id"]) in isi:
                jiran = [y for y in it[max(0, i - 3):i + 4] if y is not x]
                tulis[akar / url_kuliah(s, x) / "index.html"] = halaman_kuliah(s, x, isi[str(x["id"])], jiran, templat_k)
                alamat_k.append(url_kuliah(s, x))
    for b in buku:
        f = akar / b["baca"] / "index.html"
        tulis[f] = halaman_buku(b, f.read_text(encoding="utf-8"))

    utama = (akar / "index.html").read_text(encoding="utf-8")
    utama = isi_bekas(utama, '<div id="series">', "".join(
        f'<section class="ser"><h3><a href="{url_siri(s)}">{escape(s["n"])}</a></h3>'
        f'<p class="by">{escape(s.get("by") or "")} · {len(ikut[s["k"]])} kuliah</p></section>' for s in siri))
    utama = isi_bekas(utama, '<div class="books" id="books">', "".join(
        f'<a class="bk" href="{b["baca"]}"><span class="tt">{escape(b["t"])}</span>'
        f'<span class="st">{escape(b.get("pengarang") or "")}</span></a>' for b in buku))
    try:
        halaman_tanya, alamat_tanya, bahagian_tanya = tanya_laman.bina(akar, sys.modules[__name__])
    except Exception as e:  # noqa: BLE001  (masalah di sini tidak patut menahan halaman lain)
        print(f"::warning::tanya: halaman tidak dijana ({type(e).__name__}: {e})")
        halaman_tanya, alamat_tanya, bahagian_tanya = {}, [], ""
    tulis.update(halaman_tanya)
    tulis[akar / "index.html"] = letak_tanya(utama, bahagian_tanya)

    alamat = [""] + [url_siri(s) for s in siri] + alamat_k + [b["baca"] for b in buku] + alamat_tanya
    # senarai id kuliah yang ada isi kandungan: laman utama tunjuk tanda "Lihat isi kandungan"
    tulis[akar / "data/isi-id.json"] = json.dumps(sorted(int(i) for i in isi if i.isdigit())) + "\n"
    tulis[akar / "sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{ASAS}{escape(u)}</loc></url>\n" for u in alamat) + "</urlset>\n")

    for f, t in tulis.items():       # tulis di akhir: jika ada ralat, laman asal tidak terjejas
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(t, encoding="utf-8")
    print(f"kira: skrip kiraan pada {letak_kira(akar)} halaman")
    print(f"seo: {len(siri)} siri, {len(alamat_k)} halaman kuliah, {len(buku)} buku, {len(halaman_tanya)} halaman soal jawab, {len(alamat)} alamat dalam sitemap")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "site")
