#!/usr/bin/env python3
"""Tukar PDF cetak InDesign (tanpa fail asal/EPUB) kepada halaman bacaan web site/buku/SLUG/.

Guna:  python3 -I scripts/pdf2web.py BUKU.pdf SLUG [--kulit KULIT.jpg] [--mula N]

Untuk buku dwibahasa yang hanya ada PDF (fail InDesign hilang). Teks Melayu diambil terus
daripada PDF (fon Linux Libertine); teks Arab (BahijLotus, KFGQPC) dibuang kerana laman web
hanya memaparkan terjemahan Melayu. Tajuk bab = LinLibertineB 20pt, nota kaki = 13pt di bawah
halaman (bermula "N<tab>"), rujukan nota = digit superskrip. Nota diletak terus selepas
perenggan yang merujuknya (sama seperti epub2web.py --nota-dalam).
--mula N: halaman pertama teks (selepas halaman hak cipta & isi kandungan cetak).
"""
import html
import re
import sys
from pathlib import Path

import pymupdf
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import epub2web as E  # noqa: E402

ROOT = E.ROOT
HEAD_Y = 55          # pengepala berjalan & nombor halaman di atas garis ini
END = re.compile(r"[.!?:;”»]\s*$")


def latin(font):
    return "LinLibertine" in font


def style(font):
    f = font.split("+")[-1]
    return {"LinLibertineB": "b", "LinLibertineZ": "b", "LinLibertineI": "i", "LinLibertineZI": "i"}.get(f, "")


def page_items(page, pno):
    """Senarai item halaman ikut kedudukan menegak: ('h2', teks) | ('ar',) | ('line', spans, size) | ('fn', spans)."""
    spans, ar = [], []
    for b in page.get_text("dict")["blocks"]:
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            for s in l["spans"]:
                y = s["origin"][1]
                if y < HEAD_Y or not s["text"]:
                    continue
                f = s["font"]
                if latin(f) or ("Quran" in f and s["size"] < 20):
                    spans.append(s)
                elif s["text"].strip() and s["size"] > 5:
                    ar.append(y)
    # kumpul span kepada baris ikut garis dasar
    rows = {}
    for s in spans:
        base = s["origin"][1]
        if s["flags"] & 1:  # superskrip: baseline lebih tinggi, cari baris terdekat di bawahnya
            base += 4
        key = next((k for k in rows if abs(k - base) < 6), base)
        rows.setdefault(key, []).append(s)
    items = []
    for y, ss in rows.items():
        ss.sort(key=lambda s: s["origin"][0])
        main = [s for s in ss if not s["flags"] & 1 and latin(s["font"]) and s["text"].strip()]
        if not main:
            continue
        size = max(round(s["size"]) for s in main)
        bold20 = any(s["font"].endswith("LinLibertineB") and size >= 19 for s in main)
        if bold20:
            items.append((y, ("h2", "".join(s["text"] for s in ss).strip())))
        elif 12.5 <= size <= 13.5:
            items.append((y, ("fn", ss, size)))
        else:
            items.append((y, ("line", ss, size, min(s["bbox"][0] for s in main), max(s["bbox"][2] for s in main))))
    # blok Arab: satu penanda bagi setiap kumpulan baris Arab berturutan
    for y in sorted(ar):
        items.append((y, ("ar",)))
    items.sort(key=lambda t: t[0])
    out, prev = [], None
    for y, it in items:
        if it[0] == "ar" and prev and prev[1][0] == "ar":
            continue
        out.append((y, it))
        prev = (y, it)
    return out


