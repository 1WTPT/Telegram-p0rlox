import asyncio
import itertools
import logging
import os
import random
import string
import sys
import time

import httpx
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.sessions import StringSession
from telethon.tl.functions.account import CheckUsernameRequest

load_dotenv()

log = logging.getLogger("username-hunter")

LETTERS = string.ascii_lowercase


def env(key, default=None):
    val = os.getenv(key)
    return default if val in (None, "") else val


API_ID = int(env("API_ID", "0"))
API_HASH = env("API_HASH", "")
SESSION_STRING = env("TG_SESSION_STRING", "")
BOT_TOKEN = env("BOT_TOKEN", "")
CHAT_ID = env("CHAT_ID", "")

PREFIXES = [p.strip().lower() for p in env("PREFIXES", "").split(",") if p.strip()]
SUFFIXES = [s.strip().lower() for s in env("SUFFIXES", "").split(",") if s.strip()]
MIN_LENGTH = max(5, int(env("MIN_LENGTH", "5")))
MAX_LENGTH = min(32, max(MIN_LENGTH, int(env("MAX_LENGTH", "10"))))
CHARSET = env("CHARSET", LETTERS + string.digits)
RANDOM_MODE = env("RANDOM_MODE", "true").lower() == "true"
DELAY_MIN = float(env("CHECK_DELAY_MIN", "0.8"))
DELAY_MAX = float(env("CHECK_DELAY_MAX", "2.5"))
MAX_CHECKS = int(env("MAX_CHECKS", "50000"))
LOG_LEVEL = env("LOG_LEVEL", "INFO")

CHECKED_FILE = "checked.txt"
FOUND_FILE = "found.txt"


def is_valid_candidate(username):
    if not username or not username[0].isalpha():
        return False
    if username.endswith("_"):
        return False
    if "__" in username:
        return False
    return True


def random_candidate():
    prefix = random.choice(PREFIXES) if PREFIXES else random.choice(LETTERS)
    suffix = random.choice(SUFFIXES) if SUFFIXES else ""
    min_rest = max(0, MIN_LENGTH - len(prefix) - len(suffix))
    max_rest = MAX_LENGTH - len(prefix) - len(suffix)
    if max_rest < 0:
        return None
    rest_len = random.randint(min_rest, max_rest)
    rest = "".join(random.choice(CHARSET) for _ in range(rest_len))
    candidate = prefix + rest + suffix
    return candidate if is_valid_candidate(candidate) else None


def brute_candidates():
    prefixes = PREFIXES if PREFIXES else [""]
    count = 0
    for prefix in prefixes:
        for length in range(MIN_LENGTH, MAX_LENGTH + 1):
            rest_len = length - len(prefix)
            if rest_len < 1:
                continue
            for combo in itertools.product(CHARSET, repeat=rest_len):
                candidate = prefix + "".join(combo)
                if not is_valid_candidate(candidate):
                    continue
                yield candidate
                count += 1
                if count >= MAX_CHECKS:
                    return


def generate_candidates():
    if RANDOM_MODE:
        while True:
            candidate = random_candidate()
            if candidate:
                yield candidate
    else:
        yield from brute_candidates()


def load_checked():
    result = set()
    if os.path.exists(CHECKED_FILE):
        with open(CHECKED_FILE, encoding="utf-8") as f:
            result.update(line.strip() for line in f)
    return result


def append_line(path, line):
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


async def notify(username, http):
    if not BOT_TOKEN or not CHAT_ID:
        return
    text = f"Свободный юзернейм: @{username}"
    payload = {"chat_id": CHAT_ID, "text": text, "disable_web_page_preview": True}
    try:
        response = await http.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json=payload
        )
        response.raise_for_status()
    except Exception as e:
        log.warning("Failed to send %s to chat: %s", username, e)


async def run():
    client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
    await client.start()
    me = await client.get_me()
    log.info("Logged in as %s (@%s)", me.first_name, me.username or "")

    checked = load_checked()
    log.info("Already checked: %d usernames", len(checked))

    counters = {"username.available": 0, "username.occupied": 0, "username.invalid": 0, "other": 0}
    last_progress = time.time()

    async with httpx.AsyncClient(timeout=15) as http:
        for username in generate_candidates():
            if username in checked:
                continue
            checked.add(username)

            try:
                result = await client(CheckUsernameRequest(username))
                state = result._ if hasattr(result, "_") else str(result)
            except FloodWaitError as e:
                wait = e.seconds + 1
                log.warning("FloodWait: sleeping %ds", wait)
                await asyncio.sleep(wait)
                continue
            except Exception as e:
                log.warning("Check error for %s: %s", username, e)
                await asyncio.sleep(5)
                continue

            counters[state if state in counters else "other"] += 1
            append_line(CHECKED_FILE, username)

            if state == "username.available":
                log.info(">>> FREE: %s", username)
                await notify(username, http)
                append_line(FOUND_FILE, username)
            elif state == "username.invalid":
                log.debug("invalid: %s", username)

            if time.time() - last_progress > 60:
                total = sum(counters.values())
                log.info(
                    "Progress: checked=%d available=%d occupied=%d invalid=%d",
                    total,
                    counters["username.available"],
                    counters["username.occupied"],
                    counters["username.invalid"],
                )
                last_progress = time.time()

            await asyncio.sleep(random.uniform(DELAY_MIN, DELAY_MAX))

    log.info("Search finished. Results: %s", counters)


def main():
    logging.basicConfig(
        level=LOG_LEVEL.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not API_ID or not API_HASH:
        log.error("API_ID / API_HASH are not set (see .env.example)")
        sys.exit(1)
    if not SESSION_STRING:
        log.error("TG_SESSION_STRING is not set. Run: python login.py")
        sys.exit(1)
    asyncio.run(run())


if __name__ == "__main__":
    main()