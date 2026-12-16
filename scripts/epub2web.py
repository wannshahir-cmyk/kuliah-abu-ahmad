"""Tukar EPUB (export InDesign) kepada halaman bacaan web.

    python scripts/epub2web.py BUKU.epub SLUG [--melayu]

--nota-dalam: letak setiap nota kaki terus selepas perenggan yang merujuknya (kotak nota),
bukan dihimpun di hujung bab. Nota panjang dilipat dengan butang "Baca penuh".
--melayu: buku dwibahasa (teks Melayu dan Arab dalam bingkai berasingan, cth. Nasihatku
kepada Ahli Sunnah): buang semua perenggan Arab penuh, papar terjemahan Melayu sahaja.

Hasil: site/buku/SLUG/index.html (+ kulit.jpg, gambar lain).
Gaya perenggan InDesign yang dikenali: Tajuk, sub-tajuk, sub-sub-tajuk, sub-sub-sub-tajuk,
Body, drop-cap, Ayat--Arab-, Hadith--Arab-, Ayat---Hadis--Melayu-, nombor-ayat, nota-kaki.
"""

import html
import io
import json
import re
import sys
import zipfile
from urllib.parse import unquote
from pathlib import Path

from lxml import etree
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
NS = {"x": "http://www.w3.org/1999/xhtml"}

# Fon "KFGQPC Arabic Symbols 01" (PUA) -> teks Arab biasa
SYM = {
    "": "عَزَّ وَجَلَّ",
    "": "سُبحَانَهُ وَتَعَالَى",
    "": "صَلَّى اللَّهُ عَلَيهِ وَسَلَّمَ",
    "": "صَلَّى اللَّهُ عَلَيهِ وَسَلَّمَ",
    "": "رَضِيَ اللَّهُ عَنهُ",
    "": "رَضِيَ اللَّهُ عَنهَا",
    "": "رَضِيَ اللَّهُ عَنهُمَا",
    "": "رَضِيَ اللَّهُ عَنهُم",
    "": "عَلَيهِ الصَّلَاةُ وَالسَّلَامُ",
    "": "عَلَيهَا السَّلَامُ",
    "": "رَحِمَهُ اللَّهُ",
    "": "تَعَالَى",  # tekaan (selepas "Allah"), belum disahkan
    "": "تَعَالَى",  # tekaan (selepas "Allah"), belum disahkan
    "": "عَلَيهِ السَّلَامُ",  # selepas nama nabi (Ibrahim, Daud, 'Isa)
    "": "عَلَيهِمَا السَّلَامُ",  # tekaan (selepas "al-Hasan dan al-Husain"), belum disahkan
    "": "رَحِمَهُمُ اللَّهُ",  # tekaan (selepas senarai beberapa ulama), belum disahkan
    "": "عَلَيهِمُ السَّلَامُ",  # selepas "para malaikat" (disahkan oleh teks Arab buku 6)
    "": "صَلَّى اللَّهُ عَلَيهِ وَسَلَّمَ",  # tekaan (selepas "Rasulullah ... bersabda", buku Arak)
    "": " ",  # ruang dalam fon simbol
}