class Builder:
    def __init__(self):
        self.blocks = []      # (jenis, data)
        self.notes = {}       # fid -> [perenggan html]
        self.cur = None       # perenggan semasa: dict(parts, y, size, page)
        self.fn_cur = None
        self.nseq = 0
        self.page_fn = {}     # nombor nota pada halaman ini -> fid

    def flush(self):
        if self.cur:
            self.blocks.append(("p", self.cur))
        self.cur = None

    def spans_html(self, ss, page, notes=False):
        """Tukar span satu baris kepada HTML (dengan gaya & rujukan nota)."""
        out = []
        for s in ss:
            t = s["text"].replace("\xad", "­")
            if "Quran" in s["font"]:
                t = t.replace("[", "[").replace("]", "]")
            if s["flags"] & 1 and not notes:
                n = t.strip()
                if n.isdigit():
                    fid = self.page_fn.setdefault(n, f"p{page}-{n}")
                    out.append(("ref", fid))
                continue
            out.append((style(s["font"]), t))
        return out

    def add_line(self, parts, y, size, page, x, right):
        text = "".join(t for k, t in parts if k != "ref")
        newpar = (self.cur is None
                  or self.cur["page"] == page and y - self.cur["y"] > size * 1.85
                  or self.cur["page"] != page and END.search(self.cur["plain"]) is not None
                  or re.match(r"\s*\d+\)\t", text)
                  or self.cur["size"] != size
                  or self.cur["page"] == page and self.cur["right"] < 360
                  or size <= 11.5 and parts and parts[0][0] == "b")
        if newpar:
            self.flush()
            self.cur = {"parts": [], "plain": "", "y": y, "size": size, "page": page, "right": 999}
        else:
            self.join(self.cur, text)
        self.cur["parts"] += parts
        self.cur["plain"] = (self.cur["plain"] + text)
        self.cur["y"] = y
        self.cur["page"] = page
        self.cur["right"] = right

    @staticmethod
    def join(cur, nxt=""):
        """Sambung baris: tanda sempang di hujung baris."""
        p = cur["parts"]
        # cari bahagian teks terakhir
        i = next((j for j in range(len(p) - 1, -1, -1) if p[j][0] != "ref"), None)
        if i is None:
            return
        k, t = p[i]
        t = t.rstrip(" \t")
        if t.endswith("­"):
            p[i] = (k, t[:-1])
            return
        if t.endswith("-") and len(t) > 1 and t[-2].isalpha():
            # "-semoga Allah merahmatinya-" ialah sisipan; sempang penutup perlu ruang selepasnya
            plain = cur["plain"].rstrip()
            a = re.findall(r"[\w’']+", plain)[-1].lower() if re.search(r"\w", plain) else ""
            b = (re.findall(r"[\w’']+", nxt) or [""])[0].lower()
            # gandaan ("hamba-" + "hamba-Nya", "ketergesa-" + "gesaan") atau awalan "al-": sambung tanpa ruang
            if a and b and (a in ("al", "ibn", "abu", "umm") or b.startswith(a[:4])
                                 or any(b.startswith(a[-n:]) for n in range(3, len(a) + 1))):
                p[i] = (k, t)
                return
            opens = len(re.findall(r"(?:^|\s)-\w", plain))
            closes = len(re.findall(r"\w-(?=[\s.,:;)\]]|$)", plain))
            if opens >= closes:   # sempang penutup sisipan (sudah dikira dalam closes)
                p[i] = (k, t + " ")
            else:
                p[i] = (k, t)     # perkataan bersempang dipecah baris: "hamba-" + "hamba-Nya"
            return
        p[i] = (k, t + " ")
        if p[-1][0] == "ref":
            p.append(("", " "))

    def add_fn(self, ss, page):
        parts = self.spans_html(ss, page, notes=True)
        text = "".join(t for k, t in parts)
        m = re.match(r"\s*(\d+)\s*\t\s*", text)
        if m:
            fid = self.page_fn.get(m.group(1)) or f"p{page}-{m.group(1)}"
            self.fn_cur = {"fid": fid, "parts": [], "plain": ""}
            self.notes[fid] = self.fn_cur
            # buang nombor di depan
            cut = m.end()
            newparts, pos = [], 0
            for k, t in parts:
                if pos + len(t) <= cut:
                    pos += len(t)
                    continue
                newparts.append((k, t[max(0, cut - pos):]))
                pos += len(t)
            parts, text = newparts, text[cut:]
        elif self.fn_cur is None:
            return
        else:
            self.join(self.fn_cur, text)
        self.fn_cur["parts"] += parts
        self.fn_cur["plain"] += text


def render(parts):
    out, cur, buf = [], "", []

    def close():
        if buf:
            s = E.esc("".join(buf))
            s = re.sub(r"[ \t]{2,}", " ", s.replace("\t", " "))
            out.append(f"<{cur}>{s}</{cur}>" if cur else s)
            buf.clear()
    for k, t in parts:
        if k == "ref":
            close()
            out.append(("REF", t))
            continue
        if k != cur:
            close()
            cur = k
        buf.append(t)
    close()
    # rapikan: ruang dalam tag gaya dipindah ke luar
    res = []
    for x in out:
        res.append(x)
    return res


