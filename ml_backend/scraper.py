"""
scraper.py — Scrapes used motorcycle listings from:
  1. ikman.lk          → https://ikman.lk/en/ads/sri-lanka/motorbikes-scooters
  2. riyasewana.com    → https://riyasewana.com/search/motorcycles

CSS selectors verified from live DevTools inspection (Feb 2026).

Output: bike_data_YYYY-MM-DD.csv
"""

import requests
import cloudscraper
from bs4 import BeautifulSoup
import pandas as pd
import time
import random
import re
import logging
import concurrent.futures
import threading
from datetime import date
from typing import Optional, List, Dict, Any

# ─────────────────────────────────────────────
#   LOGGING
# ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler("scraping.log"), logging.StreamHandler()],
)
log = logging.getLogger()

# ─────────────────────────────────────────────
#   CONFIG
# ─────────────────────────────────────────────
MAX_PAGES      = 30    # ikman: 30 × 25 = ~750 listings (fast run)
DETAIL_WORKERS = 15   # more parallel workers = faster detail fetching

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0",
]

thread_local = threading.local()

def get_session(warmup_url: Optional[str] = None) -> requests.Session:
    if not hasattr(thread_local, "session"):
        s = requests.Session()
        s.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
        })
        if warmup_url:
            # Visit homepage first to collect cookies — fixes 403 on riyasewana
            try:
                s.headers["User-Agent"] = random.choice(USER_AGENTS)
                s.get(warmup_url, timeout=15)
                time.sleep(random.uniform(1.5, 2.5))
            except Exception:
                pass
        thread_local.session = s
    return thread_local.session


# ─────────────────────────────────────────────
#   HTTP
# ─────────────────────────────────────────────
def fetch(url: str, retries: int = 4, delay: float = 3.0,
          warmup_url: Optional[str] = None) -> Optional[str]:
    session = get_session(warmup_url)
    for attempt in range(retries):
        try:
            session.headers["User-Agent"] = random.choice(USER_AGENTS)
            session.headers["Referer"] = "https://www.google.com/"
            r = session.get(url, timeout=20)
            if r.status_code == 200 and "<html" in r.text.lower():
                return r.text
            log.warning(f"  HTTP {r.status_code} — {url}")
        except Exception as e:
            log.warning(f"  Attempt {attempt+1} failed ({url}): {e}")
        time.sleep(delay + random.uniform(0, 2))
    return None


# ─────────────────────────────────────────────
#   SHARED HELPERS
# ─────────────────────────────────────────────
BRANDS = [
    "Honda", "Yamaha", "TVS", "Bajaj", "Hero", "Suzuki", "KTM",
    "Royal Enfield", "Kawasaki", "Ducati", "Vespa", "Piaggio",
    "Daelim", "Benelli", "Lifan", "CFMoto", "Zongshen",
]

def detect_brand(text: str) -> str:
    for b in BRANDS:
        if b.lower() in text.lower():
            return b
    return "Other"

def clean_price_lkr(raw: str) -> Optional[float]:
    """Strip Rs., commas, spaces — return float or None."""
    cleaned = re.sub(r"[^\d]", "", str(raw))
    return float(cleaned) if cleaned else None

def extract_year(text: str) -> Optional[int]:
    m = re.search(r"\b(20[0-2][0-9]|199[0-9]|198[5-9])\b", str(text))
    return int(m.group(1)) if m else None

def extract_mileage_km(text: str) -> Optional[float]:
    # Matches "35,000 km" or "64400 (km)" or "64400km"
    m = re.search(r"([\d,]+)\s*(?:km|\(km\))", str(text), re.IGNORECASE)
    return float(m.group(1).replace(",", "")) if m else None

def extract_cc(text: str) -> Optional[float]:
    m = re.search(r"(\d{2,4})\s*cc", str(text), re.IGNORECASE)
    return float(m.group(1)) if m else None

