import os, time, random, asyncio, base64, signal, sys
from urllib.parse import urlparse, parse_qs
from solver import solve
from playwright.async_api import async_playwright

# ─── ENV DETECTION ────────────────────────────────────────────
IS_TERMUX = "com.termux" in os.environ.get("PREFIX", "")
if IS_TERMUX:
    os.environ.setdefault("PLAYWRIGHT_NODEJS_PATH",
                          "/data/data/com.termux/files/usr/bin/node")
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")

SITE = "https://teaserfast.ru"
CK   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cookies.txt")

CHROMIUM_PATH = None
if IS_TERMUX:
    p = "/data/data/com.termux/files/usr/bin/chromium-browser"
    if os.path.exists(p):
        CHROMIUM_PATH = p

# ─── CONFIG ───────────────────────────────────────────────────
MAX_RUNTIME            = int(os.environ.get("MAX_RUNTIME", "0"))       # 0 = infinite
API_FETCH_TIMEOUT_MS   = 30000
DEFAULT_GET_TIMEOUT_MS = 30000
MAX_WAIT_MS            = int(os.environ.get("MAX_WAIT_MS", "0"))       # 0 = honor full time_out

# Jitter timer — Level 1A: kecilkan jitter supaya claim lebih cepat
JITTER_MIN = 0.2
JITTER_MAX = 0.6

START_TIME = time.time()

def elapsed_s(): return time.time() - START_TIME
def time_up():   return MAX_RUNTIME > 0 and elapsed_s() >= MAX_RUNTIME

# ─── COOKIE ───────────────────────────────────────────────────
def load_cookie_string():
    env = os.environ.get("TEASERFAST_COOKIE", "").strip()
    if env:
        print("[init] cookie ← env TEASERFAST_COOKIE", flush=True)
        return env
    if os.path.exists(CK):
        raw = open(CK).read().strip()
        if raw:
            print(f"[init] cookie ← {CK}", flush=True)
            return raw
    return ""


# ─── API VIA FETCH (browser context) ──────────────────────────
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


# ─── CAPTCHA ──────────────────────────────────────────────────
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
            "() => { const i = document.getElementById('captcha_img'); "
            "return i ? i.src : null; }")
        if not img_src:
            print("[captcha] no img src", flush=True); return False

        try:
            img_b64 = await page.evaluate("""async (src) => {
                const res  = await fetch(src, {credentials: 'include'});
                const blob = await res.blob();
                const buf  = await blob.arrayBuffer();
                const bytes = new Uint8Array(buf);
                let bin = '';
                for (let i = 0; i < bytes.length; i++)
                    bin += String.fromCharCode(bytes[i]);
                return btoa(bin);
            }""", img_src)
            img_bytes = base64.b64decode(img_b64)
        except Exception as e:
            print(f"[captcha] img err: {e}", flush=True)
            await asyncio.sleep(3); continue

        open(f"cap_{attempt}.jpg", "wb").write(img_bytes)

        t_solve = time.time()
        pt = solve(img_bytes)
        solve_dt = time.time() - t_solve
        if not pt:
            print(f"[captcha] solver gagal ({solve_dt:.1f}s)", flush=True); continue
        x, y = pt
        print(f"[captcha] coord ({x},{y}) solved in {solve_dt:.1f}s", flush=True)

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
            "captha_r": f"{x}:{y}",
            "js_on": str(time.localtime().tm_year),
            "submit_captha": "submit",
            "captha_rc": token,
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