BLOCK = {
    "Tajuk": "h2",
    "sub-tajuk": "h3",
    "sub-sub-tajuk": "h4",
    "sub-sub-sub-tajuk": "h5",
    "heading-toc": "h2",
    "heading": "h3",
    "Main-Heading-": "h2",
    "doc_Heading": "h3",
    "Document_Tajuk": "h2",
    "isi-dalam_Khutbah": "h2",
    "isi-dalam_subtajuk": "h3",
    "Document_Headline": "h2",
    "Document_Sub-Heading": "h3",
    "Heading-1": "h2",
    "Heading-2": "h3",
    "Heading-3": "h4",
    "heading-1": "h2",
    "doc_Tajuk": "h2",
    "doc_sub-tajuk": "h3",
    "Document_nio-karya": "h2",  # buku Bantahan 2 Sufi: bab utama
    "Document_Tajuk-Risalah": "h2",  # "Risalah Pertama/Kedua"
    "Document_Tajuk-Utama": "h3",  # "Kebatilan Pertama"
    "Document_Sub-Tajuk": "h4",  # tajuk kecil kebatilan (dimasukkan ke senarai isi bersama h3)
    "Document_Ucapan": "h5",
    "Basic-Paragraph": "h2",  # tajuk besar berpusat (buku Arak): baris berturut-turut digabung
}
PCLASS = {
    "Ayat--Arab-": "ar ayat",
    "Hadith--Arab-": "ar hadis",
    "Ayat---Hadis--Melayu-": "tr",
    "nombor-ayat": "ref",
    "nota-kaki": "fn",
    "drop-cap": "",
    "Body": "",
    "body": "",
    "dropcap": "",
    "isi-dalam_body": "",
    "ayat-arab": "ar ayat",
    "hadith-arab": "ar hadis",
    "ayat---hadith-translation": "tr",
    "sumber-ayat-hadith": "ref",
    "doc_Body": "",
    "doc_Tulisan-Biasa": "",
    "doc_Teks-Arab": "ar hadis",
    "doc_arab-tajuk": "ar",
    "doc_Terjemahan-Arab": "tr",
    "doc_Nota-Kaki": "fn",
    "Document_Tulisan-Biasa": "",
    "Document_Teks-Arab": "ar hadis",
    "Document_Terjemahan-Arab": "tr",
    "Document_QS": "ref",
    "Document_Terjemahan-Teks-Arab": "tr",
    "Document_Teks-Nota-Kaki": "fn",
    "Document_Nota-Kaki": "fn",
    "isi-dalam_Paragraph-Style-1": "",
    "isi-dalam_ayat---hadis-arab": "ar hadis",
    "isi-dalam_ayat---hadis-malay": "tr",
    "isi-dalam_surah": "ref",
    "Document_Body-Text": "",
    "Document_Arabic-Text": "ar hadis",
    "Document_Terjemahan-arab": "tr",
    "Document_Footnote-Text": "fn",
    "Tulisan-Biasa": "",
    "Teks-Arab": "ar hadis",
    "Terjemahan-Arab": "tr",
    "Nota-Kaki": "fn",
}
SERUAN = {"isi-dalam_seruan"}  # baris seruan khutbah ("Wahai para perokok!"): tebal condong

# Fon "AGA Arabesque" (PUA, huruf Latin + F000) -> teks Arab biasa
ARABESQUE = {
    "\uf072": "صَلَّى اللَّهُ عَلَيهِ وَسَلَّمَ",  # 'r' = ﷺ (selepas Nabi/Rasulullah, buku Tabligh)
}
# kurungan hiasan terjemahan ayat Al-Quran dalam fon AGA Arabesque ('(' dan ')')
ARABESQUE_KQ = {"\uf028": "\ufd3e", "\uf029": "\ufd3f"}

# Taqdim/kata pengantar Syeikh Abu Fairuz: ada dalam PDF & buku cetak, TIDAK dipaparkan di laman web.
_H = "[\u064B-\u0652]*"  # baris/harakat
BUANG = re.compile(r"fairuz|fairouz|" + _H.join("فيروز") + "|" + _H.join("تقديم"), re.I)


