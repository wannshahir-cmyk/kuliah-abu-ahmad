"""Halaman soal jawab Tanya Syeikh daripada site/data/tanya.json.

Digunakan oleh seo.py: /tanya-syeikh/ (senarai, carian dan topik), satu halaman
bagi setiap soalan, dan bahagian Tanya Syeikh pada laman utama.
"""
import re
from datetime import date
from html import escape
from pathlib import Path

import tanya

AKAR = "tanya-syeikh/"
BULAN = ["Januari", "Februari", "Mac", "April", "Mei", "Jun", "Julai", "Ogos",
         "September", "Oktober", "November", "Disember"]
ARAB = r"\u0600-\u06ff\ufd3e\ufd3f"
HURUF = re.compile(r"[\u0620-\u064a]")


def tarikh(s):
    d = date.fromisoformat(s)
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def tempoh(n):
    m, s = divmod(int(n or 0), 60)
    return " ".join(filter(None, [f"{m} minit" if m else "", f"{s} saat" if s else ""]))


def ringkas(s, n=155):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"


def tanda(s):
    """Tanda baca guna fon lain: fon Hafs melukis ، sebagai bulatan."""
    return re.sub(r"([^\u0610-\u061a\u0620-\u065f\u0670-\u06ed\s]+)", r'<span class="pk">\1</span>', s)


def arab_dalam(s):
    """Perkataan Arab di tengah ayat Melayu."""
    def ganti(m):
        return f'<span class="ari" lang="ar" dir="rtl">{tanda(m[0])}</span>' if HURUF.search(m[0]) else m[0]
    return re.sub(rf"[{ARAB}](?:[{ARAB}\s]*[{ARAB}])?", ganti, s)


def perenggan(teks):
    r, lepas_arab = [], False
    for x in re.split(r"\n\s*\n", teks):
        x = x.strip()
        if not x:
            continue
        huruf = len(re.findall(r"[^\W\d_]", x)) or 1
        if len(HURUF.findall(x)) > huruf * 0.6:
            r.append(f'<p class="ar" lang="ar" dir="rtl">{tanda(escape(x, quote=False))}</p>')
            lepas_arab = True
            continue
        kelas = ' class="tr"' if lepas_arab and x[0] in "“\"'‘(﴿" and len(x) < 600 else ""
        r.append(f"<p{kelas}>" + arab_dalam(escape(x, quote=False)).replace("\n", "<br>") + "</p>")
        lepas_arab = False
    return "\n".join(r)


def pemain(x, tajuk):
    if not x.get("audio", "").startswith("https://"):
        return ""
    return (f'<div class="dgr"><b>{escape(tajuk)}</b><small>Rakaman asal dalam bahasa Arab, {tempoh(x["saat"])}</small>'
            f'<audio controls preload="none" src="{escape(x["audio"])}"></audio></div>')


def kredit(x):
    r = [f"Dijawab oleh {x.get('oleh') or x['syeikh']}.", (x.get("terjemahan") or "Terjemahan oleh Wan Shahir bin Wan Perwira") + "."]
    h = "".join(f"<p>{escape(t)}</p>" for t in r)
    pautan = [f'<a href="{escape(x["tg"])}">Buka di Telegram</a>']
    if x.get("sumber"):
        pautan.insert(0, f'<a href="{escape(x["sumber"])}">Sumber asal</a>')
    return f'<div class="kr">{h}<p>{" · ".join(pautan)}</p></div>'


def kunci_topik(n):
    return tanya.slug(n)


def nama_syeikh(xs):
    return " dan ".join(dict.fromkeys(x["syeikh"] for x in xs))


def berkaitan(g, semua, n=4):
    def ciri(k):
        henti = {"hukum", "yang", "dan", "di", "dengan", "dalam", "untuk", "bagi", "orang", "tidak", "syeikh"}
        return ({t for x in k[2] for t in x.get("tags", []) if not t.startswith("syeikh_") and t not in ("fiqh", "hukum")},
                {t for x in k[2] for t in x["topik"]}, set(tanya.kunci(k[0]).split()) - henti)
    a = ciri(g)
    markah = []
    for k in semua:
        if k is not g:
            b = ciri(k)
            m = 2 * len(a[0] & b[0]) + len(a[1] & b[1]) + 1.5 * len(a[2] & b[2])
            if m:
                markah.append((m, k[2][0]["id"], k))
    markah.sort(key=lambda t: (-t[0], -t[1]))
    return [k for _, _, k in markah[:n]]


def isi_templat(templat, nilai):
    return re.sub(r"\{([A-Z0-9]+)\}", lambda m: nilai[m[1]], templat)


