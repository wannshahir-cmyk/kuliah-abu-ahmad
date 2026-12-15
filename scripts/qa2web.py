"""Tukar EPUB soal jawab dwibahasa (Melayu kiri, Arab kanan) kepada halaman bacaan web.

    python scripts/qa2web.py BUKU.epub SLUG [--arab]

Lalai: terjemahan Melayu sahaja (pilihan Wan). --arab: papar teks Arab bersebelahan.

Untuk buku bergaya "document-SOROF_*" (cth. Akidah Muslim): setiap soalan Melayu bermula
"[n]", dan teks Arab dipadankan dengan soalan yang sama. Soalan Arab dalam buku ialah
gambar, jadi teksnya diambil daripada jadual isi kandungan (lajur Arab).

Hasil: site/buku/SLUG/index.html + kulit.jpg (+ gambar lain jika ada).
"""

import html
import io
import json
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
X = "{http://www.w3.org/1999/xhtml}"
AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
DALIL = "وَالدَّلِيلُ"

# Gambar yang bukan soalan/"والدليل", ikut buku: nama fail -> teks
IMG_TEXT = {
    "akidah-muslim": {
        "57.png": "١− عِبَادَةٌ اعتِقَادِيَّةٌ:",
        "58.png": "٢− عِبَادَةٌ لَفظِيَّةٌ:",
        "59.png": "٣− عِبَادَةٌ بَدَنِيَّةٌ:",
        "60.png": "٤− عِبَادَةٌ مَالِيَّةٌ:",
        "61.png": "٥− عِبَادَةٌ تَركِيَّةٌ:",
        "74.png": "❊",
        "77.png": "❊",
    },
}
ORD = {"PERTAMA": 1, "KEDUA": 2, "KETIGA": 3, "KEEMPAT": 4, "KELIMA": 5, "KEENAM": 6}


def esc(s):
    return html.escape(s, quote=True)


def tidy(s):
    s = s.replace("\t", " ")
    s = re.sub(r"[  ]{2,}", " ", s)
    return s.strip()