def buang_taqdim(blocks):
    """Buang bahagian taqdim (gambar, tajuk Arab, tajuk, isi) dan perenggan lain yang menyebut Abu Fairuz."""
    def plain(b):
        return html.unescape(re.sub(r"<[^>]+>", "", b))

    def is_h2(b):
        return b.startswith("<h2")

    def pre_heading(i):
        """Blok sebelum h2 yang tergolong bersamanya (tajuk Arab, gambar + kapsyen)."""
        j = i
        while j > 0 and (blocks[j - 1].startswith("<p class=\"ar") or blocks[j - 1].startswith("<figure")
                         or (blocks[j - 1].startswith('<p class="c">') and "Gambar" in blocks[j - 1])):
            j -= 1
        return j

    drop = set()
    for i, b in enumerate(blocks):
        if is_h2(b) and BUANG.search(plain(b)):
            start = pre_heading(i)
            end = next((k for k in range(i + 1, len(blocks)) if is_h2(blocks[k])), len(blocks))
            end = pre_heading(end) if end < len(blocks) else end
            drop.update(range(start, end))
    # gambar taqdim yang kapsyennya ("Gambar Takdim Syeikhuna Abu Fairuz (1/3)") bersebelahan
    kapsyen = {i for i, b in enumerate(blocks)
               if not b.startswith("<figure") and BUANG.search(plain(b)) and re.search(r"gambar|ta[qk]dim", plain(b), re.I)}
    for i, b in enumerate(blocks):
        if not b.startswith("<figure"):
            continue
        j = i
        while j > 0 and blocks[j - 1].startswith("<figure"):
            j -= 1
        k = i
        while k + 1 < len(blocks) and blocks[k + 1].startswith("<figure"):
            k += 1
        if j - 1 in kapsyen or k + 1 in kapsyen:
            drop.add(i)
    out = []
    for i, b in enumerate(blocks):
        if i in drop:
            continue
        if BUANG.search(plain(b)) or re.search(r'src="[^"]*(تقديم|taqdim|takdim)', b, re.I):
            continue
        out.append(b)
    return out
SPAN = {  # CharOverride -> tag
    "bold": "b",
    "italic": "i",
    "bolditalic": "b",
    "sup": "sup",
    "ar": "span",
}


def esc(s):
    return html.escape(s, quote=True)


def slugify(s):
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "bab"


AR_ONLY = {"arabic-text", "body-arab", "hadith-arab", "ayat-arab"}


