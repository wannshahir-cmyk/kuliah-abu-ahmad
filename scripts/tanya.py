"""Susun pos saluran Telegram @tanyasyeikh menjadi senarai soal jawab.

Susunan di Telegram: satu pos audio (tajuk + 🎙 nama syeikh), kemudian satu pos
teks sebagai balasan: tajuk, "Soalan:", "Jawapan:", "Dijawab oleh", hashtag.
Jawapan panjang bersambung dalam pos teks berikutnya.

Modul ini tidak menggunakan rangkaian; lihat tanya_sync.py.
"""
import re
import unicodedata

SALURAN = "tanyasyeikh"

# Topik pada halaman senarai. Satu soal jawab boleh masuk lebih daripada satu topik.
# Dipadankan dengan hashtag (tepat) atau perkataan dalam tajuk.
TOPIK = [
    ("Bersuci", {"taharah", "wuduk", "khuf", "najis", "mandi_wajib", "mandi_junub"}, r"wuduk|junub|najis"),
    ("Solat dan masjid", {"solat", "solat_jemaah", "masjid", "azan", "jumaat", "saf", "qunut", "witir", "tarawih"},
     r"solat|masjid|azan|qunut|witir|jumaat"),
    ("Puasa dan hari raya", {"puasa", "puasaenam", "hariraya", "aidilfitri", "hilal", "rukyah"},
     r"puasa|hari raya|zulhijjah"),
    ("Haji, umrah dan korban", {"haji", "umrah", "hadyu", "korban", "aqiqah", "akikah", "penyembelihan"},
     r"haji|umrah|korban|a[qk]i[qk]ah|menyembelih"),
    ("Harta dan pekerjaan", {"hutang", "riba", "bank", "wakaf", "jualbeli", "pekerjaan", "pusaka"},
     r"hutang|harta|wakaf|bank|membeli|pembelian|perniagaan|majikan|rezeki"),
    ("Keluarga dan wanita", {"nikah", "kahwin", "jodoh", "rumahtangga"}, r"wanita|isteri|suami|jodoh|lamaran|saudar[ai]"),
    ("Ilmu dan al-Quran", {"menuntut_ilmu", "alquran", "mushaf", "ikhtilat"}, r"ilmu|al-quran|mushaf|pengajian|ulama"),
    ("Akidah dan manhaj", {"akidah", "manhaj", "salafi", "bidaah", "hizbi", "harbi"}, r"salafi|bidaah|mengundi|pemerintah"),
]
TOPIK_LAIN = "Adab dan kehidupan"

KAKI = re.compile(r"^(?:_{3,}$|#\w|Dijawab oleh\b|Transkrip\b.*\bterjemahan\b|Terjemahan\b.*\boleh\b|Sumber\s*:\s*https?://)", re.I)


# Salah taip dalam tajuk di Telegram.
BETUL = {"Penuntut Imu ": "Penuntut Ilmu "}


SUSULAN = re.compile(r"\(\s*Soalan Susulan\s*(\d*)\s*\)\s*[-–:]?\s*(.+)", re.I)


def bersih(s):
    return s.replace("\u200f", "").replace("\u200e", "").replace("\xa0", " ").replace("\ufe0f", "")


def kunci(t):
    """Tajuk untuk dibandingkan: huruf dan nombor sahaja."""
    return re.sub(r"\W+", " ", bersih(t).lower()).strip()


def kemas_tajuk(t):
    t = re.sub(r"\s+", " ", bersih(t)).strip().rstrip(".").strip()
    for salah, betul in BETUL.items():
        t = t.replace(salah, betul)
    return t


def tanpa_nombor(t):
    """"Tajuk 1" menjadi "tajuk"; None jika tajuk tidak berakhir dengan nombor."""
    return kunci(re.sub(r"\s+\d$", "", t)) if re.search(r"\s\d$", t) else None


