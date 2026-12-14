"""Jalankan SEKALI untuk mendapatkan TG_SESSION.

    pip install telethon
    python scripts/login.py

Masukkan api_id dan api_hash (dari https://my.telegram.org > API development tools),
nombor telefon dan kod yang dihantar oleh Telegram. Skrip akan memaparkan satu
rentetan panjang. Salin ke GitHub sebagai rahsia TG_SESSION.

AMARAN: rentetan itu sama seperti kunci akaun Telegram. Jangan kongsi dengan sesiapa,
jangan tampal dalam chat, dan jangan simpan dalam fail repo.
"""

from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(input("api_id: ").strip())
api_hash = input("api_hash: ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\n=== TG_SESSION (salin semua baris di bawah) ===\n")
    print(client.session.save())
    print("\n=== tamat ===")