# ─── MAIN ─────────────────────────────────────────────────────
async def main():
    cookie_str = load_cookie_string()
    if not cookie_str:
        print("[init] ❌ cookie kosong — set secret TEASERFAST_COOKIE "
              "atau buat cookies.txt lokal", flush=True)
        return 2

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path=CHROMIUM_PATH,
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

        cookies = []
        for part in cookie_str.split("; "):
            if "=" in part:
                n, v = part.split("=", 1)
                cookies.append({
                    "name": n.strip(), "value": v.strip(),
                    "domain": ".teaserfast.ru", "path": "/",
                })
        if cookies:
            await context.add_cookies(cookies)
            print(f"[init] {len(cookies)} cookies loaded", flush=True)

        page = await context.new_page()
        try:
            await page.goto(f"{SITE}/", wait_until="domcontentloaded",
                            timeout=30000)
        except Exception as e:
            print(f"[init] nav err: {e}", flush=True)

        # cek akun
        acc = await api(page, "/extn/account/", {"extension": "1"})
        aj  = acc.get("json") or {}
        if not aj.get("success"):
            print(f"[login] ❌ session invalid: "
                  f"{acc.get('text','')[:200]}", flush=True)
            await browser.close()
            return 3

        print(f"[login] {aj.get('username')} | balance: {aj.get('balance')} | "
              f"today: {aj.get('earntoday')}", flush=True)

        # ─── LOOP ─────────────────────────────────────────────
        consecutive_fail = 0
        error_count      = 0
        last_activity    = time.time()
        print(f"[loop] mulai (MAX_RUNTIME={MAX_RUNTIME}s, MAX_WAIT_MS={MAX_WAIT_MS}ms)",
              flush=True)

        while True:
            if time_up():
                print(f"[loop] ⏱ MAX_RUNTIME tercapai "
                      f"({elapsed_s():.0f}s) → exit", flush=True)
                break

            t0   = time.time()
            resp = await api(page, "/extn/get/",
                             {"extension": "1", "version": "124",
                              "get": "submit"})
            get_dt = time.time() - t0
            r = resp.get("json") or {}

            if not r:
                consecutive_fail += 1
                if consecutive_fail >= 5:
                    print("[loop] 5x fail → stop", flush=True)
                    await browser.close()
                    return 4
                await asyncio.sleep(5); continue
            consecutive_fail = 0

            if r.get("error"):
                if not r.get("time_out"):
                    print(f"[loop] fatal: {r}", flush=True)
                    await browser.close()
                    return 5
                error_count += 1
                wait = r["time_out"] / 1000
                idle = time.time() - last_activity
                if error_count == 1 or error_count % 10 == 0:
                    print(f"[loop] error_wait={wait:.0f}s get={get_dt:.1f}s",
                          flush=True)
                if idle > 1200:
                    print("[loop] idle > 20m → stop", flush=True)
                    break

                # Level 2: cap time_out kalau MAX_WAIT_MS diset
                wait_ms = r["time_out"]
                if MAX_WAIT_MS > 0 and wait_ms > MAX_WAIT_MS:
                    print(f"[loop] cap time_out {wait_ms}ms → {MAX_WAIT_MS}ms",
                          flush=True)
                    wait = MAX_WAIT_MS / 1000

                sleep_s = wait
                if MAX_RUNTIME > 0:
                    remaining = MAX_RUNTIME - elapsed_s()
                    if remaining <= 0: break
                    sleep_s = min(sleep_s, remaining)
                await asyncio.sleep(sleep_s)
                continue

            error_count = 0

            if r.get("captcha"):
                if not await solve_captcha(page):
                    print("[loop] captcha fail → stop", flush=True)
                    await browser.close()
                    return 6
                last_activity = time.time()
                continue

            if r.get("teaser"):
                t_claim = time.time()
                timer_val = float(r.get("timer", 5))
                await asyncio.sleep(timer_val + random.uniform(JITTER_MIN, JITTER_MAX))
                st = await api(page, "/extn/status/", {"hash": r["hash"]})
                earn = (st.get("json") or {}).get("earn", "?")
                print(f"[teaser] earn={earn} get={get_dt:.1f}s "
                      f"timer={timer_val:.0f}s claim={time.time()-t_claim:.1f}s",
                      flush=True)
                last_activity = time.time()

            elif r.get("popup"):
                q = parse_qs(urlparse(r["url"]).query)
                if "tzpha" in q:
                    t_claim = time.time()
                    pr = await api(page, "/extn/popup/",
                                   {"hash": q["tzpha"][0], "popup": "submit"})
                    pj = pr.get("json") or {}
                    timer_val = float(pj.get("timer", 5))
                    await asyncio.sleep(timer_val + random.uniform(JITTER_MIN, JITTER_MAX))
                    ch = await api(page, "/extn/popup-check/",
                                   {"hash": pj.get("hash", "")})
                    earn = (ch.get("json") or {}).get("earn", "?")
                    print(f"[popup] earn={earn} get={get_dt:.1f}s "
                          f"timer={timer_val:.0f}s claim={time.time()-t_claim:.1f}s",
                          flush=True)
                last_activity = time.time()

            # FIX: time_out=0 → jangan tidur 30 detik
            wait_ms = r.get("time_out", DEFAULT_GET_TIMEOUT_MS)
            if wait_ms is None:
                wait_ms = DEFAULT_GET_TIMEOUT_MS

            # Level 2: cap time_out kalau MAX_WAIT_MS diset
            if MAX_WAIT_MS > 0 and wait_ms > MAX_WAIT_MS:
                print(f"[loop] cap post-claim time_out {wait_ms}ms → "
                      f"{MAX_WAIT_MS}ms", flush=True)
                wait_ms = MAX_WAIT_MS

            if wait_ms > 0:
                sleep_s = wait_ms / 1000
                if MAX_RUNTIME > 0:
                    remaining = MAX_RUNTIME - elapsed_s()
                    if remaining <= 0: break
                    sleep_s = min(sleep_s, remaining)
                await asyncio.sleep(sleep_s)

        await browser.close()
    return 0


if __name__ == "__main__":
    def _sigterm(signum, frame):
        print("[signal] SIGTERM → exit", flush=True)
        raise SystemExit(143)
    signal.signal(signal.SIGTERM, _sigterm)

    try:
        sys.exit(asyncio.run(main()) or 0)
    except KeyboardInterrupt:
        sys.exit(130)