def slug(s, n=80):
    s = unicodedata.normalize("NFKD", re.sub(r"['‘’`]", "", s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s if len(s) <= n else s[:n].rsplit("-", 1)[0]) or "soalan"


def pisah_kaki(teks):
    """Asingkan nota kaki (nama syeikh, penterjemah, sumber, hashtag) di hujung teks."""
    baris = bersih(teks).rstrip().split("\n")
    kaki = []
    while baris and (not baris[-1].strip() or KAKI.match(baris[-1].strip())):
        b = baris.pop().strip()
        if b:
            kaki.insert(0, b)
    return "\n".join(baris).strip(), kaki


def topik(tajuk, tags):
    # Soal jawab "Solat Jumaat Jika Bertepatan Dengan Hari Raya" memang sesuai dalam dua topik.
    r = [n for n, tg, kata in TOPIK if tg & set(tags) or re.search(rf"\b(?:{kata})\b", tajuk, re.I)]
    # #muamalat juga dipakai untuk hubungan sesama manusia, jadi ia hanya petunjuk terakhir.
    return r or (["Harta dan pekerjaan"] if "muamalat" in tags else [TOPIK_LAIN])


def susun(pos, lama=()):
    """pos: [{id, d, teks, audio(bool), balas, tempoh}] ikut turutan id.
    lama: senarai terdahulu; url dan audio yang sudah ada dikekalkan."""
    audio = {p["id"]: p for p in pos if p["audio"]}
    tajuk_audio = {i: kunci(p["teks"].split("\n")[0]) for i, p in audio.items()}
    hasil, ikut_audio, ikut_teks = [], {}, {}
    for p in pos:
        if p["audio"] or not p["teks"].strip():
            continue
        t = bersih(p["teks"])
        m = re.search(r"^\s*Soalan\s*:\s*(.*?)^\s*Jawapan\s*:\s*(.*)\Z", t, re.S | re.M)
        if m:
            tajuk = kemas_tajuk(t.strip().split("\n")[0])
            aid = p["balas"] if p["balas"] in audio else None
            if aid is None or tajuk_audio[aid] != kunci(tajuk):
                # Balasan tertinggal atau tersalah pos: cari audio terdekat sebelum ini dengan tajuk sama.
                sama = [i for i in audio if i < p["id"] and tajuk_audio[i] == kunci(tajuk) and i not in ikut_audio]
                aid = sama[-1] if sama else aid
            jawapan, kaki = pisah_kaki(m[2])
            q = {"id": p["id"], "t": tajuk, "d": p["d"], "soalan": m[1].strip(), "jawapan": jawapan, "kaki": kaki, "aid": aid}
            hasil.append(q)
            ikut_teks[p["id"]] = q
            if aid:
                ikut_audio[aid] = q
        elif p["balas"] in ikut_teks:             # tambahan kepada jawapan
            q = ikut_teks[p["balas"]]
            isi, kaki = pisah_kaki(t)
            q["jawapan"] += "\n\n" + isi
            q["kaki"] += [k for k in kaki if k not in q["kaki"]]
        elif p["balas"] in ikut_audio:            # sambungan jawapan panjang
            q = ikut_audio[p["balas"]]
            isi, kaki = pisah_kaki(t)
            q["jawapan"] += "\n\n" + isi
            q["kaki"] += kaki

    dulu = {x["id"]: x for x in lama}
    guna = {x["url"] for x in lama}
    siap = []
    asas_nombor = [tanpa_nombor(q["t"]) for q in hasil]
    for q in hasil:
        kaki = " \n".join(q.pop("kaki"))
        aid = q.pop("aid")
        tags = [x.lower() for x in re.findall(r"#(\w+)", kaki)]
        oleh = re.search(r"Dijawab oleh\s*:?\s*(.+)", kaki)
        m = re.search(r"🎙\s*(.+)", bersih(audio[aid]["teks"])) if aid else None
        penuh = re.sub(r"\s*-\s*(semoga .*?)\s*-?\.?\s*$", r", \1", oleh[1].strip()) if oleh else ""
        if m:
            syeikh = m[1].strip().rstrip(".")
        else:
            syeikh = re.sub(r"^Fadhilat al-Sy(?:ai|ei)kh\s*", "Syeikh ", re.split(r",| hafizahullah", penuh)[0])
        terj = re.search(r"^(Transkrip.*|Terjemahan.*)$", kaki, re.M)
        sumber = re.search(r"Sumber\s*:\s*(https://\S+)", kaki)
        x = dulu.get(q["id"], {})
        url = x.get("url")
        if not url:
            a = tanpa_nombor(q["t"])
            asas = url = slug(a if a and asas_nombor.count(a) > 1 else q["t"])
            n = 2
            while url in guna:
                url, n = f"{asas}-{n}", n + 1
            guna.add(url)
        e = {**q, "url": url, "syeikh": syeikh.replace("Syeikh 'Adnan", "Syeikh Adnan"), "oleh": penuh.strip().rstrip("."),
             "terjemahan": terj[1].strip().rstrip(".") if terj else "", "sumber": sumber[1] if sumber else "",
             "tags": tags, "topik": topik(q["t"], tags), "tg": f"https://t.me/{SALURAN}/{q['id']}"}
        if aid:
            e["aid"] = aid
            e["saat"] = audio[aid]["tempoh"]
            if x.get("aid") == aid and x.get("audio"):
                e["audio"] = x["audio"]
        siap.append({k: v for k, v in e.items() if v not in ("", None)})
    return siap


def pasang(senarai):
    """Kumpulkan soalan sama yang dijawab beberapa syeikh ("… 1", "… 2"), dan
    letakkan "(Soalan Susulan n) - …" di bawah soalan utamanya.
    Pulangkan [(tajuk, url, [soal jawab])] ikut turutan asal."""
    asas = [tanpa_nombor(x["t"]) for x in senarai]
    r, ikut, utama = [], {}, {}
    for x, a in zip(senarai, asas):
        m = SUSULAN.match(x["t"])
        if m and kunci(m[2]) in utama:
            utama[kunci(m[2])][2].append(x)
            continue
        if a and asas.count(a) > 1:
            if a in ikut:
                ikut[a][2].append(x)
                continue
            g = (kemas_tajuk(re.sub(r"\s+\d$", "", x["t"])), x["url"], [x])
            ikut[a] = g
        else:
            g = (x["t"], x["url"], [x])
        utama[kunci(g[0])] = g
        r.append(g)
    return r