class Book:
    def __init__(self, z, base, css, slug):
        self.z, self.base = z, base
        self.kind = {}
        for name, body in re.findall(r"span\.(CharOverride-\d+)\s*\{([^}]*)\}", css):
            b = " ".join(body.lower().split())
            if re.search(r"font-size:0\.0\d+em", b):
                k = "hide"
            elif "vertical-align:super" in b:
                k = "sup"
            elif "bahij" in b:
                k = "ar"
            elif "font-weight:bold" in b and "italic" in b:
                k = "bi"
            elif "font-weight:bold" in b:
                k = "b"
            elif "font-style:italic" in b:
                k = "i"
            else:
                k = None
            self.kind[name] = k
        self.imgtext = IMG_TEXT.get(slug, {})
        self.fn = 0
        self.fnmap = {}
        self.images = []

    # ---------- inline ----------
    def inline(self, el, ar=False):
        out = [esc(el.text or "")]
        for c in el:
            if not isinstance(c.tag, str):
                out.append(esc(c.tail or ""))
                continue
            tag = etree.QName(c).localname
            cls = c.get("class", "").split()
            k = next((self.kind[x] for x in cls if self.kind.get(x)), None)
            if tag == "img":
                out.append(self.img(c, el))
            elif tag == "a" and "_idFootnoteLink" in cls:
                fid = c.get("href", "").split("#")[-1]
                if fid not in self.fnmap:
                    self.fn += 1
                    self.fnmap[fid] = self.fn
                n = self.fnmap[fid]
                out.append(f'<sup class="nr"><a id="r{n}" href="#n{n}">{n}</a></sup>')
            elif tag == "a" and "_idFootnoteAnchor" in cls:
                pass
            elif tag == "span" and c.get("{http://www.idpf.org/2007/ops}type") == "pagebreak":
                pass
            elif k == "hide":
                pass
            else:
                inner = self.inline(c, ar)
                if k == "b":
                    inner = f"<b>{inner}</b>" if inner.strip() else inner
                elif k == "bi":
                    inner = f"<i>{inner}</i>" if inner.strip() else inner
                elif k == "i":
                    inner = f"<i>{inner}</i>" if inner.strip() else inner
                elif k == "ar" and not ar:
                    inner = f'<span class="ari" lang="ar">{inner}</span>'
                out.append(inner)
            out.append(esc(c.tail or ""))
        s = "".join(out)
        s = re.sub(r"\(\s*(<sup class=\"nr\">.*?</sup>)\s*\)", r"\1", s)
        return s

    def img(self, c, p):
        name = Path(c.get("src", "")).name
        if p.get("data-arnote"):
            return ""
        if name in self.imgtext:
            return f'<b class="lb">{esc(self.imgtext[name])}</b>'
        rest = re.sub(r"<[^>]+>|\s", "", "".join(p.itertext()))
        if rest and rest != "ا":
            return f'<b class="lb">{DALIL}</b>'  # "والدليل" sebaris dengan dalil
        if c.get("src") not in self.images:
            self.images.append(c.get("src"))
        return f'<img class="gl" src="g-{self.images.index(c.get('src')) + 1}.png" alt="">'

    # ---------- paragraphs ----------
    def ms_para(self, p):
        cls = p.get("class", "")
        body = tidy(self.inline(p))
        if not body:
            return None
        m = re.match(r"^(?:<b>)?\[(\d+)\]\s*(.*?)(?:</b>)?$", body, re.S)
        if m and "Apabila" in m.group(2)[:40]:
            return ("q", int(m.group(1)), m.group(2))
        center = "ParaOverride-1" in cls
        m = re.match(r"^(<span[^>]*>)?❊(</span>)?\s*", body)
        if m:
            return ("p", f'<p class="pt">{body[m.end():]}</p>')
        m = re.match(r"^(<b>)?\s*((?:\d+[.)])|[−–-])\s+", body)
        if m and not center:
            return ("p", f'<p class="li"><span class="n">{esc(m.group(2))}</span>{m.group(1) or ""}{body[m.end():]}</p>')
        if re.fullmatch(r"(<span class=\"ari\" lang=\"ar\">[^<]*</span>\s*)+", body):
            return ("p", f'<p class="ar c" lang="ar" dir="rtl">{re.sub(r"</?span[^>]*>", "", body)}</p>')
        return ("p", f'<p{" class=\"c\"" if center else ""}>{body}</p>')

    def ar_para(self, p, solo=False):
        cls = p.get("class", "")
        if p.get("data-arnote"):
            body = tidy(re.sub(r"</?span[^>]*>|<b>|</b>", "", self.inline(p, ar=True)))
            body = re.sub(r"^ا+(?=\()", "", body)
            if not re.sub(r"<[^>]+>|\s", "", body):
                return '<hr class="fnl">'
            body = re.sub(r"(?<=[.:؟»)\]])ا+$", "", body)
            return f'<p class="afn">{body}</p>'
        body = self.inline(p, ar=True)
        body = re.sub(r"(?<=[^ء-ي٠-٩ٱ-ۓ])ا+(?=\s*$)", "", body.strip())
        body = re.sub(r"^ا+(?=\s*<)", "", body)
        body = re.sub(r"^\s*ا\s*(?=<b class=\"lb\">)", "", body)
        if "" in body:
            head, _, tail = body.partition("")
            tail = tail.lstrip("ا ").lstrip()
            if not tail.startswith(":"):
                tail = ": " + tail
            body = head + tail
        body = tidy(body)
        if not re.sub(r"<[^>]+>|\s|ا", "", body) and "<img" not in body and 'class="lb"' not in body:
            return None
        if solo:
            return f'<p class="ar c" lang="ar" dir="rtl">{body}</p>'
        return f'<p{" class=\"c\"" if "ParaOverride-1" in cls else ""}>{body}</p>'


