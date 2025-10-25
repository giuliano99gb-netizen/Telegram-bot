Python 3.10.3 (v3.10.3:a342a49189, Mar 16 2022, 09:34:18) [Clang 13.0.0 (clang-1300.0.29.30)] on darwin
Type "help", "copyright", "credits" or "license()" for more information.
import asyncio
import json
import time
import random
import re
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode, urljoin
import requests
from bs4 import BeautifulSoup
from telegram import Bot

# --- CONFIGURAZIONE ---

TELEGRAM_TOKEN = "INSERISCI_IL_TUO_TOKEN_TELEGRAM"
TELEGRAM_CHANNEL = -1001234567890  # <-- Sostituisci con l'ID numerico del tuo canale
ASSOCIATE_TAG = "buzu05-21"

START_URLS = [
    "https://amzn.to/3J4uhgR",   # Offerte moda generale
    "https://amzn.to/3LcaxIB",   # Uomo
    "https://amzn.to/4oEXGND",   # Donna
    "https://amzn.to/4o9tLgM"    # Bambino
]

CHECK_INTERVAL = 600  # ogni 10 minuti
MIN_DISCOUNT = 0.20
POSTED_DB = "posted.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/119.0 Safari/537.36",
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7"
}

# --- FUNZIONI UTILI ---

def load_posted():
    try:
        with open(POSTED_DB, "r", encoding="utf-8") as f:
            return set(json.load(f))
    except:
        return set()

def save_posted(posted_set):
    with open(POSTED_DB, "w", encoding="utf-8") as f:
        json.dump(list(posted_set), f, ensure_ascii=False, indent=2)

def resolve_shortlink(url, timeout=15):
    try:
        r = requests.get(url, headers=HEADERS, allow_redirects=True, timeout=timeout)
        return r.url
    except Exception as e:
        print("Errore resolving:", e)
        return url

def add_affiliate_tag(url, tag):
    try:
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        qs["tag"] = [tag]
        new_query = urlencode(qs, doseq=True)
        new_parsed = parsed._replace(query=new_query)
        return urlunparse(new_parsed)
    except Exception:
        sep = "&" if "?" in url else "?"
        return url + f"{sep}tag={tag}"

def extract_asin_from_url(url):
    m = re.search(r"/dp/([A-Z0-9]{10})|/gp/product/([A-Z0-9]{10})", url)
    if not m:
        return None
    return m.group(1) or m.group(2)

def parse_price(text):
    if not text:
        return None
    s = text.strip().replace(".", "").replace(",", ".")
    s = re.sub(r"[^\d\.]", "", s)
    try:
        return float(s)
    except:
        return None

def find_products_on_page(html, base_url):
    soup = BeautifulSoup(html, "html.parser")
    products = []

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/dp/" in href or "/gp/product/" in href:
            full = urljoin(base_url, href)
            asin = extract_asin_from_url(full)
            if not asin:
                continue

            parent = a.parent
            candidates = [parent] + parent.find_all_next(limit=6) if parent else []
            price_current, price_old = None, None
            img_url = None

            for node in candidates:
                cur = node.find("span", class_="a-offscreen")
                if cur and not price_current:
                    price_current = parse_price(cur.get_text())

                old = node.find("span", class_="a-text-price")
                if old and not price_old:
                    price_old = parse_price(old.get_text())

                img = node.find("img")
                if img and "src" in img.attrs and not img_url:
                    img_url = img["src"]

            if not price_current or not price_old:
                continue

            discount = (price_old - price_current) / price_old
            if discount < MIN_DISCOUNT:
                continue

            products.append({
                "asin": asin,
                "url": add_affiliate_tag(full, ASSOCIATE_TAG),
                "price_current": price_current,
                "price_old": price_old,
                "discount": discount,
                "img_url": img_url
            })
    return products

async def send_telegram_message(bot, channel, product):
    text = (
        f"🚨 *NUOVA OFFERTA!* 🚨\n\n"
        f"[Link al prodotto]({product['url']})\n"
        f"💰 Prezzo attuale: €{product['price_current']:.2f}\n"
        f"❌ Prezzo vecchio: €{product['price_old']:.2f}\n"
        f"🔥 Sconto: {product['discount']:.0%}"
    )

    try:
        if product["img_url"]:
            await bot.send_photo(chat_id=channel, photo=product["img_url"], caption=text, parse_mode="Markdown")
        else:
            await bot.send_message(chat_id=channel, text=text, parse_mode="Markdown")
        return True
    except Exception as e:
        print("Errore nell'invio del messaggio Telegram:", e)
        return False

async def check_offers(bot, posted_set):
    print("🔎 Controllo offerte...")
    all_products = []
    for url in START_URLS:
        resolved_url = resolve_shortlink(url)
        try:
            r = requests.get(resolved_url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            all_products.extend(find_products_on_page(r.content, resolved_url))
        except Exception as e:
            print(f"Errore durante il controllo di {url}:", e)

    new_offers = [p for p in all_products if p["asin"] not in posted_set]
    random.shuffle(new_offers)

    for offer in new_offers:
        if await send_telegram_message(bot, TELEGRAM_CHANNEL, offer):
            posted_set.add(offer["asin"])
            save_posted(posted_set)
            await asyncio.sleep(random.uniform(2, 5))

    print(f"✅ Controllo completato. Nuove offerte trovate: {len(new_offers)}")

async def main():
    bot = Bot(token=TELEGRAM_TOKEN)
    posted_set = load_posted()
    while True:
        await check_offers(bot, posted_set)
        await asyncio.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    asyncio.run(main())
