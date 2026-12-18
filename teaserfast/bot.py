import os, time, random, asyncio, base64
from urllib.parse import urlparse, parse_qs
from solver import solve
from playwright.async_api import async_playwright

os.environ["PLAYWRIGHT_NODEJS_PATH"] = "/data/data/com.termux/files/usr/bin/node"
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "0"

SITE = "https://teaserfast.ru"
CK   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cookies.txt")
CHROMIUM_PATH = "/data/data/com.termux/files/usr/bin/chromium-browser"

API_FETCH_TIMEOUT_MS = 30000
DEFAULT_GET_TIMEOUT_MS = 30000


async def api(page, path, data, timeout_ms=API_FETCH_TIMEOUT_MS, retries=3):
    for attempt in range(retries):
        try:
            result = await page.evaluate("""
                async ({url, data, timeoutMs}) => {
                    const ctrl  = new AbortController();
                    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
                    const body  = new URLSearchParams(data).toString();
                    try {
                        const res = await fetch(url, {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/x-www-form-urlencoded',
                                'X-Requested-With': 'XMLHttpRequest',
                                'Origin': 'https://teaserfast.ru',
                                'Referer': 'https://teaserfast.ru/',
                            },
                            body, credentials: 'include', signal: ctrl.signal,
                        });
                        const text = await res.text();
                        clearTimeout(timer);
                        let json = null;
                        try { json = JSON.parse(text); } catch (e) {}
                        return { status: res.status, json, text, aborted: false };
                    } catch (e) {
                        clearTimeout(timer);
                        return { status: 0, json: null, text: String(e), aborted: true };
                    }
                }
            """, {"url": SITE + path, "data": data, "timeoutMs": timeout_ms})

            if result.get("aborted"):
                print(f"[api] {path} TIMEOUT ({attempt+1}/{retries})", flush=True)
                if attempt < retries - 1:
                    await asyncio.sleep(2)
                continue
            return result
        except Exception as e:
            print(f"[api] {path} EXC: {e} ({attempt+1}/{retries})", flush=True)
            if attempt < retries - 1:
                await asyncio.sleep(2)
    return {"status": 0, "json": None, "text": "retries exhausted", "aborted": True}