def visible_text(p, kind):
    txt = p.text or ""
    for el in p.iterdescendants():
        if not isinstance(el.tag, str):
            continue
        if not any(kind.get(x) == "hide" for x in el.get("class", "").split()):
            txt += el.text or ""
        txt += el.tail or ""
    return txt


def is_q_image(p, kind, known):
    """Perenggan Arab yang hanya mengandungi gambar soalan."""
    imgs = [Path(i.get("src", "")).name for i in p.iter(X + "img")]
    if not imgs or p.get("data-arnote") or any(n in known for n in imgs):
        return False
    txt = ""
    for el in p.iter():
        if el is p:
            txt += p.text or ""
            continue
        if not isinstance(el.tag, str):
            continue
        hidden = any(kind.get(x) == "hide" for x in el.get("class", "").split())
        if not hidden:
            txt += el.text or ""
        txt += el.tail or ""
    return re.sub(r"\s|ا", "", txt) == ""


def main(epub, slug, arab=False):
    z = zipfile.ZipFile(epub)
    names = z.namelist()
    opf_name = next(n for n in names if n.endswith(".opf"))
    base = str(Path(opf_name).parent)
    opf = etree.fromstring(z.read(opf_name))
    ons = {"o": "http://www.idpf.org/2007/opf"}
    manifest = {i.get("id"): i.get("href") for i in opf.findall(".//o:manifest/o:item", ons)}
    spine = [manifest[i.get("idref")] for i in opf.findall(".//o:spine/o:itemref", ons)]
    css = "".join(z.read(n).decode("utf-8", "ignore") for n in names if n.endswith(".css"))
    bk = Book(z, base, css, slug)

    # 1) aliran perenggan mengikut susunan dokumen
    stream, toc_rows = [], []
    for href in spine:
        if "cover" in href.lower() or "toc" in href.lower():
            continue
        doc = etree.fromstring(z.read(f"{base}/{href}"))
        for t in doc.iter(X + "table"):
            for tr in t.iter(X + "tr"):
                cells = [" ".join("".join(td.itertext()).split()) for td in tr if etree.QName(td).localname in ("td", "th")]
                if len(cells) == 3 and re.fullmatch(r"\d+", cells[1]):
                    toc_rows.append((cells[0], cells[2]))
                elif cells and cells[0].startswith("Isi Kandungan"):
                    toc_rows.append(None)
        for el in doc.iter(X + "p", X + "section"):
            if any(etree.QName(a).localname in ("table", "section") for a in el.iterancestors()):
                continue
            if etree.QName(el).localname == "section":
                if "_idFootnotes" in el.get("class", ""):
                    stream.append(("fn", el))
                continue
            first = (el.get("class") or "").split()[0] if el.get("class") else ""
            if first.endswith("_Heading"):
                stream.append(("H", el))
            elif "ParaOverride-2" in el.get("class", "") and re.fullmatch(
                    r"\d+- [^\d].{0,40}", " ".join(visible_text(el, bk.kind).split())):
                stream.append(("H", el))  # tajuk bab bernombor, cth. "1- Ihram" (Sifat Umrah)
            elif first.endswith("HEADING-ARAB"):
                stream.append(("HA", el))
            elif first.endswith("_ARAB"):
                stream.append(("ar", el))
            elif stream and stream[-1][0] == "ar" and not re.search(r"[A-Za-z]", visible_text(el, bk.kind)):
                el.set("data-arnote", "1")  # nota kaki di halaman Arab
                stream.append(("ar", el))
            else:
                stream.append(("ms", el))

    # TOC per bahagian
    parts_toc = []
    for r in toc_rows:
        if r is None:
            parts_toc.append([])
        else:
            parts_toc[-1].append(r)

    # 2) pecahkan kepada bahagian Melayu dan Arab
    front, ms_secs, ar_secs = [], [], []
    for kind, el in stream:
        if kind == "H":
            ms_secs.append({"h": " ".join("".join(el.itertext()).split()), "items": []})
        elif kind == "HA":
            ar_secs.append({"h": " ".join("".join(el.itertext()).split()), "items": []})
        elif kind == "ar":
            if ar_secs:
                ar_secs[-1]["items"].append(el)
            elif ms_secs:
                ms_secs[-1]["items"].append(("ar", el))
        else:
            (ms_secs[-1]["items"] if ms_secs else front).append((kind, el))

    def render_notes(sec_el):
        lis = []
        for li in sec_el.iter(X + "li"):
            fid = li.get("id", "")
            n = bk.fnmap.get(fid)
            ps = []
            for p in li.iter(X + "p"):
                body = tidy(bk.inline(p))
                body = re.sub(r"^\(\)\s*", "", body)
                if re.fullmatch(r"(<span class=\"ari\" lang=\"ar\">[^<]*</span>\s*)+", body):
                    ps.append(f'<p class="ar" lang="ar" dir="rtl">{re.sub(r"</?span[^>]*>", "", body)}</p>')
                elif body:
                    ps.append(f"<p>{body}</p>")
            lis.append(f'<li id="n{n}"><a class="bk" href="#r{n}">{n}</a>{"".join(ps)}</li>')
        return '<ol class="notes">' + "".join(lis) + "</ol>"

    def ms_block(items):
        out, notes = [], []
        for kind, el in items:
            if kind == "fn":
                notes.append(render_notes(el))
            elif kind == "ar":
                b = bk.ar_para(el, solo=True)
                if b:
                    out.append(b)
            else:
                r = bk.ms_para(el)
                if r:
                    out.append(r[1] if r[0] == "p" else f"<p><b>[{r[1]}] {r[2]}</b></p>")
        return "\n".join(out + notes)

    out, toc = [], []
    nq = 0
    if front:
        out.append('<section class="front">' + ms_block(front) + "</section>")
    ar_i = 0
    for si, sec in enumerate(ms_secs):
        title = sec["h"]
        m = re.match(r"BAHAGIAN (\w+)", title)
        if not m:
            hid = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            if not title.isupper():
                title = title[:1].upper() + title[1:]
            title = title.title() if title.isupper() else title
            sec["h"] = title
            toc.append(("h2", hid, title))
            # kata pengantar penulis berpasangan dengan bahagian Arab tanpa tajuk
            if si > 0 and ar_i < len(ar_secs) and not ar_secs[ar_i]["h"]:
                arb = "\n".join(filter(None, (bk.ar_para(p) for p in ar_secs[ar_i]["items"])))
                ar_i += 1
                out.append(f'<h2 id="{hid}">{esc(title.title())}</h2>')
                if arab:
                    out.append(f'<section class="qa"><div class="ms">{ms_block(sec["items"])}</div><div class="arb" lang="ar" dir="rtl">{arb}</div></section>')
                else:
                    out.append(f'<div class="solo">{ms_block(sec["items"])}</div>')
            else:
                out.append(f'<h2 id="{hid}">{esc(title)}</h2>')
                out.append(f'<div class="solo">{ms_block(sec["items"])}</div>')
            continue
        pn = ORD.get(m.group(1), si)
        hid = f"b{pn}"
        ar = ar_secs[ar_i] if ar_i < len(ar_secs) else {"h": "", "items": []}
        ar_i += 1
        toc.append(("h2", hid, title.title()))
        ah = f' <span class="ah" lang="ar" dir="rtl">{esc(ar["h"])}</span>' if arab else ""
        out.append(f'<h2 id="{hid}">{esc(title.title())}{ah}</h2>')
        # soalan Melayu
        mq, cur = [], None
        for kind, el in sec["items"]:
            r = bk.ms_para(el) if kind == "ms" else None
            if r and r[0] == "q":
                cur = {"n": r[1], "q": r[2], "items": []}
                mq.append(cur)
                continue
            if cur is None:
                cur = {"n": 0, "q": "", "items": []}
                mq.append(cur)
            cur["items"].append((kind, el))
        # soalan Arab
        aq, cur, prev_q = [], None, False
        for el in ar["items"]:
            if is_q_image(el, bk.kind, bk.imgtext):
                if not prev_q:
                    cur = []
                    aq.append(cur)
                prev_q = True
                continue
            prev_q = False
            if cur is None:
                cur = []
                aq.append(cur)
            cur.append(el)
        tq = parts_toc[pn - 1] if pn - 1 < len(parts_toc) else []
        if not (len(mq) == len(aq) == len(tq)):
            sys.exit(f"{title}: soalan tidak sepadan (Melayu {len(mq)}, Arab {len(aq)}, isi kandungan {len(tq)})")
        for i, (q, a, t) in enumerate(zip(mq, aq, tq), 1):
            nq += 1
            qid = f"{hid}-{q['n']}"
            short = re.sub(r"(?<=\w)- (?=\w)", "-", t[0])
            toc.append(("h3", qid, f"{q['n']}. {short}"))
            arq = f"[{str(i).translate(AR_DIGITS)}] إِذَا قِيلَ لَكَ: {esc(t[1])}"
            arb = "\n".join(filter(None, (bk.ar_para(p) for p in a)))
            arcol = f'<div class="arb" lang="ar" dir="rtl"><h3 class="aq">{arq}</h3>\n{arb}</div>' if arab else ""
            out.append(
                f'<section class="qa{"" if arab else " one"}" id="{qid}"><div class="ms"><h3><span class="no">{q["n"]}</span>{q["q"]}</h3>\n'
                f'{ms_block(q["items"])}</div>{arcol}</section>'
            )

    dest = ROOT / "site" / "buku" / slug
    dest.mkdir(parents=True, exist_ok=True)
    body_html = "\n".join(out)
    for i, src in enumerate(bk.images, 1):
        if f'src="g-{i}.png"' not in body_html:
            continue
        im = Image.open(io.BytesIO(z.read(f"{base}/{src}")))
        im.save(dest / f"g-{i}.png")
    cover = next((n for n in names if re.search(r"cover.*\.(jpe?g|png)$", n, re.I)), None)
    if cover:
        im = Image.open(io.BytesIO(z.read(cover))).convert("RGB")
        im.thumbnail((600, 900))
        im.save(dest / "kulit.jpg", quality=84)

    books = json.loads((ROOT / "site" / "data" / "buku.json").read_text("utf-8"))
    b = next((x for x in books if x["k"] == slug), {"t": slug})
    meta = "".join(f"<dt>{lbl}</dt><dd>{esc(str(b[k]))}</dd>" for k, lbl in
                   (("pengarang", "Pengarang"), ("penterjemah", "Terjemahan"), ("tahun", "Terbit"), ("isbn", "ISBN")) if b.get(k))
    toc_html = "".join(f'<li class="{h}"><a href="#{i}">{esc(t)}</a></li>' for h, i, t in toc)
    page = (ROOT / "scripts" / "qa_template.html").read_text("utf-8")
    if not arab:
        page = re.sub(r'<button id="ab".*?</button>', "", page).replace('<main class="wide">', "<main>")
    for k, v in {
        "{TITLE}": esc(b["t"]),
        "{DESC}": esc(b.get("sinopsis") or f"Baca {b['t']} secara percuma."),
        "{AR}": f'<div class="ar">{esc(b["asal"])}</div>' if b.get("asal") else "",
        "{META}": meta, "{TOC}": toc_html, "{BODY}": "\n".join(out),
    }.items():
        page = page.replace(k, v)
    (dest / "index.html").write_text(page, "utf-8")
    print(f"{nq} soalan, {bk.fn} nota kaki, {len(bk.images)} gambar → {dest}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--arab" in sys.argv[3:])