class Conv:
    def __init__(self, css, melayu=False, nota_dalam=False):
        self.melayu = melayu
        self.nota_dalam = nota_dalam
        self.notes = {}
        self.span_kind = {}
        for name, body in re.findall(r"span\.(CharOverride-\d+)\s*\{([^}]*)\}", css):
            b = body.lower()
            if "vertical-align:super" in b:
                k = "sup"
            elif "arabic symbols" in b:
                k = "sym"
            elif "separator" in b:
                k = "orn"  # fon hiasan pemisah (cth. "s" = bunga), dibuang
            elif "arabesque" in b:
                k = "arabesque"
            elif "uthmanic" in b or "arab" in b:
                k = "ar"
            elif "bold" in b.split("font-weight:")[-1][:6] and "italic" in b:
                k = "bolditalic"
            elif "font-weight:bold" in b:
                k = "bold"
            elif "font-style:italic" in b:
                k = "italic"
            else:
                k = None
            self.span_kind[name] = k
        # dulu ParaOverride-1 sentiasa dianggap berpusat; kini hanya jika CSS buku tidak mentakrifkannya
        self.p1_center = not re.search(r"p\.ParaOverride-1\s*\{[^}]*text-align", css)
        self._last_bp = None
        # Basic-Paragraph berpusat = tajuk hanya jika buku tiada gaya tajuk lain (cth. Hukuman Musyrik ada doc_Tajuk)
        self.bp_heading = not re.search(r"p\.(doc_Tajuk|Document_Tajuk-Utama)\s*\{", css)
        self.center = {n for n, body in re.findall(r"p\.(ParaOverride-\d+)\s*\{([^}]*)\}", css)
                       if re.search(r"text-align(-last)?:center", body.replace(" ", ""))}
        self.toc = []
        self.ids = set()
        self.images = []
        self.cited = set()  # nota yang dirujuk dalam teks asal

    def text(self, s):
        out = []
        for ch in s or "":
            if ch in SYM:
                out.append(f'<span class="sym">{SYM[ch]}</span>')
            elif "" <= ch <= "":
                continue
            elif ch == "\t":
                out.append(" ")
            else:
                out.append(esc(ch))
        return re.sub(r" {2,}", " ", "".join(out))

    def inline(self, el, strip=True):
        """Kandungan dalam satu perenggan."""
        parts = [self.text(el.text)]
        for c in el:
            tag = etree.QName(c).localname
            cls = c.get("class", "")
            if tag == "span":
                kinds = [self.span_kind.get(x) for x in cls.split()]
                k = next((x for x in kinds if x), None)
                inner = self.inline(c, strip=False)
                if k == "orn":
                    pass
                elif k == "sym":
                    parts.append(inner)
                elif k == "arabesque":
                    t = "".join(c.itertext())
                    parts.append("".join(f'<span class="sym">{ARABESQUE[ch]}</span>' if ch in ARABESQUE
                                         else f'<span class="kq">{ARABESQUE_KQ[ch]}</span>' if ch in ARABESQUE_KQ else ""
                                         for ch in t))
                elif k == "ar":
                    parts.append(f'<span class="ari">{inner}</span>')
                elif k in ("bold", "bolditalic"):
                    parts.append(f"<b>{inner}</b>")
                elif k == "italic":
                    parts.append(f"<i>{inner}</i>")
                elif k == "sup":
                    parts.append(inner)
                else:
                    parts.append(inner)
            elif tag == "a" and "_idFootnoteLink" in cls:
                fid = c.get("href", "").split("#")[-1]
                self.cited.add(fid)
                parts.append(f'<sup class="nr"><a id="{esc(c.get("id",""))}" href="#{esc(fid)}">{esc("".join(c.itertext()))}</a></sup>')
            elif tag == "a" and "_idFootnoteAnchor" in cls:
                back = c.get("href", "").split("#")[-1]
                parts.append(f'<a class="bk" href="#{esc(back)}">{esc("".join(c.itertext()))}</a>')
            elif tag == "br":
                parts.append("<br>")
            else:
                parts.append(self.inline(c))
            parts.append(self.text(c.tail))
        s = "".join(parts)
        s = s.replace("()", "").replace("[]", "")  # sisa kurungan nota kaki InDesign
        s = re.sub(r"\bsallall\b", SYM["\uf072"] if "\uf072" in SYM else "صَلَّى اللَّهُ عَلَيهِ وَسَلَّمَ", s)  # salah taip dalam teks
        s = re.sub(r"\((<sup class=\"nr\">.*?</sup>)\)", r"\1", s)
        return s.strip() if strip else s

    def walk(self, el, out):
        for c in el:
            tag = etree.QName(c).localname
            cls = c.get("class", "")
            first = cls.split()[0] if cls else ""
            if c.get("{http://www.idpf.org/2007/ops}type") == "toc":
                continue
            if tag in ("ol", "ul") and "_idFootnotes" not in cls and not c.xpath(".//*[local-name()='p']"):
                # senarai InDesign (li terus mengandungi teks)
                items = "".join(f"<li>{self.inline(li)}</li>" for li in c if etree.QName(li).localname == "li")
                start = next((li.get("value") for li in c if li.get("value")), None)
                st = f' start="{esc(start)}"' if start and start != "1" and tag == "ol" else ""
                out.append(f"<{tag}{st}>{items}</{tag}>")
                continue
            if tag == "p":
                if first.lower().startswith(("toc_", "toc-")):
                    continue
                body = self.inline(c)
                if self.melayu and first in AR_ONLY:
                    continue
                if self.melayu and re.search(r"[\u0600-\u06FF]", body) and not re.search(r"[A-Za-z]", re.sub(r"<[^>]+>", "", body)):
                    continue
                if not body or re.fullmatch(r"[-–—\s():.]*", re.sub(r"<[^>]+>", "", body)):
                    continue
                if first in BLOCK and re.sub(r"<[^>]+>", "", body).strip().lower() == "isi kandungan":
                    continue  # isi kandungan cetak; laman web ada senarai sendiri
                center = " c" if (self.p1_center and "ParaOverride-1" in cls) or any(x in self.center for x in cls.split()) else ""
                if first == "Basic-Paragraph" and not (self.bp_heading and any(x in self.center for x in cls.split())):
                    first = ""  # Basic-Paragraph tidak berpusat = perenggan biasa
                if first in BLOCK:
                    h = BLOCK[first]
                    body = re.sub(r"\s{2,}", " ", body)
                    if first == "Basic-Paragraph" and self._last_bp == len(out) - 1:
                        prev = out.pop()
                        hid0 = re.search(r'id="([^"]+)"', prev).group(1)
                        body = re.sub(r'^<h2 id="[^"]+">|</h2>$', "", prev) + " " + body
                        self.ids.discard(hid0)
                        if self.toc and self.toc[-1][1] == hid0:
                            self.toc.pop()
                    self._last_bp = len(out) if first == "Basic-Paragraph" else None
                    plain = re.sub(r"<[^>]+>", "", re.sub(r'<sup class="nr">.*?</sup>', "", body))
                    hid = slugify(plain)
                    n = 2
                    base = hid
                    while hid in self.ids:
                        hid = f"{base}-{n}"
                        n += 1
                    self.ids.add(hid)
                    if h in ("h2", "h3"):
                        self.toc.append((h, hid, html.unescape(plain)))
                    out.append(f'<{h} id="{hid}">{body}</{h}>')
                else:
                    k = PCLASS.get(first, "")
                    txt = re.sub(r"<[^>]+>", "", body)
                    if not k and re.match(r"Maksudnya\s*:", txt):
                        k = "tr"
                    if not k and re.search(r"[\u0600-\u06FF]", txt) and not re.search(r"[A-Za-z]", txt):
                        k = "ar"
                    if first in SERUAN:
                        body = f"<b><i>{body}</i></b>"
                    klass = (k + center).strip()
                    out.append(f'<p{f" class=\"{klass}\"" if klass else ""}>{body}</p>')
            elif tag == "section" and "_idFootnotes" in cls:
                items = []
                for li in c.iter("{%s}li" % NS["x"]):
                    if self.melayu and not re.search(r"[A-Za-z]", "".join(li.itertext())):
                        continue
                    if self.nota_dalam:
                        paras = [self.inline(p) for p in li if etree.QName(p).localname == "p"]
                        # nombor nota yang ditaip sendiri selepas nombor automatik ("1(1) Hadith ...")
                        paras = [re.sub(r'^(<a class="bk"[^>]*>[^<]*</a>)\s*\(\d+\)\s*', r"\1 ", x) for x in paras]
                        if li.get("id") and any(paras):
                            self.notes[li.get("id")] = [x for x in paras if x]
                        continue
                    inner = "".join(self.inline(p) for p in li if etree.QName(p).localname == "p")
                    items.append(f'<li id="{esc(li.get("id",""))}">{inner}</li>')
                if items:
                    out.append('<ol class="notes">' + "".join(items) + "</ol>")
            elif tag == "img":
                if "cover" in c.get("src", "").lower():
                    continue
                if re.search(r"تقديم|taqdim|takdim", c.get("src", ""), re.I):
                    continue
                self.images.append(c.get("src"))
                name = Path(c.get("src")).stem
                out.append(f'<figure><img src="{esc("g-" + str(len(self.images)) + ".jpg")}" alt="" loading="lazy"></figure>')
            elif tag == "table":
                rows = []
                for tr in c.iter("{%s}tr" % NS["x"]):
                    cells = "".join(f"<td>{''.join(self.inline(p) for p in td)}</td>" for td in tr if etree.QName(td).localname in ("td", "th"))
                    rows.append(f"<tr>{cells}</tr>")
                out.append('<div class="scroll"><table>' + "".join(rows) + "</table></div>")
            elif tag == "hr":
                continue
            else:
                self.walk(c, out)