def detect_condition(text: str) -> str:
    t = text.lower()
    if any(w in t for w in ["brand new", "unregistered"]):
        return "Brand New"
    if any(w in t for w in ["excellent", "like new"]):
        return "Excellent"
    if any(w in t for w in ["good", "well maintained"]):
        return "Good"
    if any(w in t for w in ["fair", "average"]):
        return "Fair"
    return "Good"


# ═══════════════════════════════════════════════════
#   IKMAN.LK
# ═══════════════════════════════════════════════════
# URL confirmed: https://ikman.lk/en/ads/sri-lanka/motorbikes-scooters
# Selectors confirmed from DevTools:
#   li.normal--2QYVk           → each listing card
#   a.card-link--3ssYv         → link to detail page + title in [title] attr
#   h2.heading--2eQNR          → title text (inside card)
#   div[class*='details']      → "35,000 km" mileage text
#   div[class*='description']  → "Matara, Motorbikes" location
#   div[class*='price']        → "Rs 240,000" price (in card)
# ═══════════════════════════════════════════════════

IKMAN_BASE = "https://ikman.lk"
IKMAN_URL  = f"{IKMAN_BASE}/en/ads/sri-lanka/motorbikes-scooters"


def parse_ikman_listing_page(html: str) -> List[Dict[str, Any]]:
    """
    Extract stub info from ONE ikman listing page.
    We pull as much as possible from the card so we minimize detail-page requests.
    """
    soup = BeautifulSoup(html, "html.parser")
    results = []

    # Primary selector confirmed from DevTools screenshot
    cards = soup.select("li.normal--2QYVk")
    if not cards:
        # Fallback — ikman uses hashed class names that can change
        cards = soup.select("li[class*='normal']")
    if not cards:
        log.warning("ikman: no listing cards found on this page")
        return []

    for card in cards:
        try:
            # ── title ──────────────────────────────────────
            title = ""
            h2 = card.select_one("h2[class*='heading']")
            if h2:
                title = h2.get_text(strip=True)

            # ── link ───────────────────────────────────────
            link_tag = card.select_one("a[class*='card-link']")
            if not link_tag:
                link_tag = card.select_one("a[href*='/en/ad/']")
            if not link_tag:
                continue
            href = link_tag.get("href", "")
            link = IKMAN_BASE + href if href.startswith("/") else href

            # ── price (from card — confirmed: div[class*='price']) ─
            price_tag = card.select_one("div[class*='price']")
            price = clean_price_lkr(price_tag.get_text(strip=True)) if price_tag else None

            # ── mileage (from card — confirmed: div[class*='details']) ─
            details_tag = card.select_one("div[class*='details']")
            details_text = details_tag.get_text(strip=True) if details_tag else ""
            mileage = extract_mileage_km(details_text)

            # ── location (from card — confirmed: div[class*='description']) ─
            desc_tag = card.select_one("div[class*='description']")
            location = "Unknown"
            if desc_tag:
                # e.g. "Matara, Motorbikes" → take first part
                location = desc_tag.get_text(strip=True).split(",")[0].strip()

            if not title or not link:
                continue

            results.append({
                "title"   : title,
                "link"    : link,
                "price"   : price,
                "mileage" : mileage,
                "location": location,
            })

        except Exception as e:
            log.error(f"ikman card parse error: {e}")

    return results