def halaman(g, semua, templat, seo):
    tajuk, alamat, xs = g
    url = seo.ASAS + AKAR + alamat + "/"
    susulan = [x for x in xs[1:] if tanya.SUSULAN.match(x["t"])]
    jawab = [x for x in xs if x not in susulan]
    satu = len(jawab) == 1
    isi = []
    if satu:
        isi.append(pemain(xs[0], "Dengar jawapan syeikh"))
    isi.append(f'<h2>Soalan</h2>\n<div class="soal">{perenggan(xs[0]["soalan"])}</div>')
    for x in jawab:
        if satu:
            isi.append("<h2>Jawapan</h2>")
        else:
            isi.append(f'<h2 class="jj">Jawapan {escape(x["syeikh"])}</h2>' + pemain(x, "Dengar jawapan ini"))
        isi.append(f'<div class="jw">{perenggan(x["jawapan"])}</div>' + kredit(x))
    for x in susulan:
        n = tanya.SUSULAN.match(x["t"])[1]
        isi.append(f'<h2 class="jj">Soalan susulan {n}</h2>\n<div class="soal">{perenggan(x["soalan"])}</div>'
                   + pemain(x, "Dengar jawapan ini")
                   + f'<h2>Jawapan</h2><div class="jw">{perenggan(x["jawapan"])}</div>' + kredit(x))
    topik = list(dict.fromkeys(t for x in xs for t in x["topik"]))
    isi.append('<div class="tp">' + "".join(f'<a href="../#{kunci_topik(t)}">{escape(t)}</a>' for t in topik) + "</div>")
    lain = berkaitan(g, semua)
    if lain:
        isi.append('<h2>Soalan berkaitan</h2><ul class="lain">'
                   + "".join(f'<li><a href="../{k[1]}/">{escape(k[0])}</a></li>' for k in lain) + "</ul>")
    desc = ringkas(f"Jawapan {nama_syeikh(xs)}: {xs[0]['jawapan']}")
    artikel = {"@type": "Article", "@id": url, "url": url, "headline": ringkas(tajuk, 105), "description": desc,
               "inLanguage": "ms", "datePublished": xs[0]["d"], "isPartOf": {"@id": seo.ASAS + "#laman"},
               "image": seo.ASAS + "og.jpg", "isAccessibleForFree": True, "articleSection": topik,
               "author": [{"@type": "Person", "name": n} for n in dict.fromkeys(x["syeikh"] for x in xs)],
               "translator": {"@id": seo.ORANG["@id"]},
               "audio": [{"@type": "AudioObject", "name": f"{tajuk} ({x['syeikh']})", "contentUrl": x["audio"],
                          "encodingFormat": "audio/mpeg", "inLanguage": "ar", "uploadDate": x["d"],
                          "duration": f"PT{x['saat']}S"} for x in xs if x.get("audio")]}
    remah = seo.remah("Tanya Syeikh", seo.ASAS + AKAR)
    remah["itemListElement"].append({"@type": "ListItem", "position": 3, "name": tajuk, "item": url})
    return isi_templat(templat, {
        "TITLE": escape(f"{tajuk} · Tanya Syeikh"), "DESC": escape(desc), "URL": url, "JENIS": "article",
        "LD": seo.ld(remah, seo.buang_kosong(artikel), seo.ORANG), "A": "../../",
        "REMAH": '<div class="bc"><a href="../">Tanya Syeikh</a></div>', "H1": escape(tajuk),
        "BY": f'Dijawab oleh <b>{escape(nama_syeikh(xs))}</b><br>{tarikh(xs[0]["d"])}',
        "ISI": "\n".join(isi), "SKRIP": ""})


def baris(g, awal="", h="h2"):
    tajuk, alamat, xs = g
    saat = sum(x.get("saat") or 0 for x in xs)
    nota = " · ".join(filter(None, [nama_syeikh(xs), tarikh(xs[0]["d"]), f"audio {tempoh(saat)}" if saat else ""]))
    return f'<a href="{awal}{alamat}/"><{h}>{escape(tajuk)}</{h}><small>{escape(nota)}</small></a>'


SKRIP = """<script>{
const q=document.getElementById('q'),li=[...document.querySelectorAll('.sj li')],bt=[...document.querySelectorAll('.tp button')],bil=document.getElementById('bil');
const n=s=>s.toLowerCase().normalize('NFKD').replace(/[\\u0300-\\u036f'‘’`-]/g,'').replace(/(.)\\1/g,'$1');
const teks=li.map(x=>n(x.textContent+' '+x.dataset.c));let t='';
const lukis=()=>{const w=n(q.value).split(/\\s+/).filter(Boolean);let c=0;
 li.forEach((x,i)=>{const ok=(!t||x.dataset.t.split(' ').includes(t))&&w.every(k=>teks[i].includes(k));x.hidden=!ok;c+=ok});
 bt.forEach(b=>b.setAttribute('aria-pressed',b.dataset.t===t));
 bil.textContent=c?c+' soalan':'Tiada soalan sepadan. Cuba perkataan atau topik lain.'};
const hash=()=>{const h=location.hash.slice(1);t=bt.some(b=>b.dataset.t===h)?h:'';lukis()};
bt.forEach(b=>b.addEventListener('click',()=>{t=b.dataset.t;history.replaceState(null,'',t?'#'+t:location.pathname);lukis()}));
q.addEventListener('input',lukis);document.getElementById('cari').addEventListener('submit',e=>{e.preventDefault();q.blur()});
addEventListener('hashchange',hash);hash();
}</script>"""


