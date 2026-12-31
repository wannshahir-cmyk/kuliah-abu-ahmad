"""Salin rakaman kuliah baharu dari saluran Telegram ke Archive.org,
kemudian kemas kini site/data/kuliah.json.

Dijalankan oleh GitHub Actions (.github/workflows/sync.yml).
Rahsia yang diperlukan (GitHub > Settings > Secrets and variables > Actions):
  TG_API_ID, TG_API_HASH, TG_SESSION   - dari my.telegram.org dan scripts/login.py
  IA_ACCESS, IA_SECRET                 - dari https://archive.org/account/s3.php
"""

import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from telethon import TelegramClient
from telethon.sessions import StringSession

ROOT = Path(__file__).resolve().parent.parent
KULIAH = ROOT / "site" / "data" / "kuliah.json"
SIRI = ROOT / "site" / "data" / "siri.json"
STATE = ROOT / "scripts" / "state.json"

CHANNEL = os.environ.get("TG_CHANNEL", "kuliahabuahmad")
IA_PREFIX = os.environ.get("IA_PREFIX", "kuliahabuahmad")
MAX_ITEMS = int(os.environ.get("MAX_ITEMS") or 3)
PAUSE = int(os.environ.get("PAUSE") or 240)  # saat antara muat naik (Archive.org menyekat jika terlalu laju)
REFRESH = int(os.environ.get("REFRESH") or 40)  # semak semula kapsyen N kuliah terakhir
BITRATE = os.environ.get("BITRATE", "64k")
DRY_RUN = os.environ.get("DRY_RUN") == "1"
MYT = timezone(timedelta(hours=8))

EMOJI = {
    "🎙": "tajuk",
    "📎": "hal",
    "📕": "bab",
    "🖋": "pengarang",
    "📍": "tempat",
    "🗓": "tarikh",
}


def load(path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        return default


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")


def strip_vs(s):
    return s.replace("️", "").strip()


def parse_caption(text, posted):
    """Baca kapsyen gaya:
    Rakaman Kuliah: Fiqah
    🎙 Misk al-Khitam, Syarh 'Umdat al-Ahkam
    📎 Hal. 370-372
    📕 Kitab Solat
    🖋 Syeikh Zayid bin Hasan al-Wusabi
    📍 Masjid Al-Hakam, Kok Kelang
    🗓 Rabu 9/12/2026
    #fiqah #miskul_khitam ...
    """
    text = text or ""
    out = {"bidang": "", "tags": []}
    for raw in text.splitlines():
        line = strip_vs(raw)
        if not line:
            continue
        m = re.match(r"rakaman kuliah\s*:\s*(.+)", line, re.I)
        if m:
            out["bidang"] = m.group(1).strip()
            continue
        for emo, key in EMOJI.items():
            if line.startswith(emo):
                out[key] = line[len(emo):].strip(" :-–")
                break
    out["tags"] = sorted(set(t.lower() for t in re.findall(r"#(\w+)", text)))

    d = None
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", out.get("tarikh", ""))
    if m:
        try:
            d = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            d = None
    if d is None:
        d = posted.astimezone(MYT)
    out["d"] = d.strftime("%Y-%m-%d")
    out.pop("tarikh", None)
    if not out.get("tajuk"):
        first = next((strip_vs(l) for l in text.splitlines() if strip_vs(l) and not strip_vs(l).startswith("#")), "")
        out["tajuk"] = first[:120] or "Rakaman kuliah"
    return out


def match_series(info, siri):
    """Tentukan siri kuliah.

    1. Tag sepadan DAN tempat sepadan (medan "di": nama tempat atau tag
       khas seperti riyadh_assalihin2), supaya kitab yang sama dibaca di
       dua masjid masuk ke bahagian masing-masing.
    2. Tag sepadan sahaja (siri tanpa "di" dahulu).
    3. Kata kunci dalam bidang/tajuk.
    """
    tags = set(info.get("tags", []))
    hay = " ".join([info.get("bidang", ""), info.get("tajuk", "")]).lower()
    place = " ".join([info.get("tempat", "")] + [t.replace("_", " ") for t in sorted(tags)]).lower()

    def tag_hit(s):
        return bool(tags & set(t.lower() for t in s.get("tags", [])))

    for s in siri:
        if s.get("di") and tag_hit(s) and any(p.lower() in place for p in s["di"]):
            return s["k"]
    for s in sorted(siri, key=lambda s: bool(s.get("di"))):
        if tag_hit(s):
            return s["k"]
    for s in siri:
        if any(k.lower() in hay for k in s.get("kata", [])):
            return s["k"]
    return "lain"


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s[:60] or "kuliah"


def link_of(mid):
    return f"https://t.me/{CHANNEL}/{mid}"


def is_audio(msg):
    f = msg.file
    if not f:
        return False
    mime = (f.mime_type or "").lower()
    return bool(msg.audio or msg.voice or mime.startswith("audio/") or (f.ext or "").lower() in (".mp3", ".m4a", ".ogg", ".opus", ".wav", ".aac"))


def compress(src, dst):
    subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", src,
         "-vn", "-ac", "1", "-ar", "44100", "-b:a", BITRATE, "-map_metadata", "-1", dst],
        check=True,
    )
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", dst],
        capture_output=True, text=True, check=True,
    )
    return round(float(r.stdout.strip() or 0) / 60)


