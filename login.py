import asyncio
import os

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.sessions import StringSession

load_dotenv()

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")


async def main():
    if not API_ID or not API_HASH:
        print("Set API_ID and API_HASH in .env (get them at https://my.telegram.org)")
        return
    client = TelegramClient(StringSession(), API_ID, API_HASH)
    await client.start()
    me = await client.get_me()
    session = client.session.save()
    print(f"\nLogged in as: {me.first_name} (@{me.username or ''})")
    print("\nCopy this line and put it into the TG_SESSION_STRING env var:\n")
    print(session)
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())