def susun_fasal(blocks):
    """Halaman pembuka bab (\"FASAL 2 ...\") kadang-kadang bingkai teks berasingan yang InDesign letak di hujung
    cerita. Pindahkan setiap satu ke depan tajuk pertama dalam teks yang sepadan dengannya (ganti jika tajuk itu
    hanya penanda dalam kurungan, cth. "[CONTOH BIDAAH ZAMAN INI]")."""
    def plain(b):
        return html.unescape(re.sub(r"<[^>]+>", " ", b)).strip()

    def kata(t):
        return {w for w in re.findall(r"[a-z’']{4,}", t.lower())}

    bab = re.compile(r"(FASAL|BAB)\s+(\d+)\b\s*:?\s*(.*)", re.I)
    terapung = [i for i, b in enumerate(blocks)
                if b.startswith("<h2") and bab.match(plain(b))
                and (i + 1 == len(blocks) or blocks[i + 1].startswith("<h2"))]
    if not terapung:
        return blocks
    pindah = [blocks[i] for i in terapung]
    out = [b for i, b in enumerate(blocks) if i not in terapung]
    for h in pindah:
        tajuk = bab.match(plain(h)).group(3)
        k = kata(tajuk)
        mula = max((i for i, b in enumerate(out) if b.startswith("<h2") and bab.match(plain(b))
                    and int(bab.match(plain(b)).group(2)) < int(bab.match(plain(h)).group(2))), default=0)
        for i in range(mula + 1, len(out)):
            if not re.match(r"<h[3-5]", out[i]):
                continue
            t = plain(out[i])
            if re.fullmatch(r"\[.*\]", t) and kata(t) <= k:
                out[i] = h
                break
            kt = kata(t)
            if kt and len(kt & k) >= min(3, len(kt)) and len(kt & k) >= 0.8 * len(kt):
                out.insert(i, h)
                break
        else:
            out.append(h)
    return out