def upload(ident, path, fname, info, msg_link):
    import internetarchive as ia

    md = {
        "mediatype": "audio",
        "collection": "opensource_audio",
        "title": f"{info['tajuk']} ({info['d']})",
        "creator": "Abu Ahmad Wan Shahir",
        "date": info["d"],
        "language": "may",
        "subject": ["kuliah", "Abu Ahmad"] + info.get("tags", [])[:8],
        "description": f"Rakaman kuliah Abu Ahmad. Sumber: {msg_link}",
    }
    r = ia.upload(
        ident,
        files={fname: str(path)},
        metadata=md,
        access_key=os.environ["IA_ACCESS"],
        secret_key=os.environ["IA_SECRET"],
        retries=8,
        retries_sleep=30,
        verbose=False,
    )
    for resp in r:
        resp.raise_for_status()


class SlowDown(Exception):
    pass


async def download(client, m, path):
    """Muat turun audio dari Telegram. Jika cara biasa gagal, cuba sekali lagi
    dengan cebisan lebih kecil. Pulangkan None jika kedua-duanya gagal."""
    try:
        return await client.download_media(m, file=path)
    except Exception as e:  # noqa: BLE001
        print(f"   muat turun gagal ({type(e).__name__}); cuba cara kedua…", flush=True)
    try:
        await client.download_file(m.media.document, path, part_size_kb=128)
        return path
    except Exception as e:  # noqa: BLE001
        print(f"   cara kedua pun gagal ({type(e).__name__}).", flush=True)
        return None


def safe_upload(*a):
    """Muat naik; jika Archive.org minta perlahan, berhenti dengan baik untuk larian ini."""
    try:
        upload(*a)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        transient = type(e).__name__ in ("ReadTimeout", "ConnectTimeout", "ConnectionError", "Timeout")
        if transient or "Slow Down" in msg or "reduce your request rate" in msg or "spam" in msg.lower():
            raise SlowDown() from None
        # jangan cetak mesej penuh (boleh mengandungi emel akaun)
        raise RuntimeError(f"Muat naik gagal: {type(e).__name__}") from None


