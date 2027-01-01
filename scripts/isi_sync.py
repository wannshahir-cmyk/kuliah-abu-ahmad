"""Salin "Isi Kandungan Kuliah" dari saluran Telegram ke site/data/isi.json.

Isi kandungan ditulis sebagai balasan (reply) kepada mesej audio kuliah, contohnya:

    Isi Kandungan Kuliah:
    Bab Jami' – Sambungan syarah hadis 113
    1. Ulang kaji: hukum menangis di dalam solat. (04:41)
    ...

Dijalankan oleh sync.yml selepas sync.py. Seluruh saluran dibaca semula setiap
kali (teks sahaja, tiada muat turun), jadi balasan yang disunting atau dipadam
turut dikemas kini. Hasil: {"<id mesej audio>": "teks isi kandungan", ...}
"""
import asyncio
import os
import re

from telethon import TelegramClient
from telethon.sessions import StringSession

import sync

DATA = sync.ROOT / "site" / "data" / "isi.json"
MASA = re.compile(r"\(\s*\d{1,2}:\d{2}(?::\d{2})?\s*\)")
TAJUK = re.compile(r"^\W*isi\s+kandungan(\s+kuliah)?\s*:?\s*$", re.I)


def isi_atau_tidak(teks):
    """Adakah balasan ini isi kandungan? Pulangkan teks bersih, atau None."""
    t = (teks or "").strip()
    if not t:
        return None
    baris = t.splitlines()
    ada_tajuk = bool(TAJUK.match(baris[0]))
    if not ada_tajuk and len(MASA.findall(t)) < 3:
        return None
    if ada_tajuk:
        baris = baris[1:]
    return "\n".join(baris).strip() or None


async def main():
    client = TelegramClient(StringSession(os.environ["TG_SESSION"]), int(os.environ["TG_API_ID"]),
                            os.environ["TG_API_HASH"])
    await client.start()
    try:
        bahagian = {}    # id audio -> [(id balasan, teks)]
        audio = set()
        async for m in client.iter_messages(sync.CHANNEL, reverse=True):
            if sync.is_audio(m):
                audio.add(m.id)
                continue
            r = m.reply_to
            sasaran = getattr(r, "reply_to_msg_id", None) if r else None
            if not sasaran:
                continue
            t = isi_atau_tidak(m.message)
            if t:
                bahagian.setdefault(sasaran, []).append((m.id, t))
        isi = {str(a): "\n\n".join(t for _, t in sorted(xs))
               for a, xs in sorted(bahagian.items()) if a in audio}
        lama = sync.load(DATA, {})
        if isi != lama:
            sync.save(DATA, isi)
        print(f"Isi kandungan: {len(isi)} kuliah"
              + (f" ({len(set(isi) - set(lama))} baharu)" if set(isi) - set(lama) else ""))
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
