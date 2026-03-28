"""
Facebook Auction Scraper - Pokemon Card Bid Finder
ใช้ Playwright เพื่อ login, เข้า group, อ่านโพสต์ และหาราคาประมูลสูงสุด
"""

import asyncio
import re
import json
import os
from datetime import datetime
from playwright.async_api import async_playwright, Page, BrowserContext

# ─── CONFIG ──────────────────────────────────────────────────────────────────
FB_EMAIL    = os.getenv("FB_EMAIL", "-")
FB_PASSWORD = os.getenv("FB_PASSWORD", "-")
GROUP_URL   = os.getenv("GROUP_URL", "https://www.facebook.com/groups/526155171240384")
STATE_FILE  = "fb_session.json"

# ─── KEYWORDS หลายคีย์เวิร์ด ──────────────────────────────────────────────────
# แก้ตรงนี้เพื่อเพิ่ม/ลด keyword ได้เลย
SEARCH_KEYWORDS = [
    "ด้อน MA TH",
    "ด้อน ma TH",
    "ด้อน MA ไทย",
    "ด้อน ma ไทย",
    "ลิซาร์ดอน MA TH",
    "ลิซาร์ดอน ma TH",
]

# คำที่ใช้กรองโพสต์ภาษาญี่ปุ่นออก (ถ้าโพสต์มีคำเหล่านี้ = ข้าม)
EXCLUDE_KEYWORDS = ["JP", "JPN", "ญี่ปุ่น", "japan", "Japanese", "j版", "版"]

# ─── REGEX PATTERNS ──────────────────────────────────────────────────────────
# รองรับทั้งโพสต์ประมูล และโพสต์ปล่อยขาย (ราคาตายตัว)
BID_PATTERNS = [
    # โพสต์ขาย: "ด้อน MA 950 บาท", "ด้อน SR 600"
    r"(?:ด้อน|ดอน|ขาย|เสนอ|ราคา)\s*(?:MA|SR|EX|GX|V|VMAX|VSTAR|SAR|RR|R|U|C)?\s*([\d,]+)\s*(?:บาท|bath|baht|฿)?",
    # "MA 950" หรือ "SR 600 บาท"
    r"(?:MA|SR|EX|GX|V|VMAX|SAR)\s+([\d,]+)",
    # ราคา + หน่วย
    r"([\d,]+)\s*(?:บาท|bath|baht|฿)",
    # ตัวเลขล้วน / ตามด้วยคำสุภาพ
    r"^([\d,]+)\s*(?:ครับ|ค่ะ|จ้า|นะ|นะคะ|ครับผม|บาท)?$",
    r"^([\d,]+)\s*(?:ครับ|ค่ะ|จ้า|นะ|นะคะ)",
    r"(?:ราคา|เสนอ|ให้|ขาย)\s*([\d,]+)",
    r"([\d,]+)\s*(?:ครับ|ค่ะ|จ้า|นะ|นะคะ)",
]

def parse_bid(text: str) -> int | None:
    """แยกราคาจากข้อความคอมเมนต์ คืนค่า int หรือ None"""
    text = text.strip()
    for pattern in BID_PATTERNS:
        m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if m:
            try:
                return int(m.group(1).replace(",", ""))
            except ValueError:
                continue
    return None