async def main():
    client = TelegramClient(
        StringSession(os.environ["TG_SESSION"]),
        int(os.environ["TG_API_ID"]),
        os.environ["TG_API_HASH"],
    )
    await client.start()
    siri = load(SIRI, [])
    kuliah = load(KULIAH, [])
    state = load(STATE, {"last_id": 0})
    by_id = {k["id"]: k for k in kuliah}
    changed = False

    # 0. Susun semula semua kuliah ikut siri.json terkini (tanpa rangkaian).
    for k in by_id.values():
        s = match_series(k, siri)
        if k.get("s") != s:
            k["s"] = s
            changed = True

    # 1. Kemas kini kapsyen yang telah disunting di Telegram.
    recent = sorted(by_id)[-REFRESH:]
    if recent:
        msgs = await client.get_messages(CHANNEL, ids=recent)
        for m in msgs:
            if not m:
                continue
            k = by_id[m.id]
            info = parse_caption(m.message, m.date)
            new = {**k, **info, "s": match_series(info, siri)}
            if new != k:
                by_id[m.id] = new
                changed = True
                print(f"kemas kini kapsyen #{m.id}")

    # 2. Rakaman yang pernah dilangkau tetapi kemudian disunting di Telegram
    #    (contohnya media diganti dengan "Change media"): cuba sekali lagi.
    langkau = state.setdefault("langkau", {})
    cuba = state.setdefault("langkau_cuba", {})
    ulang = []
    if langkau:
        for m in await client.get_messages(CHANNEL, ids=[int(i) for i in langkau]):
            if not m or not is_audio(m) or not m.edit_date or m.id in by_id:
                continue
            if m.edit_date.timestamp() > cuba.get(str(m.id), 0):
                ulang.append(m)

    async def giliran():
        for m in ulang:
            yield m, True
        async for m in client.iter_messages(CHANNEL, min_id=state["last_id"], reverse=True):
            yield m, False

    def maju(mid):
        state["last_id"] = max(state["last_id"], mid)

    # 3. Rakaman baharu (paling lama dahulu).
    done = 0
    fails = 0
    async for m, semula in giliran():
        if done >= MAX_ITEMS:
            break
        if not is_audio(m) or m.id in by_id:
            if not semula:
                maju(m.id)
            continue
        if done:
            print(f"   rehat {PAUSE} saat…", flush=True)
            await asyncio.sleep(PAUSE)
        info = parse_caption(m.message, m.date)
        link = f"https://t.me/{CHANNEL}/{m.id}"
        ident = f"{IA_PREFIX}-{m.id}"
        fname = f"{info['d']}-{slug(info['tajuk'] + ' ' + info.get('hal', ''))}.mp3"
        print(f"#{m.id}: {info['tajuk']} ({info['d']}) → {ident}/{fname}"
              + ("  [cuba semula, media disunting]" if semula else ""), flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            src = await download(client, m, os.path.join(tmp, "asal"))
            out = Path(tmp) / fname
            try:
                if not src:
                    raise RuntimeError("tiada fail")
                minit = compress(src, str(out))
            except Exception:  # noqa: BLE001
                if semula:
                    # Masih gagal: tunggu sehingga disunting lagi.
                    cuba[str(m.id)] = m.edit_date.timestamp()
                    save(STATE, state)
                    print(f"   #{m.id} masih tidak dapat dimuat turun.", flush=True)
                    continue
                if fails:
                    # Dua gagal dalam satu larian: mungkin Telegram sendiri bermasalah.
                    # Berhenti dan cuba lagi nanti, jangan langkau lebih banyak.
                    print("   Telegram bermasalah. Berhenti dahulu; sambung pada larian seterusnya.", flush=True)
                    break
                fails += 1
                # Jangan biar satu fail rosak menahan semua rakaman lain.
                langkau[str(m.id)] = f"{info['tajuk']} ({info['d']})"
                maju(m.id)
                save(STATE, state)
                print(f"   LANGKAU #{m.id}: tidak dapat dimuat turun dari Telegram. "
                      f"Teruskan ke rakaman seterusnya.", flush=True)
                continue
            mb = out.stat().st_size / 1e6
            print(f"   {minit} min, {mb:.1f} MB", flush=True)
            if not DRY_RUN:
                try:
                    safe_upload(ident, out, fname, info, link)
                except SlowDown:
                    print("Archive.org lambat atau minta perlahan. Berhenti dahulu; sambung pada larian seterusnya.", flush=True)
                    break
        by_id[m.id] = {
            "id": m.id,
            **info,
            "s": match_series(info, siri),
            "minit": minit,
            "audio": f"https://archive.org/download/{ident}/{fname}",
            "tg": link,
        }
        if semula:
            langkau.pop(str(m.id), None)
            cuba.pop(str(m.id), None)
        else:
            maju(m.id)
        changed = True
        done += 1
        # simpan selepas setiap kuliah supaya kerja tidak hilang jika terhenti
        save(KULIAH, sorted(by_id.values(), key=lambda k: (k["d"], k["id"]), reverse=True))
        save(STATE, state)

    if not langkau:
        state.pop("langkau", None)
    if not cuba:
        state.pop("langkau_cuba", None)
    save(STATE, state)
    if state.get("langkau"):
        print("Rakaman yang dilangkau (ganti media di Telegram untuk cuba semula):")
        for mid, t in state["langkau"].items():
            print(f"   {link_of(mid)}  {t}")
    if changed:
        save(KULIAH, sorted(by_id.values(), key=lambda k: (k["d"], k["id"]), reverse=True))
    print(f"Selesai: {done} rakaman baharu, jumlah {len(by_id)}.")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