PANJANG = 700  # aksara: nota lebih panjang dilipat, ada butang "Baca penuh"


def sambung_baris(blocks):
    """Perenggan yang terputus di tengah ayat (teks Word dalam InDesign): cantumkan semula.
    - teks Arab yang tidak bermula dengan kurungan (﴿ « ») selepas perenggan Arab -> sambungan ayat/hadis
    - teks Melayu bermula huruf kecil selepas perenggan yang tidak berakhir dengan tanda noktah -> sambungan."""
    out = []
    pat = re.compile(r'<p( class="([^"]*)")?>(.*)</p>$', re.S)
    for b in blocks:
        m = pat.match(b)
        pm = pat.match(out[-1]) if out else None
        if m and pm:
            cls, body = (m.group(2) or "").split(), m.group(3)
            pcls, pbody = (pm.group(2) or "").split(), pm.group(3)
            txt = html.unescape(re.sub(r"<[^>]+>", "", body)).strip()
            ptxt = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r'<sup class="nr">.*?</sup>', "", pbody))).strip()
            if "ar" in cls and "ar" in pcls and txt and txt[0] not in "﴿«»":
                out[-1] = f'<p{pm.group(1) or ""}>{pbody} {body}</p>'
                continue
            if "ar" not in cls and "ar" not in pcls and re.match(r"[a-z]", txt) \
                    and not re.search(r"[.:!?”»\ufd3f]\W*$", ptxt):
                out[-1] = f'<p{pm.group(1) or ""}>{pbody} {body}</p>'
                continue
        out.append(b)
    return out


def sisip_nota(blocks, notes):
    """Letak setiap nota kaki terus selepas blok (perenggan/senarai) yang merujuknya."""
    out = []
    tunda = []  # rujukan nota dalam tajuk: nota diletak selepas perenggan pertama di bawah tajuk
    for b in blocks:
        out.append(b)
        fids = tunda + re.findall(r'<sup class="nr"><a [^>]*href="#([^"]+)"', b)
        if re.match(r"<h[2-5]", b):
            tunda = fids
            continue
        tunda = []
        for fid in fids:
            paras = notes.pop(fid, None)
            if not paras:
                continue
            m = re.match(r'\s*<a class="bk" href="#([^"]+)">([^<]*)</a>\s*', paras[0])
            back, num = (m.group(1), m.group(2).strip()) if m else ("", "")
            paras = [paras[0][m.end():] if m else paras[0]] + paras[1:]
            # baris dalam nota yang menyebut Abu Fairuz (cth. "-Faedah daripada Syeikh kami Abu Fairuz") dibuang
            paras = paras[:1] + [x for x in paras[1:] if not BUANG.search(html.unescape(re.sub(r"<[^>]+>", "", x)))]
            plain = html.unescape(re.sub(r"<[^>]+>", "", " ".join(paras)))
            lbl = re.match(r"\s*((?:<[bi]>)?)\s*catatan penterjemah\s*:\s*", paras[0], re.I)
            if lbl:
                paras[0] = lbl.group(1) + paras[0][lbl.end():]
                paras[0] = re.sub(r"^<([bi])></\1>\s*", "", paras[0])
            kind = "pjg" if lbl or len(plain) > 200 else "pdk"
            lipat = " lipat" if len(plain) > PANJANG else ""
            body = "".join(f"<p>{x}</p>" for x in paras if x.strip())
            head = (f'<a class="no" href="#{esc(back)}" aria-label="Kembali ke teks">{esc(num)}</a>'
                    + ('<span class="lb">Catatan Penterjemah</span>' if lbl else ""))
            btn = '<button class="bp" type="button" aria-expanded="false">Baca penuh</button>' if lipat else ""
            out.append(f'<aside class="nota {kind}{lipat}" id="{esc(fid)}"><div class="nh">{head}</div>'
                       f'<div class="nb">{body}</div>{btn}</aside>')
    for fid, paras in notes.items():  # nota tanpa rujukan (jarang): kekal di hujung
        out.append(f'<aside class="nota pdk" id="{esc(fid)}"><div class="nb">{"".join(f"<p>{x}</p>" for x in paras)}</div></aside>')
    return out