# ─── STEP 1: LOGIN ────────────────────────────────────────────────────────────
async def login(page: Page, context: BrowserContext):
    """Login Facebook และบันทึก session"""

    # ถ้ามี session เก่า โหลดเลย
    if os.path.exists(STATE_FILE):
        print("📂 พบ session เก่า — โหลด cookies...")
        with open(STATE_FILE) as f:
            storage = json.load(f)
        await context.add_cookies(storage["cookies"])
        await page.goto("https://www.facebook.com/", wait_until="domcontentloaded")
        await asyncio.sleep(2)

        # ตรวจว่า session ยังใช้ได้
        if "login" not in page.url and await page.query_selector('[aria-label="Facebook"]'):
            print("✅ Session ยังใช้ได้ ข้าม login")
            return

        print("⚠️  Session หมดอายุ — login ใหม่")

    print("🔐 กำลัง login...")
    await page.goto("https://www.facebook.com/login", wait_until="domcontentloaded")
    await asyncio.sleep(3)

    # ลอง selector หลายแบบ (Facebook เปลี่ยน selector บ่อย)
    EMAIL_SELECTORS = ['#email', 'input[name="email"]', 'input[type="email"]', 'input[autocomplete="username"]']
    PASS_SELECTORS  = ['#pass',  'input[name="pass"]',  'input[type="password"]']
    LOGIN_SELECTORS = ['[name="login"]', 'button[type="submit"]', 'input[type="submit"]']

    # หา email field
    email_filled = False
    for sel in EMAIL_SELECTORS:
        try:
            await page.wait_for_selector(sel, timeout=5000)
            await page.fill(sel, FB_EMAIL)
            email_filled = True
            print(f"  ✅ กรอก email ด้วย selector: {sel}")
            break
        except Exception:
            continue

    if not email_filled:
        print("⚠️  หา email field ไม่เจออัตโนมัติ — กรุณากรอก email/password ในเบราว์เซอร์เองแล้วกด Enter")
        input("กด Enter หลัง login เสร็จ...")
        cookies = await context.cookies()
        with open(STATE_FILE, "w") as f:
            json.dump({"cookies": cookies}, f, indent=2)
        print("💾 บันทึก session แล้ว")
        return

    await asyncio.sleep(0.5)

    # หา password field
    for sel in PASS_SELECTORS:
        try:
            await page.fill(sel, FB_PASSWORD)
            print(f"  ✅ กรอก password ด้วย selector: {sel}")
            break
        except Exception:
            continue

    await asyncio.sleep(0.5)

    # กด login
    for sel in LOGIN_SELECTORS:
        try:
            await page.click(sel)
            break
        except Exception:
            continue

    await page.wait_for_load_state("domcontentloaded")
    await asyncio.sleep(4)

    # ตรวจสอบ 2FA / checkpoint
    if "checkpoint" in page.url or "two_step" in page.url:
        print("⚠️  ต้องยืนยัน 2FA — กรุณายืนยันในเบราว์เซอร์แล้วกด Enter")
        input("กด Enter เมื่อยืนยันเสร็จ...")
        await page.wait_for_url("https://www.facebook.com/**", timeout=60000)

    # บันทึก session
    cookies = await context.cookies()
    with open(STATE_FILE, "w") as f:
        json.dump({"cookies": cookies}, f, indent=2)
    print("💾 บันทึก session แล้ว")