def main(pdf, slug, kulit=None, mula=1):
    doc = pymupdf.open(pdf)
    bd = Builder()
    for pno in range(mula, doc.page_count + 1):
        bd.page_fn = {}
        if "KANDUNGAN" in doc[pno - 1].get_text():  # isi kandungan cetak; laman web ada senarai sendiri
            continue
        for y, it in page_items(doc[pno - 1], pno):
            if it[0] == "h2":
                bd.flush()
                if bd.blocks and bd.blocks[-1][0] == "h2":  # tajuk dua baris
                    bd.blocks[-1] = ("h2", bd.blocks[-1][1] + " " + it[1])
                else:
                    bd.blocks.append(("h2", it[1]))
            elif it[0] == "ar":
                bd.flush()
            elif it[0] == "line":
                parts = bd.spans_html(it[1], pno)
                if not "".join(t for k, t in parts if k != "ref").strip():
                    continue
                bd.add_line(parts, y, it[2], pno, it[3], it[4])
            elif it[0] == "fn":
                bd.add_fn(it[1], pno)
        bd.fn_cur = None
    bd.flush()

    # nombor nota berturutan untuk seluruh buku
    order, seen = [], set()
    for kind, d in bd.blocks:
        if kind == "p":
            for k, t in d["parts"]:
                if k == "ref" and t not in seen:
                    seen.add(t)
                    order.append(t)
    num = {fid: i for i, fid in enumerate(order, 1)}

    out, toc, ids = [], [], set()
    for kind, d in bd.blocks:
        if kind == "h2":
            title = re.sub(r"(^|[\s-])(\w)", lambda m: m.group(1) + m.group(2).upper(), d.strip().lower())
            title = re.sub(r"\b(Dan|Itu|Yang|Di|Ke|Daripada)\b", lambda m: m.group(1).lower(), title)
            hid = E.slugify(title)
            while hid in ids:
                hid += "-2"
            ids.add(hid)
            toc.append(("h2", hid, title))
            out.append(f'<h2 id="{hid}">{E.esc(title)}</h2>')
            continue
        html_parts = []
        for x in render(d["parts"]):
            if isinstance(x, tuple):
                fid = x[1]
                if fid in bd.notes and fid in num:
                    n = num[fid]
                    html_parts.append(f'<sup class="nr"><a id="r{n}" href="#n{n}">{n}</a></sup>')
            else:
                html_parts.append(x)
        body = "".join(html_parts).strip()
        body = re.sub(r"\s+(<sup)", r"\1", body)
        body = re.sub(r"\s+(</[bi]>)(<sup)", r"\1\2", body)
        body = re.sub(r"\s+(</[bi]>)", r"\1 ", body).replace("  ", " ")
        body = re.sub(r"^(\d+)\)\s*", r"<b>\1)</b> ", body)
        if body:
            out.append(f"<p>{body}</p>")

    notes = {}
    for fid, n in num.items():
        fn = bd.notes.get(fid)
        if not fn:
            continue
        txt = "".join(render_plain(fn["parts"]))
        notes[f"n{n}"] = [f'<a class="bk" href="#r{n}">{n}</a> ' + txt.strip()]
    missing = [fid for fid in bd.notes if fid not in num]
    if missing:
        print("AMARAN: nota tanpa rujukan:", missing, file=sys.stderr)
    out = E.buang_taqdim(out)
    out = E.sisip_nota(out, notes)
    return out, toc


def render_plain(parts):
    return [x for x in render(parts) if not isinstance(x, tuple)]


def write(out, toc, slug, kulit):
    books = E.json.loads((ROOT / "site" / "data" / "buku.json").read_text("utf-8"))
    b = next((x for x in books if x["k"] == slug), {"t": slug})
    dest = ROOT / "site" / "buku" / slug
    dest.mkdir(parents=True, exist_ok=True)
    if kulit:
        im = Image.open(kulit).convert("RGB")
        im.thumbnail((600, 900))
        im.save(dest / "kulit.jpg", quality=84)
    meta = "".join(f"<dt>{lbl}</dt><dd>{E.esc(str(b[k]))}</dd>" for k, lbl in
                   (("pengarang", "Pengarang"), ("penterjemah", "Terjemahan"), ("tahun", "Terbit"), ("isbn", "ISBN")) if b.get(k))
    tochtml = "".join(f'<li class="{h}"><a href="#{i}">{E.esc(t)}</a></li>' for h, i, t in toc)
    page = (ROOT / "scripts" / "book_template.html").read_text("utf-8")
    for k, v in {
        "{TITLE}": E.esc(b["t"]),
        "{DESC}": E.esc(b.get("sinopsis") or f"Baca {b['t']} secara percuma."),
        "{AR}": f'<div class="ar">{E.esc(b["asal"])}</div>' if b.get("asal") else "",
        "{META}": meta, "{TOC}": tochtml,
        "{BODY}": "\n".join(out),
    }.items():
        page = page.replace(k, v)
    (dest / "index.html").write_text(page, "utf-8")
    print(f"{len(out)} blok, {len(toc)} tajuk → {dest}")


if __name__ == "__main__":
    a = sys.argv[1:]
    kulit = a[a.index("--kulit") + 1] if "--kulit" in a else None
    mula = int(a[a.index("--mula") + 1]) if "--mula" in a else 1
    out, toc = main(a[0], a[1], kulit, mula)
    write(out, toc, a[1], kulit)