def ganti_bahagian(blocks, ganti):
    """Bahagian (h2 hingga h2 seterusnya) yang sudah ada dalam buku lain: kekalkan tajuk, ganti isinya dengan
    satu baris pautan. buku.json: "ganti": [{"tajuk": "Biografi Ringkas", "teks": "...", "pautan": "../slug/#id"}]."""
    def plain(b):
        return html.unescape(re.sub(r"<[^>]+>", "", b)).strip()
    out, skip = [], False
    for b in blocks:
        if b.startswith("<h2"):
            g = next((g for g in ganti if plain(b).lower().startswith(g["tajuk"].lower())), None)
            skip = bool(g)
            out.append(b)
            if g:
                out.append(f'<p class="pautan"><a href="{esc(g["pautan"])}">{esc(g["teks"])}</a></p>')
            continue
        if not skip:
            out.append(b)
    return out


def tajuk_toc(toc, blocks):
    """Tajuk h3 yang terus diikuti h4 (cth. "Kebatilan Pertama" + tajuk kecilnya): gabung dalam senarai isi."""
    sub = {}
    for i, b in enumerate(blocks[:-1]):
        m = re.match(r'<h3 id="([^"]+)">', b)
        if m and blocks[i + 1].startswith("<h4"):
            sub[m.group(1)] = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r'<sup class="nr">.*?</sup>', "", blocks[i + 1]))).strip()
    return [(h, i, f"{t}: {sub[i]}" if i in sub else t) for h, i, t in toc]


def pk(s):
    """Fon KFGQPC Hafs tiada glif koma/koma bertitik/tanda soal Arab yang betul (keluar bulatan)."""
    return re.sub("([\u060C\u061B\u061F])", r'<span class="pk">\1</span>', s)