# ─── STEP 2: เข้า GROUP และหาโพสต์ ─────────────────────────────────────────
async def find_auction_posts(page: Page, keyword: str) -> list[dict]:
    """ค้นหาโพสต์ประมูลในกลุ่ม"""
    print(f"\n🔍 กำลังค้นหาโพสต์: '{keyword}' ใน {GROUP_URL}")

    await page.goto(GROUP_URL, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    # ค้นหาในกลุ่ม
    search_url = f"{GROUP_URL.rstrip('/')}/search/?q={keyword}"
    await page.goto(search_url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    # Scroll เพื่อโหลดโพสต์เพิ่ม
    for _ in range(3):
        await page.keyboard.press("End")
        await asyncio.sleep(2)

    # หา link โพสต์
    post_links = await page.eval_on_selector_all(
        'a[href*="/groups/"][href*="/posts/"]',
        'els => [...new Set(els.map(e => e.href))]'
    )

    posts = [{"url": url} for url in post_links[:10]]  # จำกัด 10 โพสต์แรก
    print(f"📋 พบ {len(posts)} โพสต์")
    return posts


# ─── STEP 3: อ่าน POST และ COMMENT ──────────────────────────────────────────
async def expand_comments(page: Page):
    """กดปุ่มขยายคอมเมนต์ทุกปุ่มที่เจอ"""
    EXPAND_TEXTS = ["ดูเพิ่มเติม", "ดูความคิดเห็น", "คอมเมนต์", "View more", "View all"]
    for _ in range(8):
        clicked = 0
        for text in EXPAND_TEXTS:
            btns = await page.query_selector_all(f'div[role="button"]:has-text("{text}")')
            for btn in btns:
                try:
                    await btn.scroll_into_view_if_needed()
                    await btn.click()
                    await asyncio.sleep(1)
                    clicked += 1
                except Exception:
                    pass
        if clicked == 0:
            break
        await asyncio.sleep(1)


async def scrape_post(page: Page, post_url: str) -> dict:
    """ดึงข้อมูลโพสต์และคอมเมนต์ทั้งหมด"""
    print(f"\n📄 กำลังอ่านโพสต์: {post_url}")

    await page.goto(post_url, wait_until="domcontentloaded")
    await asyncio.sleep(4)

    # Scroll + ขยายคอมเมนต์
    for _ in range(6):
        await page.keyboard.press("End")
        await asyncio.sleep(1.5)
    await expand_comments(page)

    # ── ดึง post text (ลองหลาย selector) ──
    post_text = ""
    for sel in ['[data-ad-preview="message"]', 'div[data-testid="post_message"]',
                'div[class*="userContent"]', 'div[dir="auto"]:first-of-type']:
        try:
            el = await page.query_selector(sel)
            if el:
                post_text = (await el.inner_text()).strip()
                if post_text:
                    break
        except Exception:
            pass

    # ── dump HTML ไว้ debug ──
    html_snapshot = await page.content()

    # ── Strategy 1: aria-label คอมเมนต์ (ภาษาไทย) ──
    comments = []
    COMMENT_CONTAINERS = [
        'div[aria-label*="คอมเมนต์"]',
        'div[aria-label*="Comment"]',
        'div[role="article"]',
        'ul[class*="comment"] li',
    ]
    for container_sel in COMMENT_CONTAINERS:
        try:
            containers = await page.query_selector_all(container_sel)
            if not containers:
                continue
            for el in containers:
                try:
                    # ชื่อผู้ใช้
                    name = "Unknown"
                    for name_sel in ['a[role="link"] > span', 'h3 a', 'strong a', 'a[class*="author"]']:
                        n = await el.query_selector(name_sel)
                        if n:
                            name = (await n.inner_text()).strip()
                            if name:
                                break

                    # ข้อความคอมเมนต์
                    text = ""
                    for txt_sel in ['div[dir="auto"]', 'span[dir="auto"]', 'p', 'div[class*="text"]']:
                        t = await el.query_selector(txt_sel)
                        if t:
                            text = (await t.inner_text()).strip()
                            if text and text != name:
                                break

                    if text and len(text) > 0:
                        comments.append({"user": name, "text": text})
                except Exception:
                    continue

            if comments:
                print(f"  ✅ ดึงด้วย selector: {container_sel}")
                break
        except Exception:
            continue

    # ── Strategy 2: ถ้ายังได้ 0 — ดึง div[dir="auto"] ทั้งหมดแล้ว filter ──
    if not comments:
        print("  ⚠️  Strategy 1 ไม่ได้ผล — ลอง Strategy 2 (dir=auto)")
        try:
            all_divs = await page.query_selector_all('div[dir="auto"]')
            for div in all_divs:
                try:
                    text = (await div.inner_text()).strip()
                    # กรองเฉพาะบรรทัดสั้นๆ ที่น่าจะเป็น bid (2-50 ตัวอักษร)
                    if 2 <= len(text) <= 80 and any(c.isdigit() for c in text):
                        comments.append({"user": "Unknown", "text": text})
                except Exception:
                    pass
            print(f"  📝 Strategy 2 พบ {len(comments)} บรรทัดที่มีตัวเลข")
        except Exception as e:
            print(f"  ❌ Strategy 2 ล้มเหลว: {e}")

    # ── Strategy 3: ถ้ายังได้ 0 — บันทึก HTML snapshot ──
    if not comments:
        snap_file = f"debug_snapshot_{hash(post_url) % 10000}.html"
        with open(snap_file, "w", encoding="utf-8") as f:
            f.write(html_snapshot)
        print(f"  🔍 บันทึก HTML snapshot → {snap_file} (ใช้ดู structure จริง)")

    # กรองซ้ำ
    seen = set()
    unique_comments = []
    for c in comments:
        key = c["text"][:40]
        if key not in seen:
            seen.add(key)
            unique_comments.append(c)

    print(f"  💬 พบ {len(unique_comments)} คอมเมนต์")
    return {"url": post_url, "post_text": post_text, "comments": unique_comments}


# ─── STEP 4: PARSE BIDS ───────────────────────────────────────────────────────
def is_thai_card_post(post_text: str) -> bool:
    """
    ตรวจว่าโพสต์นี้เป็นการ์ดภาษาไทย (TH) หรือเปล่า
    - ถ้ามีคำ JP/JPN/ญี่ปุ่น → False (ข้าม)
    - ถ้ามี TH/ไทย หรือไม่ระบุภาษา → True (เก็บ)
    """
    text_upper = post_text.upper()

    # มีคำ JP ชัดเจน → ข้าม
    for kw in EXCLUDE_KEYWORDS:
        if kw.upper() in text_upper:
            # แต่ถ้ามี TH ด้วย อาจเป็นโพสต์ขายทั้งสองภาษา → เก็บไว้
            if "TH" in text_upper or "ไทย" in post_text:
                return True
            print(f"  🚫 ข้ามโพสต์ภาษา JP (พบคำ: '{kw}')")
            return False
    return True


def extract_bids(post_data: dict) -> list[dict]:
    """วิเคราะห์คอมเมนต์หาราคาประมูล กรองเฉพาะการ์ดภาษาไทย"""

    # กรองโพสต์ JP ออก
    if not is_thai_card_post(post_data.get("post_text", "")):
        return []

    bids = []
    for comment in post_data["comments"]:
        amount = parse_bid(comment["text"])
        if amount and amount >= 100:
            bids.append({
                "user":    comment["user"],
                "amount":  amount,
                "comment": comment["text"],
                "post":    post_data["url"],
            })

    # เรียงราคาสูงสุดก่อน
    bids.sort(key=lambda x: x["amount"], reverse=True)
    return bids


# ─── STEP 5: หาราคาสูงสุด ────────────────────────────────────────────────────
def find_highest_bid(all_bids: list[dict]) -> dict | None:
    """หาราคาสูงสุดจากทุกโพสต์"""
    if not all_bids:
        return None
    return max(all_bids, key=lambda x: x["amount"])


# ─── MAIN ─────────────────────────────────────────────────────────────────────
async def main():
    print("=" * 60)
    print("  🎴 Pokemon Card Auction Scraper — Multi-Keyword")
    print("=" * 60)
    print(f"  Keywords: {SEARCH_KEYWORDS}")
    print("=" * 60)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False,
            slow_mo=300,
            args=["--lang=th-TH"],
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            locale="th-TH",
        )
        page = await context.new_page()

        # ── 1. Login ──
        await login(page, context)

        # ── 2. วน keyword ทั้งหมด ──
        all_post_urls: set[str] = set()   # กัน URL ซ้ำข้าม keyword
        all_bids: list[dict] = []
        results: list[dict] = []

        for kw in SEARCH_KEYWORDS:
            posts = await find_auction_posts(page, kw)

            # กรอง URL ซ้ำ
            new_posts = [p for p in posts if p["url"] not in all_post_urls]
            all_post_urls.update(p["url"] for p in new_posts)

            if not new_posts:
                print(f"  ⏭  ข้าม '{kw}' — ไม่มีโพสต์ใหม่")
                continue

            print(f"  📌 '{kw}' → {len(new_posts)} โพสต์ใหม่")

            # ── 3. อ่านแต่ละโพสต์ ──
            for post in new_posts[:5]:
                data = await scrape_post(page, post["url"])
                bids = extract_bids(data)
                all_bids.extend(bids)
                if bids:
                    results.append({
                        "keyword":  kw,
                        "post_url": post["url"],
                        "top_bid":  bids[0],
                        "all_bids": bids,
                    })

            await asyncio.sleep(2)   # หน่วงระหว่าง keyword

        # ── 4. สรุปผล ──
        print("\n" + "=" * 60)
        print("  📊 สรุปผลการประมูล / ปล่อยขาย")
        print("=" * 60)

        highest = find_highest_bid(all_bids)
        if highest:
            print(f"\n🏆 ราคาสูงสุด : ฿{highest['amount']:,}")
            print(f"   👤 ผู้เสนอ   : {highest['user']}")
            print(f"   💬 ข้อความ  : {highest['comment']}")
            print(f"   🔗 โพสต์    : {highest['post']}")
        else:
            print("❌ ไม่พบราคาเลย")

        print(f"\n📋 Keywords    : {len(SEARCH_KEYWORDS)} คีย์เวิร์ด")
        print(f"📋 โพสต์ unique: {len(all_post_urls)} โพสต์")
        print(f"📋 bids ทั้งหมด: {len(all_bids)} รายการ")

        # ── 5. แสดง top 5 ──
        if all_bids:
            sorted_bids = sorted(all_bids, key=lambda x: x["amount"], reverse=True)
            print("\n--- Top 5 ราคา ---")
            for i, b in enumerate(sorted_bids[:5], 1):
                print(f"  {i}. ฿{b['amount']:,}  {b['user']}  '{b['comment'][:30]}'")

        # ── 6. บันทึก JSON ──
        output = {
            "scraped_at":    datetime.now().isoformat(),
            "keywords":      SEARCH_KEYWORDS,
            "highest_bid":   highest,
            "total_posts":   len(all_post_urls),
            "total_bids":    len(all_bids),
            "posts":         results,
        }
        with open("auction_results.json", "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        print("\n💾 บันทึกผลใน auction_results.json")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