def enrich_ikman_stub(stub: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Fetch the detail page ONLY if we're missing price or need more fields.
    Falls back gracefully — returns what we have from the card if detail fails.
    """
    title    = stub["title"]
    link     = stub["link"]
    price    = stub["price"]
    mileage  = stub["mileage"]
    location = stub["location"]

    # If price is already on the card we might skip detail — but we still want
    # Year and EngineCC which are only on the detail page.
    time.sleep(random.uniform(0.2, 0.6))
    html = fetch(link, retries=2, delay=1.0)

    year     = None
    engine_cc = None
    condition = "Good"

    if html:
        soup = BeautifulSoup(html, "html.parser")
        page_text = soup.get_text(separator=" ")
        year      = extract_year(page_text)
        engine_cc = extract_cc(page_text)
        condition = detect_condition(page_text)

        # If price wasn't on the card, try to pull it from detail page
        if price is None:
            price_tag = soup.select_one("div[class*='amount'], [class*='price']")
            if price_tag:
                price = clean_price_lkr(price_tag.get_text(strip=True))

    if price is None:
        return None  # skip listings with no price at all

    return {
        "Title"    : title,
        "Brand"    : detect_brand(title),
        "Model"    : title,
        "Year"     : year,
        "Mileage"  : mileage,
        "EngineCC" : engine_cc,
        "Condition": condition,
        "Location" : location,
        "Price"    : price,
        "Source"   : "ikman.lk",
        "ScrapeDate": str(date.today()),
    }


def scrape_ikman(max_pages: int = MAX_PAGES) -> List[Dict[str, Any]]:
    print(f"\n{'='*55}")
    print(f"  IKMAN.LK  —  {IKMAN_URL}")
    print(f"  scraping up to {max_pages} pages")
    print(f"{'='*55}")

    stubs: List[Dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        url = f"{IKMAN_URL}?sort=date&buy_now=0&urgent=0&page={page}"
        print(f"  Page {page:>2}/{max_pages}  …", end=" ", flush=True)
        html = fetch(url)
        if not html:
            print("FAILED — stopping")
            break
        batch = parse_ikman_listing_page(html)
        print(f"{len(batch)} cards")
        if not batch:
            print("  Empty page — stopping")
            break
        stubs.extend(batch)
        time.sleep(random.uniform(0.5, 1.0))

    print(f"\n  {len(stubs)} stubs collected — fetching detail pages …")

    listings: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as ex:
        futs = {ex.submit(enrich_ikman_stub, s): s for s in stubs}
        done = 0
        for f in concurrent.futures.as_completed(futs):
            done += 1
            r = f.result()
            if r:
                listings.append(r)
            if done % 25 == 0 or done == len(stubs):
                print(f"  Detail: {done}/{len(stubs)} done  →  {len(listings)} valid")

    print(f"  ikman.lk TOTAL: {len(listings)} listings with price\n")
    return listings


# ═══════════════════════════════════════════════════
#   RIYASEWANA.COM
# ═══════════════════════════════════════════════════
# URL confirmed: https://riyasewana.com/search/motorcycles
# Selectors confirmed from DevTools:
#   li.item.round              → each listing card
#   div.boxtext                → container for details
#     (first text node)        → location  e.g. "Wattala"
#     div.boxintxt b           → price     "Rs. 500,000"
#     div.boxintxt (text)      → mileage   "64400 (km)"
#   h2 / h2 a                  → title
#   Pagination: ?page=N
# ═══════════════════════════════════════════════════

RIYA_URL = "https://riyasewana.com/search/motorcycles"


def parse_riyasewana_page(html: str) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    results = []

    cards = soup.select("li.item.round")
    if not cards:
        log.warning("riyasewana: no cards found")
        return []

    for card in cards:
        try:
            # ── title ──────────────────────────────────────
            title = ""
            h2 = card.select_one("h2")
            if h2:
                a = h2.select_one("a")
                title = a.get_text(strip=True) if a else h2.get_text(strip=True)

            if not title:
                continue

            # ── boxtext block ──────────────────────────────
            boxtext = card.select_one("div.boxtext")
            location = "Unknown"
            price    = None
            mileage  = None

            if boxtext:
                # Iterate over boxintxt divs to find location, price, and mileage
                divs = boxtext.select("div.boxintxt")
                
                # First div is usually location (if it doesn't have a 'b' or 's' class)
                if divs and not divs[0].get("class", []) == ["boxintxt", "b"] and not divs[0].get("class", []) == ["boxintxt", "s"]:
                    loc_text = divs[0].get_text(strip=True)
                    if loc_text: location = loc_text

                # Find price (usually has 'b' class)  <div class="boxintxt b"> Rs. 569,950</div>
                price_b = boxtext.select_one("div.boxintxt.b")
                if price_b:
                    price = clean_price_lkr(price_b.get_text(strip=True))

                # Find mileage — look through all divs for "km"
                for div in divs:
                    txt = div.get_text(strip=True).lower()
                    if "km" in txt:
                        mileage = extract_mileage_km(txt)

            # ── year / cc / condition from full card text ──
            card_text = card.get_text(separator=" ")
            year      = extract_year(title + " " + card_text)
            engine_cc = extract_cc(title + " " + card_text)
            condition = detect_condition(card_text)

            if price is None:
                continue

            results.append({
                "Title"    : title,
                "Brand"    : detect_brand(title),
                "Model"    : title,
                "Year"     : year,
                "Mileage"  : mileage,
                "EngineCC" : engine_cc,
                "Condition": condition,
                "Location" : location,
                "Price"    : price,
                "Source"   : "riyasewana.com",
                "ScrapeDate": str(date.today()),
            })

        except Exception as e:
            log.error(f"riyasewana parse error: {e}")

    return results


# ─── cloudscraper instance for riyasewana (bypasses Cloudflare) ────────────
_riya_scraper = cloudscraper.create_scraper(
    browser={"browser": "chrome", "platform": "darwin", "desktop": True}
)

def fetch_riyasewana(url: str, retries: int = 4, delay: float = 3.0) -> Optional[str]:
    """Use cloudscraper to bypass Cloudflare 403 on riyasewana.com."""
    for attempt in range(retries):
        try:
            r = _riya_scraper.get(url, timeout=20)
            if r.status_code == 200 and "<html" in r.text.lower():
                return r.text
            log.warning(f"  riyasewana HTTP {r.status_code} — {url}")
        except Exception as e:
            log.warning(f"  riyasewana attempt {attempt+1} failed: {e}")
        time.sleep(delay + random.uniform(0, 2))
    return None

def scrape_riyasewana(max_pages: int = MAX_PAGES) -> List[Dict[str, Any]]:
    print(f"\n{'='*55}")
    print(f"  RIYASEWANA.COM  —  {RIYA_URL}")
    print(f"  scraping up to {max_pages} pages (cloudscraper — bypasses Cloudflare)")
    print(f"{'='*55}")

    all_listings: List[Dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        url = f"{RIYA_URL}?page={page}" if page > 1 else RIYA_URL
        print(f"  Page {page:>2}/{max_pages}  …", end=" ", flush=True)
        html = fetch_riyasewana(url)
        if not html:
            print("FAILED — stopping")
            break
        batch = parse_riyasewana_page(html)
        print(f"{len(batch)} listings")
        if not batch:
            print("  Empty page — stopping")
            break
        all_listings.extend(batch)
        time.sleep(random.uniform(1.5, 2.5))

    print(f"  riyasewana.com TOTAL: {len(all_listings)} listings\n")
    return all_listings


# ═══════════════════════════════════════════════════
#   MAIN
# ═══════════════════════════════════════════════════
if __name__ == "__main__":
    ikman_data = scrape_ikman(max_pages=MAX_PAGES)
    riya_data  = scrape_riyasewana(max_pages=MAX_PAGES)

    all_data = ikman_data + riya_data
    print(f"Combined raw listings: {len(all_data)}")

    if not all_data:
        print("\nNo data scraped. Check scraping.log for details.")
        exit(1)

    df = pd.DataFrame(all_data)
    df = df[df["Price"].notna() & (df["Price"] > 0)]
    df = df[(df["Price"] >= 5_000) & (df["Price"] <= 15_000_000)]

    output = f"bike_data_{date.today()}.csv"
    df.to_csv(output, index=False)
    print(f"\n✅  Saved {len(df)} clean listings → {output}")
    print(df[["Brand", "Year", "EngineCC", "Mileage", "Location", "Price", "Source"]].head(10).to_string())
