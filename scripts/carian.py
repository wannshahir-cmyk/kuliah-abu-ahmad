#!/usr/bin/env python3
"""Bina indeks carian untuk buku terjemahan.

Dijalankan oleh pages.yml sebelum laman diterbitkan:

    python3 scripts/carian.py site

Untuk setiap buku dalam site/data/buku.json yang ada versi web (medan "baca"):
  * setiap perenggan / tajuk / nota kaki teks Melayu diberi id (c1, c2, ...)
    supaya hasil carian boleh membawa pengunjung tepat ke perenggan itu;
  * sedikit CSS dan JS ditambah supaya perenggan sasaran diserlahkan dan
    nota panjang yang dilipat dibuka secara automatik;
  * teksnya dikumpul ke dalam site/data/carian.json.

Teks Arab (p.ar) tidak dimasukkan. Halaman hak cipta (sebelum tajuk pertama)
juga tidak dimasukkan. Skrip ini selamat dijalankan berulang kali.
"""
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

BLOK = {"p", "li", "h2", "h3", "h4", "h5", "td"}
TAJUK = {"h2", "h3", "h4", "h5"}
KOSONG = {"br", "img", "hr", "wbr", "input", "meta", "link", "source"}
PENANDA = "<!-- carian -->"
TAMBAHAN = PENANDA + """
<style>.cr-on{background:light-dark(#f2e6c4,#1d3a2e);border-radius:6px;box-shadow:0 0 0 6px light-dark(#f2e6c4,#1d3a2e)}</style>
<script>{const f=()=>{const h=decodeURIComponent(location.hash.slice(1));const e=h&&document.getElementById(h);if(!e||!e.matches('article :is(p,li,h2,h3,h4,h5,td)'))return;document.querySelectorAll('.cr-on').forEach(x=>x.classList.remove('cr-on'));if(/^c\\d+$/.test(h))e.classList.add('cr-on');const n=e.closest('.nota.lipat');if(n&&!n.classList.contains('buka')){const b=n.querySelector('.bp');if(b)b.click();else n.classList.add('buka')}const d=e.closest('details');if(d)d.open=true;if(!m){let u=0;['wheel','touchstart','keydown','mousedown'].forEach(t=>addEventListener(t,()=>u=1,{once:true,passive:true}));const g=()=>{if(!u)e.scrollIntoView({block:/^H/.test(e.tagName)?'start':'center',behavior:'instant'})};requestAnimationFrame(g);if(document.readyState!=='complete')addEventListener('load',()=>setTimeout(g,60),{once:true});document.fonts.ready.then(()=>requestAnimationFrame(g))}m=0};let m=(performance.getEntriesByType('navigation')[0]||{}).type==='reload';addEventListener('hashchange',()=>{m=0;f()});if(document.readyState==='loading')addEventListener('DOMContentLoaded',f);else f()}</script>
"""


def kelas(attrs):
    return (dict(attrs).get("class") or "").split()


class Pengurai(HTMLParser):
    def __init__(self, src):
        super().__init__(convert_charrefs=True)
        self.src = src
        self.baris = [0]
        for m in re.finditer("\n", src):
            self.baris.append(m.end())
        self.tumpuk = []          # (tag, abaikan?)
        self.artikel = 0
        self.blok = None          # dict blok semasa
        self.abai = 0             # kedalaman kandungan yang diabaikan
        self.hasil = []           # blok siap
        self.sisip = []           # (offset, teks) untuk id baharu
        self.n = 0
        self.ada_id = set(re.findall(r'\sid="([^"]+)"', src))

    def ofset(self):
        l, c = self.getpos()
        return self.baris[l - 1] + c

    def id_baru(self):
        while True:
            self.n += 1
            i = f"c{self.n}"
            if i not in self.ada_id:
                self.ada_id.add(i)
                return i

    def handle_starttag(self, tag, attrs):
        k = kelas(attrs)
        if tag in KOSONG:
            if self.blok is not None and not self.abai:
                self.blok["teks"].append(" ")
            return
        abai = False
        if tag == "article":
            self.artikel += 1
        if self.blok is not None:
            if self.abai or (tag == "sup") or (tag == "a" and "bk" in k) or "ar" in k:
                abai = True
                self.abai += 1
        elif self.artikel and tag in BLOK and "ar" not in k:
            d = dict(attrs)
            i = d.get("id")
            if not i:
                i = self.id_baru()
                st = self.get_starttag_text()
                o = self.ofset() + 1 + len(tag)
                self.sisip.append((o, f' id="{i}"'))
                assert self.src[self.ofset():self.ofset() + len(st)] == st
            self.blok = {"tag": tag, "id": i, "teks": [], "aras": len(self.tumpuk)}
        self.tumpuk.append((tag, abai, "no" in k))

    def handle_startendtag(self, tag, attrs):
        if tag in KOSONG and self.blok is not None and not self.abai:
            self.blok["teks"].append(" ")

    def handle_endtag(self, tag):
        if tag in KOSONG:
            return
        # cari padanan terdekat (HTML kita kemas, tetapi berjaga-jaga)
        for j in range(len(self.tumpuk) - 1, -1, -1):
            if self.tumpuk[j][0] == tag:
                break
        else:
            return
        while len(self.tumpuk) > j:
            t, abai, no = self.tumpuk.pop()
            if abai:
                self.abai -= 1
            if no and self.blok is not None:
                self.blok["teks"].append(" ")
            if t == "article":
                self.artikel -= 1
            if self.blok is not None and len(self.tumpuk) == self.blok["aras"]:
                teks = re.sub(r"\s+", " ", "".join(self.blok["teks"])).replace("­", "").strip()
                if teks:
                    self.hasil.append((self.blok["tag"], self.blok["id"], teks))
                self.blok = None

    def handle_data(self, data):
        if self.blok is not None and not self.abai:
            self.blok["teks"].append(data)


def proses(fail):
    src = fail.read_text(encoding="utf-8")
    p = Pengurai(src)
    p.feed(src)
    p.close()
    out = src
    for o, t in sorted(p.sisip, reverse=True):
        out = out[:o] + t + out[o:]
    if PENANDA not in out:
        out = out.replace("</body>", TAMBAHAN + "</body>", 1)
    if out != src:
        fail.write_text(out, encoding="utf-8")
    return p.hasil


def main(akar):
    akar = Path(akar)
    buku = json.loads((akar / "data/buku.json").read_text(encoding="utf-8"))
    B, R = [], []
    for b in buku:
        u = b.get("baca") or ""
        if b.get("st") != "terbit" or not re.fullmatch(r"buku/[\w-]+/", u):
            continue
        fail = akar / u / "index.html"
        if not fail.exists():
            continue
        blok = proses(fail)
        if any(t in TAJUK for t, _, _ in blok):
            while blok and blok[0][0] not in TAJUK:   # buang halaman hak cipta
                blok.pop(0)
        bi = len(B)
        tajuk, h2 = [], ""
        hi = -1
        for t, i, teks in blok:
            if t in TAJUK:
                if t == "h2":
                    h2 = teks
                    nama = teks
                else:
                    nama = f"{h2} › {teks}" if h2 and h2 != teks else teks
                tajuk.append(nama)
                hi = len(tajuk) - 1
            R.append([bi, hi, i, teks])
        B.append({"k": b["k"], "t": b["t"], "u": u, "h": tajuk})
    (akar / "data/carian.json").write_text(
        json.dumps({"b": B, "r": R}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    print(f"carian: {len(B)} buku, {len(R)} perenggan")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "site")
