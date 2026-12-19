import asyncio
import sys
from pathlib import Path
from playwright.async_api import async_playwright

COOKIES_FILE = Path(__file__).parent / "cookies.txt"

# Mobile UA — samain dengan UA waktu lu export cookie
# (cf_clearance terikat ke UA, kalau beda → Cloudflare tolak)
USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36"
)

# ============================================================
# DAFTAR ENDPOINT YANG MAU DIKLAIM OTOMATIS
# Isi sendiri dari DevTools (F12 → Network → Fetch/XHR)
# Format: (nama, method, url, payload_dict_atau_None)
# ============================================================
ENDPOINTS = [
    # ("daily_bonus", "POST", "https://rollercoin.com/api/v1/rewards/daily", {}),
    # ("spin_wheel",  "POST", "https://rollercoin.com/api/v1/wheel/spin",  {}),
    # ("event_claim", "POST", "https://rollercoin.com/api/v1/events/claim", {}),
]


def load_cookies_from_txt(path: Path):
    """Parse raw cookie string: name=value; name=value; ..."""
    text = path.read_text(encoding="utf-8").strip()
    cookies = []
    for part in text.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        name, value = part.split("=", 1)
        cookies.append({
            "name": name.strip(),
            "value": value.strip(),
            "domain": ".rollercoin.com",
            "path": "/",
            "secure": True,
            "httpOnly": False,
            "sameSite": "None",
        })
    return cookies


async def call_endpoint(page, name, method, url, payload):
    """Panggil endpoint lewat fetch di dalam konteks browser."""
    result = await page.evaluate(
        """async ({ url, method, payload }) => {
            try {
                const opts = {
                    method,
                    credentials: 'include',
                    headers: { 'Content-Type': 'application/json' },
                };
                if (method === 'POST' && payload) {
                    opts.body = JSON.stringify(payload);
                }
                const r = await fetch(url, opts);
                return { status: r.status, text: await r.text() };
            } catch (e) {
                return { status: 0, text: String(e) };
            }
        }""",
        {"url": url, "method": method, "payload": payload},
    )
    status = result["status"]
    body = result["text"][:300]
    mark = "✅" if status in (200, 201) else "⚠️"
    print(f"{mark} [{name}] status={status} body={body}")


async def main():
    if not COOKIES_FILE.exists():
        print(f"[-] File {COOKIES_FILE} tidak ditemukan.")
        sys.exit(1)

    cookies = load_cookies_from_txt(COOKIES_FILE)
    print(f"[*] Loaded {len(cookies)} cookies dari {COOKIES_FILE.name}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        context = await browser.new_context(
            user_agent=USER_AGENT,
            viewport={"width": 412, "height": 915},
            locale="id-ID",
            timezone_id="Asia/Jakarta",
        )
        await context.add_cookies(cookies)

        page = await context.new_page()

        print("[*] Buka rollercoin.com/game ...")
        try:
            # Pakai domcontentloaded — networkidle sering nyangkut di SPA
            await page.goto(
                "https://rollercoin.com/game",
                wait_until="domcontentloaded",
                timeout=60_000,
            )
        except Exception as e:
            print(f"[-] Gagal buka: {e}")
            await browser.close()
            sys.exit(1)

        # Tunggu aplikasi React render & redirect (kalau belum login)
        for _ in range(30):
            if "/sign-in" in page.url:
                break
            try:
                await page.wait_for_load_state("load", timeout=2_000)
            except Exception:
                pass
            await page.wait_for_timeout(1_000)

        # Cek apakah masih di halaman challenge Cloudflare
        try:
            title = await page.title()
        except Exception:
            title = ""
        if "Just a moment" in title or "Checking your browser" in title:
            print(f"[-] Masih kena Cloudflare challenge: {title}")
            await browser.close()
            sys.exit(1)

        # Cek apakah masih login
        if "/sign-in" in page.url:
            print("[-] Cookie expired / tidak valid. Re-export cookies.txt dari browser.")
            await browser.close()
            sys.exit(1)

        print(f"[+] Login OK. URL: {page.url}")

        # Kasih waktu buat token CSRF / data user ke-load
        await page.wait_for_timeout(5_000)

        if not ENDPOINTS:
            print("[!] Daftar ENDPOINTS masih kosong. Isi dulu dari DevTools.")
        else:
            for name, method, url, payload in ENDPOINTS:
                await call_endpoint(page, name, method, url, payload)
                await page.wait_for_timeout(1_000)

        await browser.close()
        print("[*] Selesai.")


if __name__ == "__main__":
    asyncio.run(main())