async def solve_captcha(page):
    for attempt in range(3):
        print(f"[captcha] attempt #{attempt+1}", flush=True)
        try:
            await page.goto(f"{SITE}/check-captcha/",
                            wait_until="domcontentloaded", timeout=30000)
            try:
                await page.wait_for_function(
                    "typeof grecaptcha !== 'undefined' && !!grecaptcha.execute",
                    timeout=12000)
            except Exception:
                pass
        except Exception as e:
            print(f"[captcha] nav err: {e}", flush=True)
            await asyncio.sleep(4); continue

        html = await page.content()
        if "captcha_img" not in html:
            print("[captcha] ✅ form tidak ada → cleared", flush=True)
            return True

        fields = await page.evaluate("""() => {
            const out = {};
            document.querySelectorAll('input[name]').forEach(el => {
                out[el.name] = el.value || '';
            });
            return out;
        }""")

        img_src = await page.evaluate(
            "() => { const i = document.getElementById('captcha_img'); return i ? i.src : null; }")
        if not img_src:
            print("[captcha] no img src", flush=True); return False

        try:
            img_b64 = await page.evaluate("""async (src) => {
                const res = await fetch(src, {credentials: 'include'});
                const blob = await res.blob();
                const buf = await blob.arrayBuffer();
                const bytes = new Uint8Array(buf);
                let bin = '';
                for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
                return btoa(bin);
            }""", img_src)
            img_bytes = base64.b64decode(img_b64)
        except Exception as e:
            print(f"[captcha] img err: {e}", flush=True)
            await asyncio.sleep(3); continue

        open(f"cap_{attempt}.jpg", "wb").write(img_bytes)
        pt = solve(img_bytes)
        if not pt:
            print("[captcha] solver gagal", flush=True); continue
        x, y = pt
        print(f"[captcha] coord ({x},{y})", flush=True)

        sitekey = await page.evaluate("""() => {
            const m = document.documentElement.innerHTML.match(
                /recaptcha\\/api\\.js\\?render=([A-Za-z0-9_\\-]+)/);
            return m ? m[1] : null;
        }""")

        token = ""
        if sitekey:
            try:
                token = await page.evaluate("""async (key) => {
                    return await new Promise((resolve) => {
                        const deadline = Date.now() + 15000;
                        const tick = () => {
                            if (typeof grecaptcha !== 'undefined' && grecaptcha.execute) {
                                grecaptcha.ready(() => {
                                    grecaptcha.execute(key, {action: 'action_name'})
                                        .then(t => resolve(t)).catch(() => resolve(''));
                                });
                            } else if (Date.now() > deadline) {
                                resolve('');
                            } else {
                                setTimeout(tick, 200);
                            }
                        };
                        tick();
                    });
                }""", sitekey)
            except Exception as e:
                print(f"[captcha] grecaptcha err: {e}", flush=True)

        if not token:
            print("[captcha] token kosong, ulangi", flush=True)
            await asyncio.sleep(2); continue

        print(f"[captcha] token ok ({len(token)} chars)", flush=True)

        fields.update({
            "captha_r": f"{x}:{y}", "js_on": str(time.localtime().tm_year),
            "submit_captha": "submit", "captha_rc": token,
        })

        result_text = await page.evaluate("""async (fields) => {
            const body = new URLSearchParams(fields).toString();
            const res = await fetch('/check-captcha/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'Origin': 'https://teaserfast.ru',
                    'Referer': 'https://teaserfast.ru/check-captcha/',
                },
                body, credentials: 'include',
            });
            return await res.text();
        }""", fields)

        if "alert_success" in result_text:
            print("[captcha] ✅ SOLVED", flush=True); return True
        if "3 часа" in result_text or "через 3" in result_text:
            print("[captcha] ❌ LOCK 3 JAM", flush=True); return False

        print(f"[captcha] ❌ gagal: {result_text[:120]}", flush=True)
        await asyncio.sleep(2)
    return False


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path=CHROMIUM_PATH if os.path.exists(CHROMIUM_PATH) else None,
            headless=True,
            args=[
                '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage',
                '--disable-background-timer-throttling',
                '--disable-backgrounding-occluded-windows',
                '--disable-renderer-backgrounding',
            ],
        )
        context = await browser.new_context(
            user_agent=("Mozilla/5.0 (Linux; Android 13; SM-G991B) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Mobile Safari/537.36"),
            viewport={"width": 400, "height": 800},
            locale="ru-RU",
        )

        if os.path.exists(CK):
            raw = open(CK).read().strip()
            cookies = []
            for part in raw.split("; "):
                if "=" in part:
                    n, v = part.split("=", 1)
                    cookies.append({"name": n.strip(), "value": v.strip(),
                                    "domain": ".teaserfast.ru", "path": "/"})
            if cookies:
                await context.add_cookies(cookies)
                print(f"[init] {len(cookies)} cookies dimuat", flush=True)
        else:
            print("[init] cookies.txt tidak ada", flush=True)
            await browser.close(); return

        page = await context.new_page()
        try:
            await page.goto(f"{SITE}/", wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            print(f"[init] nav err: {e}", flush=True)

        acc = await api(page, "/extn/account/", {"extension": "1"})
        aj = acc.get("json") or {}
        if not aj.get("success"):
            print(f"[login] ❌ session invalid: {acc.get('text','')[:200]}", flush=True)
            await browser.close(); return

        print(f"[login] {aj.get('username')} | balance: {aj.get('balance')} | "
              f"today: {aj.get('earntoday')}", flush=True)

        consecutive_fail = 0
        error_count      = 0
        last_activity    = time.time()
        print("[loop] mulai...", flush=True)

        while True:
            t0 = time.time()
            resp = await api(page, "/extn/get/",
                             {"extension": "1", "version": "124", "get": "submit"})
            get_dt = time.time() - t0
            r = resp.get("json") or {}

            if not r:
                consecutive_fail += 1
                if consecutive_fail >= 5:
                    print("[loop] 5x fail → stop", flush=True); break
                await asyncio.sleep(5); continue
            consecutive_fail = 0

            if r.get("error"):
                if not r.get("time_out"):
                    print(f"[loop] fatal: {r}", flush=True); break
                error_count += 1
                wait = r["time_out"] / 1000
                idle = time.time() - last_activity
                if error_count == 1 or error_count % 10 == 0:
                    print(f"[loop] idle {wait:.0f}s (get {get_dt:.1f}s)", flush=True)
                if idle > 1200:
                    print("[loop] idle > 20m → stop", flush=True); break
                await asyncio.sleep(wait)
                continue

            error_count = 0
            cycle_t0 = time.time()

            if r.get("captcha"):
                if not await solve_captcha(page):
                    print("[loop] captcha fail → stop", flush=True); break
                last_activity = time.time()
                continue

            if r.get("teaser"):
                timer_val = float(r.get("timer", 5))
                await asyncio.sleep(timer_val + random.uniform(1, 3))
                st = await api(page, "/extn/status/", {"hash": r["hash"]})
                print(f"[teaser] {r.get('tfid')} → {st.get('json')} "
                      f"(get {get_dt:.1f}s, cycle {time.time()-cycle_t0:.1f}s)", flush=True)
                last_activity = time.time()

            elif r.get("popup"):
                q = parse_qs(urlparse(r["url"]).query)
                if "tzpha" in q:
                    pr = await api(page, "/extn/popup/",
                                   {"hash": q["tzpha"][0], "popup": "submit"})
                    pj = pr.get("json") or {}
                    await asyncio.sleep(float(pj.get("timer", 5)))
                    ch = await api(page, "/extn/popup-check/",
                                   {"hash": pj.get("hash", "")})
                    print(f"[popup] → {ch.get('json')} "
                          f"(get {get_dt:.1f}s, cycle {time.time()-cycle_t0:.1f}s)", flush=True)
                last_activity = time.time()

            # FIX: 0 → 0, missing → 30000
            wait_ms = r.get("time_out", DEFAULT_GET_TIMEOUT_MS)
            if wait_ms is None:
                wait_ms = DEFAULT_GET_TIMEOUT_MS
            if wait_ms > 0:
                await asyncio.sleep(wait_ms / 1000)

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