def main(epub, slug, melayu=False, nota_dalam=False):
    z = zipfile.ZipFile(epub)
    names = z.namelist()
    opf_name = next(n for n in names if n.endswith(".opf"))
    opf = etree.fromstring(z.read(opf_name))
    base = str(Path(opf_name).parent)
    ons = {"o": "http://www.idpf.org/2007/opf"}
    manifest = {i.get("id"): i.get("href") for i in opf.findall(".//o:manifest/o:item", ons)}
    spine = [unquote(manifest[i.get("idref")]) for i in opf.findall(".//o:spine/o:itemref", ons)]
    css = "".join(z.read(n).decode("utf-8", "ignore") for n in names if n.endswith(".css"))
    conv = Conv(css, melayu, nota_dalam)
    out = []
    for href in spine:
        if "cover" in href.lower() or "toc" in href.lower():
            continue
        doc = etree.fromstring(z.read(f"{base}/{href}"))
        body = doc.find(".//x:body", NS)
        conv.walk(body, out)
    while out and out[0].startswith("<figure"):  # kulit hitam-putih di awal teks (kulit sudah ada di kepala halaman)
        out.pop(0)
    # halaman judul (tajuk, "Oleh:", nama) sebelum halaman hak cipta: sudah ada di kepala halaman
    plain0 = lambda b: html.unescape(re.sub(r"<[^>]+>", "", b)).strip()
    k = next((i for i, b in enumerate(out[:12]) if re.match(r"(©|cetakan|hak cipta)", plain0(b), re.I)), 0)
    if k and not any(x.startswith("<h") for x in out[:k]):
        out = out[k:]
    books = json.loads((ROOT / "site" / "data" / "buku.json").read_text("utf-8"))
    b = next((x for x in books if x["k"] == slug), {"t": slug})
    # baris "ISBN:" kosong dalam EPUB: isi daripada buku.json, atau buang
    out = [(f'<p><b>ISBN</b>: {esc(b["isbn"])}</p>' if b.get("isbn") else "")
           if re.fullmatch(r"ISBN\s*:?", plain0(x)) else x for x in out]
    out = [x for x in out if x]
    out = buang_taqdim(out)
    if b.get("ganti"):
        out = ganti_bahagian(out, b["ganti"])
    # tajuk bab berulang (halaman pembuka bab + tajuk di halaman isi): simpan yang pertama sahaja
    out = [x for i, x in enumerate(out)
           if not (i and re.match(r"<h[2-5]", x) and re.match(r"<h[2-5]", out[i - 1])
                   and plain0(re.sub(r"<[^>]+>", " ", x)).split() == plain0(re.sub(r"<[^>]+>", " ", out[i - 1])).split())]
    out = susun_fasal(out)
    out = sambung_baris(out)
    # nota yang perenggan rujukannya telah dibuang (cth. dalam taqdim) turut dibuang
    teks = "\n".join(out)
    conv.notes = {k: v for k, v in conv.notes.items() if k not in conv.cited or f'href="#{k}"' in teks}
    if nota_dalam:
        out = sisip_nota(out, conv.notes)
    conv.toc = tajuk_toc([t for t in conv.toc if any(f'id="{t[1]}"' in x for x in out)], out)

    dest = ROOT / "site" / "buku" / slug
    dest.mkdir(parents=True, exist_ok=True)
    for i, src in enumerate(conv.images, 1):
        if not any(f'src="g-{i}.jpg"' in x for x in out):
            continue
        p = str(Path(f"{base}/{href}").parent / src)
        p = str(Path(p))
        im = Image.open(io.BytesIO(z.read(p))).convert("RGB")
        im.thumbnail((1000, 1600))
        im.save(dest / f"g-{i}.jpg", quality=82)
    ci = opf.find(".//o:manifest/o:item[@properties='cover-image']", ons)
    cover = f"{base}/{unquote(ci.get('href'))}" if ci is not None else None
    if cover not in names:
        cover = next((n for n in names if re.search(r"cover.*\.(jpe?g|png)$", n, re.I)), None)
    if cover:
        im = Image.open(io.BytesIO(z.read(cover))).convert("RGB")
        im.thumbnail((600, 900))
        im.save(dest / "kulit.jpg", quality=84)
    meta = "".join(f"<dt>{lbl}</dt><dd>{esc(str(b[k]))}</dd>" for k, lbl in
                   (("pengarang", "Pengarang"), ("penterjemah", "Terjemahan"), ("tahun", "Terbit"), ("isbn", "ISBN")) if b.get(k))
    toc = "".join(f'<li class="{h}"><a href="#{i}">{esc(t)}</a></li>' for h, i, t in conv.toc)
    page = (ROOT / "scripts" / "book_template.html").read_text("utf-8")
    for k, v in {
        "{TITLE}": esc(b["t"]),
        "{DESC}": esc(b.get("sinopsis") or f"Baca {b['t']} secara percuma."),
        "{AR}": f'<div class="ar">{pk(esc(b["asal"]))}</div>' if b.get("asal") else "",
        "{META}": meta, "{TOC}": toc,
        # fon KFGQPC Hafs tiada glif koma/koma bertitik/tanda soal Arab yang betul (keluar bulatan)
        "{BODY}": pk("\n".join(out)),
    }.items():
        page = page.replace(k, v)
    (dest / "index.html").write_text(page, "utf-8")
    print(f"{len(out)} blok, {len(conv.toc)} tajuk, {len(conv.images)} gambar → {dest}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--melayu" in sys.argv[3:], "--nota-dalam" in sys.argv[3:])