def senarai(semua, templat, seo):
    url = seo.ASAS + AKAR
    kira = {}
    for g in semua:
        for t in dict.fromkeys(t for x in g[2] for t in x["topik"]):
            kira[t] = kira.get(t, 0) + 1
    turutan = [n for n, _, _ in tanya.TOPIK] + [tanya.TOPIK_LAIN]
    butang = '<button data-t="" aria-pressed="true">Semua</button>' + "".join(
        f'<button data-t="{kunci_topik(t)}" aria-pressed="false">{escape(t)} <i>{kira[t]}</i></button>' for t in turutan if t in kira)
    li = []
    for g in semua:
        tp = " ".join(kunci_topik(t) for t in dict.fromkeys(t for x in g[2] for t in x["topik"]))
        cari = " ".join(" ".join(x["soalan"] for x in g[2]).split() + [t.replace("_", " ") for x in g[2] for t in x.get("tags", [])])
        li.append(f'<li data-t="{tp}" data-c="{escape(cari)}">{baris(g)}</li>')
    desc = (f"{len(semua)} soal jawab agama bersama masyaikh di Yaman: jawapan dalam bahasa Melayu "
            "berserta rakaman asal bahasa Arab.")
    data = seo.ld(seo.remah("Tanya Syeikh", url), {
        "@type": "CollectionPage", "@id": url, "url": url, "name": "Tanya Syeikh", "description": desc,
        "inLanguage": "ms", "isPartOf": {"@id": seo.ASAS + "#laman"},
        "mainEntity": {"@type": "ItemList", "numberOfItems": len(semua), "itemListElement": [
            {"@type": "ListItem", "position": i, "name": g[0], "url": url + g[1] + "/"} for i, g in enumerate(semua, 1)]}})
    isi = f"""<form class="cari" id="cari" role="search"><input id="q" type="search" placeholder="Cari: wuduk, korban, hutang…" aria-label="Cari soal jawab" autocomplete="off"></form>
<div class="tp" role="group" aria-label="Topik">{butang}</div>
<p class="m" id="bil" aria-live="polite">{len(semua)} soalan</p>
<ul class="sj">{"".join(li)}</ul>
<div class="dgr"><b>Ada soalan?</b><p>Hantar soalan anda di Telegram, dan kami akan cuba mendapatkan jawapannya terus daripada masyaikh di Yaman. Syeikh seorang yang sibuk, mohon bersabar menunggu jawapan.</p><a class="btn" href="https://t.me/wann_shahir">Hantar soalan</a> <a class="btn b2" href="https://t.me/{tanya.SALURAN}">Saluran Tanya Syeikh</a></div>"""
    return isi_templat(templat, {
        "TITLE": f"Tanya Syeikh: Soal Jawab Agama bersama Masyaikh Yaman · {seo.NAMA}", "DESC": escape(desc), "URL": url,
        "JENIS": "website", "LD": data, "A": "../", "REMAH": "", "H1": "Tanya Syeikh",
        "BY": "Soal jawab agama bersama masyaikh di Yaman, diterjemahkan ke bahasa Melayu berserta rakaman asal bahasa Arab.",
        "ISI": isi, "SKRIP": SKRIP})


def bahagian_utama(semua, n=5):
    li = "".join(f"<li>{baris(g, AKAR, 'b')}</li>" for g in semua[:n])
    return f"""<section class="band" id="tanya">
  <div class="wrap">
    <h2>Tanya Syeikh</h2>
    <p class="muted" style="margin:8px 0 0">Soal jawab agama bersama masyaikh di Yaman, dengan terjemahan Melayu dan rakaman asal bahasa Arab.</p>
    <ul class="sj">{li}</ul>
    <a class="btn pri" href="{AKAR}">Lihat semua {len(semua)} soalan</a>
  </div>
</section>"""


def bina(akar, seo):
    """Pulangkan ({fail: html}, [alamat untuk sitemap], bahagian laman utama)."""
    data = seo.baca(Path(akar) / "data/tanya.json")
    templat = (Path(__file__).parent / "tanya_template.html").read_text(encoding="utf-8")
    semua = sorted(tanya.pasang(data), key=lambda g: (g[2][0]["d"], g[2][0]["id"]), reverse=True)
    if not semua:
        return {}, [], ""
    tulis = {Path(akar) / AKAR / "index.html": senarai(semua, templat, seo)}
    for g in semua:
        tulis[Path(akar) / AKAR / g[1] / "index.html"] = halaman(g, semua, templat, seo)
        for x in g[2][1:]:
            if tanya.SUSULAN.match(x["t"]):      # alamat lama soalan susulan
                url = seo.ASAS + AKAR + g[1] + "/"
                tulis[Path(akar) / AKAR / x["url"] / "index.html"] = (
                    f'<!DOCTYPE html><html lang="ms"><meta charset="utf-8"><title>{escape(g[0])}</title>'
                    f'<link rel="canonical" href="{url}"><meta http-equiv="refresh" content="0;url=../{g[1]}/">'
                    f'<a href="../{g[1]}/">{escape(g[0])}</a></html>\n')
    return tulis, [AKAR] + [f"{AKAR}{g[1]}/" for g in semua], bahagian_utama(semua)
