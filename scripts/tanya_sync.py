"""Salin soal jawab dari saluran Telegram @tanyasyeikh ke site/data/tanya.json.

Dijalankan oleh sync.yml selepas sync.py, dengan rahsia yang sama. Seluruh
saluran dibaca semula setiap kali, jadi pos yang disunting atau dipadam di
Telegram turut dikemas kini di laman. Audio disimpan dalam satu item Archive.org.
"""
import asyncio
import os
import tempfile
import time
from pathlib import Path

from telethon import TelegramClient
from telethon.sessions import StringSession

import sync
import tanya

DATA = sync.ROOT / "site" / "data" / "tanya.json"
ITEM = os.environ.get("TANYA_ITEM", "kuliahabuahmad-tanyasyeikh")
MAX = int(os.environ.get("TANYA_MAX") or 10)      # audio baharu paling banyak bagi satu larian
REHAT = int(os.environ.get("TANYA_PAUSE") or 60)    # saat; akaun Archive.org ini dikongsi dengan sync.py


def muat_naik(path, nama):
    import internetarchive as ia

    try:
        for r in ia.upload(
            ITEM, files={nama: str(path)},
            metadata={"mediatype": "audio", "collection": "opensource_audio", "language": "ara",
                      "title": "Tanya Syeikh: soal jawab agama bersama masyaikh Yaman",
                      "creator": "Tanya Syeikh", "subject": ["soal jawab", "fatwa", "Yaman"],
                      "description": f"Rakaman jawapan dalam bahasa Arab. Sumber: https://t.me/{tanya.SALURAN}"},
            access_key=os.environ["IA_ACCESS"], secret_key=os.environ["IA_SECRET"],
            queue_derive=False, retries=0, verbose=False,
        ):
            r.raise_for_status()
    except Exception as e:  # noqa: BLE001
        # jangan cetak mesej penuh (boleh mengandungi emel akaun)
        print(f"   muat naik gagal ({type(e).__name__}).", flush=True)
        return False
    return True


async def main():
    client = TelegramClient(StringSession(os.environ["TG_SESSION"]), int(os.environ["TG_API_ID"]),
                            os.environ["TG_API_HASH"], receive_updates=False)
    await client.start()
    try:
        mesej = {}
        async for m in client.iter_messages(tanya.SALURAN, reverse=True):
            mesej[m.id] = m
        pos = [{"id": m.id, "d": m.date.astimezone(sync.MYT).strftime("%Y-%m-%d"), "teks": m.message or "",
                "audio": sync.is_audio(m), "balas": m.reply_to.reply_to_msg_id if m.reply_to else None,
                "tempoh": round(m.file.duration or 0) if m.file else 0} for m in mesej.values()]
        lama = sync.load(DATA, [])
        senarai = tanya.susun(pos, lama)
        if len(senarai) < len(lama) * 0.8:
            raise SystemExit(f"Hanya {len(senarai)} soal jawab dijumpai, dahulu {len(lama)}. Data tidak diubah.")
        if senarai != lama and not sync.DRY_RUN:
            sync.save(DATA, senarai)
        perlu = [x for x in senarai if x.get("aid") and not x.get("audio")]
        print(f"{len(senarai)} soal jawab; {len(perlu)} audio belum disalin.", flush=True)

        siap = gagal = 0
        for x in perlu[:MAX]:
            if gagal >= 2:
                print("Berhenti dahulu; sambung pada larian seterusnya.")
                break
            nama = f"{x['aid']:04d}-{tanya.slug(x['t'], 60)}.mp3"
            with tempfile.TemporaryDirectory() as tmp:
                src = await sync.download(client, mesej[x["aid"]], os.path.join(tmp, "asal"))
                out = Path(tmp) / nama
                try:
                    sync.compress(src, str(out))
                except Exception as e:  # noqa: BLE001
                    print(f"   #{x['aid']}: audio tidak dapat diproses ({type(e).__name__}).", flush=True)
                    gagal += 1
                    continue
                print(f"#{x['aid']}: {x['saat']} saat, {out.stat().st_size / 1e6:.2f} MB", flush=True)
                if sync.DRY_RUN:
                    continue
                if not muat_naik(out, nama):
                    # Jangan desak Archive.org: salinan kuliah menggunakan akaun yang sama.
                    print("Berhenti dahulu; sambung pada larian seterusnya.")
                    break
            x["audio"] = f"https://archive.org/download/{ITEM}/{nama}"
            siap += 1
            sync.save(DATA, senarai)      # simpan setiap kali supaya kerja tidak hilang
            if x is not perlu[:MAX][-1]:
                time.sleep(REHAT)
        print(f"Selesai: {siap} audio baharu.")
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
