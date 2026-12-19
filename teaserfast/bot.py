import os, re, time, random, asyncio, base64, signal, sys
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
MIN_IDLE_MS            = 800

# Jitter — human-like (was 0.2-0.6, too fast → server punish)
JITTER_MIN = 2.5
JITTER_MAX = 5.5

# Captcha retry
CAPTCHA_MAX_RETRY = 3

START_TIME = time.time()

def elapsed_s(): return time.time() - START_TIME
def time_up():   return MAX_RUNTIME > 0 and elapsed_s() >= MAX_RUNTIME

async def sleep_capped(seconds):
    """Sleep dengan cap MAX_RUNTIME."""
    if seconds <= 0:
        return
    if MAX_RUNTIME > 0:
        remaining = MAX_RUNTIME - elapsed_s()
        if remaining <= 0:
            return
        seconds = min(seconds, remaining)
    await asyncio.sleep(seconds)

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

def parse_cookie_string(cookie_str):
    cookies = []
    for part in cookie_str.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        n, v = part.split("=", 1)
        n, v = n.strip(), v.strip()
        if not n:
            continue
        cookies.append({
            "name": n, "value": v,
            "domain": ".teaserfast.ru", "path": "/",
        })
    return cookies

# ─── API VIA FETCH ────────────────────────────────────────────
async def api(page, path, data, timeout_ms=None, retries=3):
    if timeout_ms is None:
        timeout_ms = API_FETCH_TIMEOUT_MS
    if MAX_RUNTIME > 0:
        remaining_ms = int((MAX_RUNTIME - elapsed_s()) * 1000)
        if remaining_ms <= 0:
            return {"status": 0, "json": None, "text": "time_up", "aborted": True}
        timeout_ms = min(timeout_ms, remaining_ms)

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
    for attempt in range(CAPTCHA_MAX_RETRY):
        print(f"[captcha] attempt #{attempt+1}/{CAPTCHA_MAX_RETRY}", flush=True)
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
            await sleep_capped(4); continue

        # Check if captcha form exists (retry untuk render lambat)
        has_form = False
        for _ in range(3):
            has_form = await page.evaluate(
                "() => !!document.getElementById('captcha_img')")
            if has_form:
                break
            await asyncio.sleep(1)

        if not has_form:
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
            await sleep_capped(3); continue

        t_solve = time.time()
        try:
            pt = solve(img_bytes)
        except Exception as e:
            print(f"[captcha] solver exception: {e}", flush=True)
            await sleep_capped(3); continue
        solve_dt = time.time() - t_solve
        if not pt:
            print(f"[captcha] solver gagal ({solve_dt:.1f}s)", flush=True); continue
        x, y = pt
        print(f"[captcha] coord ({x},{y}) solved in {solve_dt:.1f}s", flush=True)

        # Extract sitekey + action dari DOM
        sitekey = await page.evaluate("""() => {
            const m = document.documentElement.innerHTML.match(
                /recaptcha\\/api\\.js\\?render=([A-Za-z0-9_\\-]+)/);
            return m ? m[1] : null;
        }""")

        action = await page.evaluate("""() => {
            const html = document.documentElement.innerHTML;
            let m = html.match(
                /execute\\([^,]+,\\s*\\{[^}]*action\\s*:\\s*['"]([a-zA-Z0-9_]+)['"]/);
            if (m) return m[1];
            m = html.match(/action\\s*:\\s*['"]([a-zA-Z0-9_]+)['"]/);
            if (m) return m[1];
            return 'submit';
        }""")

        token = ""
        if sitekey:
            try:
                token = await page.evaluate("""async ({key, action}) => {
                    return await new Promise((resolve) => {
                        const deadline = Date.now() + 15000;
                        const tick = () => {
                            if (typeof grecaptcha !== 'undefined' && grecaptcha.execute) {
                                grecaptcha.ready(() => {
                                    grecaptcha.execute(key, {action: action})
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
                }""", {"key": sitekey, "action": action})
            except Exception as e:
                print(f"[captcha] grecaptcha err: {e}", flush=True)

        if not token:
            print("[captcha] token kosong, ulangi", flush=True)
            await sleep_capped(2); continue

        print(f"[captcha] token ok ({len(token)} chars), action={action!r}",
              flush=True)

        js_on = fields.get("js_on") or str(time.localtime().tm_year)
        fields.update({
            "captha_r": f"{x}:{y}",
            "js_on": js_on,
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

        if re.search(r'class="[^"]*\balert_success\b[^"]*"', result_text):
            print("[captcha] ✅ SOLVED", flush=True); return True
        if "3 часа" in result_text or "через 3" in result_text:
            print("[captcha] ❌ LOCK 3 JAM", flush=True); return False

        print(f"[captcha] ❌ gagal: {result_text[:120]}", flush=True)
        await sleep_capped(2)
    return False

# ─── MAIN ─────────────────────────────────────────────────────
async def main():
    cookie_str = load_cookie_string()
    if not cookie_str:
        print("[init] ❌ cookie kosong — set env TEASERFAST_COOKIE "
              "atau buat cookies.txt", flush=True)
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
            user_agent=("Mozilla/5.0 (Linux; Android 10; K) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/126.0.0.0 Mobile Safari/537.36"),
            viewport={"width": 400, "height": 800},
            locale="ru-RU",
            timezone_id="Europe/Moscow",
            is_mobile=True,
            has_touch=True,
        )

        # Stealth init — hide webdriver & set fake plugins
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', {
                get: () => ['ru-RU', 'ru', 'en-US']
            });
            window.chrome = { runtime: {} };
        """)

        cookies = parse_cookie_string(cookie_str)
        if cookies:
            try:
                await context.add_cookies(cookies)
                print(f"[init] {len(cookies)} cookies loaded", flush=True)
            except Exception as e:
                print(f"[init] ❌ cookie add failed: {e}", flush=True)
                try: await browser.close()
                except: pass
                return 1

        page = await context.new_page()
        try:
            await page.goto(f"{SITE}/", wait_until="domcontentloaded",
                            timeout=30000)
        except Exception as e:
            print(f"[init] nav err: {e}", flush=True)

        # Account check
        acc = await api(page, "/extn/account/", {"extension": "1"})
        aj  = acc.get("json") or {}
        if not aj.get("success"):
            print(f"[login] ❌ session invalid: "
                  f"{acc.get('text','')[:200]}", flush=True)
            try: await browser.close()
            except: pass
            return 3

        print(f"[login] {aj.get('username')} | balance: {aj.get('balance')} | "
              f"today: {aj.get('earntoday')}", flush=True)

        if aj.get("appstatus") == 0:
            print("[login] ⚠️ appstatus=0 (pause) — lanjutkan loop", flush=True)

        # ─── LOOP ─────────────────────────────────────────────
        consecutive_fail = 0
        error_count      = 0
        last_activity    = time.time()
        claim_count      = 0
        print(f"[loop] start (MAX_RUNTIME={MAX_RUNTIME}s, "
              f"MAX_WAIT_MS={MAX_WAIT_MS}ms, "
              f"jitter={JITTER_MIN}-{JITTER_MAX}s)", flush=True)

        while True:
            if time_up():
                print(f"[loop] ⏱ MAX_RUNTIME ({elapsed_s():.0f}s) → exit",
                      flush=True)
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
                    try: await browser.close()
                    except: pass
                    return 4
                await sleep_capped(5); continue
            consecutive_fail = 0

            # ─── ERROR BRANCH ────────────────────────────────
            if r.get("error"):
                if not r.get("time_out"):
                    print(f"[loop] fatal: {r}", flush=True)
                    try: await browser.close()
                    except: pass
                    return 5
                error_count += 1
                base_wait = r["time_out"] / 1000
                idle = time.time() - last_activity
                if error_count == 1 or error_count % 10 == 0:
                    print(f"[loop] error_wait={base_wait:.0f}s "
                          f"get={get_dt:.1f}s err#{error_count}", flush=True)
                if idle > 1200:
                    print("[loop] idle > 20m → stop", flush=True)
                    break

                wait_ms = r["time_out"]
                if MAX_WAIT_MS > 0 and wait_ms > MAX_WAIT_MS:
                    print(f"[loop] cap time_out {wait_ms}ms → "
                          f"{MAX_WAIT_MS}ms", flush=True)
                    wait_ms = MAX_WAIT_MS
                wait = wait_ms / 1000

                # Exponential backoff on repeated errors
                if error_count >= 3:
                    backoff = min(60, 5 * (2 ** min(error_count - 3, 4)))
                    if backoff > wait:
                        print(f"[loop] backoff → {backoff}s", flush=True)
                        wait = backoff

                await sleep_capped(wait)
                continue

            error_count = 0

            # ─── CAPTCHA BRANCH ──────────────────────────────
            if r.get("captcha"):
                captcha_ok = False
                for attempt in range(CAPTCHA_MAX_RETRY):
                    if await solve_captcha(page):
                        captcha_ok = True
                        break
                    if attempt < CAPTCHA_MAX_RETRY - 1:
                        print(f"[loop] captcha retry "
                              f"{attempt+2}/{CAPTCHA_MAX_RETRY}", flush=True)
                        await sleep_capped(5)
                if not captcha_ok:
                    print("[loop] captcha fail → stop", flush=True)
                    try: await browser.close()
                    except: pass
                    return 6
                last_activity = time.time()

                # ✅ CRITICAL FIX: sleep time_out setelah captcha solved
                # (was: langsung get baru → server punish)
                wait_ms = r.get("time_out", DEFAULT_GET_TIMEOUT_MS)
                if wait_ms is None:
                    wait_ms = DEFAULT_GET_TIMEOUT_MS
                if wait_ms < MIN_IDLE_MS:
                    wait_ms = MIN_IDLE_MS
                if MAX_WAIT_MS > 0 and wait_ms > MAX_WAIT_MS:
                    print(f"[loop] cap captcha time_out {wait_ms}ms → "
                          f"{MAX_WAIT_MS}ms", flush=True)
                    wait_ms = MAX_WAIT_MS
                print(f"[loop] captcha solved → sleep {wait_ms/1000:.0f}s",
                      flush=True)
                await sleep_capped(wait_ms / 1000)
                continue

            # ─── TEASER BRANCH ───────────────────────────────
            if r.get("teaser"):
                t_get = t0
                t_claim = time.time()
                timer_val = float(r.get("timer", 5))
                fcs = bool(r.get("fcs", False))

                # Simulasi fcs (focus check)
                if fcs:
                    try: await page.bring_to_front()
                    except: pass

                # Sleep dengan mouse movement (simulasi human activity)
                end_sleep = (time.time() + timer_val +
                             random.uniform(JITTER_MIN, JITTER_MAX))
                while time.time() < end_sleep:
                    try:
                        await page.mouse.move(
                            random.randint(50, 350),
                            random.randint(50, 750),
                            steps=random.randint(5, 15),
                        )
                    except: pass
                    await asyncio.sleep(random.uniform(0.5, 1.5))

                if fcs:
                    try:
                        is_focused = await page.evaluate(
                            "() => document.hasFocus()")
                        if not is_focused:
                            print("[teaser] ⚠️ fcs=true, page not focused",
                                  flush=True)
                    except: pass

                st = await api(page, "/extn/status/", {"hash": r["hash"]})
                sj = st.get("json") or {}
                to = r.get("time_out", "N/A")

                if sj.get("success"):
                    earn = sj.get("earn", "?")
                    claim_count += 1
                    print(f"[teaser] ✅ earn={earn} time_out={to}ms "
                          f"timer={timer_val:.0f}s "
                          f"claim={time.time()-t_claim:.1f}s "
                          f"#{claim_count}", flush=True)
                elif sj.get("error") and sj.get("desc") == "viewed":
                    print(f"[teaser] ⚠️ already viewed "
                          f"claim={time.time()-t_claim:.1f}s", flush=True)
                else:
                    print(f"[teaser] ❌ error={sj} "
                          f"claim={time.time()-t_claim:.1f}s", flush=True)

                last_activity = time.time()

                # ✅ FIX: remaining time_out dari t_get (bukan dari now)
                wait_ms = r.get("time_out", DEFAULT_GET_TIMEOUT_MS) or MIN_IDLE_MS
                if wait_ms < MIN_IDLE_MS:
                    wait_ms = MIN_IDLE_MS
                if MAX_WAIT_MS > 0 and wait_ms > MAX_WAIT_MS:
                    print(f"[loop] cap post-claim time_out {wait_ms}ms → "
                          f"{MAX_WAIT_MS}ms", flush=True)
                    wait_ms = MAX_WAIT_MS

                elapsed_ms = (time.time() - t_get) * 1000
                remaining_ms = max(MIN_IDLE_MS, wait_ms - elapsed_ms)
                await sleep_capped(remaining_ms / 1000)
                continue

            # ─── POPUP BRANCH ────────────────────────────────
            if r.get("popup"):
                is_notice = bool(r.get("notice", False))
                url = r.get("url", "")
                q = parse_qs(urlparse(url).query)

                if "tzpha" in q:
                    t_claim = time.time()
                    pr = await api(page, "/extn/popup/",
                                   {"hash": q["tzpha"][0], "popup": "submit"})
                    pj = pr.get("json") or {}
                    if not pj.get("success"):
                        print(f"[popup] ❌ submit failed: {pj}", flush=True)
                        last_activity = time.time()
                        continue

                    timer_val = float(pj.get("timer", 5))
                    end_sleep = (time.time() + timer_val +
                                 random.uniform(JITTER_MIN, JITTER_MAX))
                    while time.time() < end_sleep:
                        try:
                            await page.mouse.move(
                                random.randint(50, 350),
                                random.randint(50, 750),
                                steps=random.randint(5, 10),
                            )
                        except: pass
                        await asyncio.sleep(random.uniform(0.5, 1.5))

                    ch = await api(page, "/extn/popup-check/",
                                   {"hash": pj.get("hash", "")})
                    cj = ch.get("json") or {}
                    if cj.get("success"):
                        earn = cj.get("earn", "?")
                        claim_count += 1
                        print(f"[popup] ✅ earn={earn} "
                              f"timer={timer_val:.0f}s "
                              f"claim={time.time()-t_claim:.1f}s "
                              f"#{claim_count}", flush=True)
                    else:
                        print(f"[popup] ❌ check failed: {cj}", flush=True)
                elif is_notice:
                    # ✅ FIX: handle notice — buka URL sebentar
                    print(f"[popup] notice → opening {url[:60]}...",
                          flush=True)
                    try:
                        new_page = await context.new_page()
                        await new_page.goto(url,
                                            wait_until="domcontentloaded",
                                            timeout=15000)
                        await asyncio.sleep(random.uniform(2, 5))
                        await new_page.close()
                    except Exception as e:
                        print(f"[popup] notice nav err: {e}", flush=True)

                last_activity = time.time()

                wait_ms = r.get("time_out", DEFAULT_GET_TIMEOUT_MS) or MIN_IDLE_MS
                if wait_ms < MIN_IDLE_MS:
                    wait_ms = MIN_IDLE_MS
                if MAX_WAIT_MS > 0 and wait_ms > MAX_WAIT_MS:
                    wait_ms = MAX_WAIT_MS

                elapsed_ms = (time.time() - t0) * 1000
                remaining_ms = max(MIN_IDLE_MS, wait_ms - elapsed_ms)
                await sleep_capped(remaining_ms / 1000)
                continue

            # ─── FALLBACK (unknown response) ─────────────────
            wait_ms = r.get("time_out", DEFAULT_GET_TIMEOUT_MS) or DEFAULT_GET_TIMEOUT_MS
            if wait_ms < MIN_IDLE_MS:
                wait_ms = MIN_IDLE_MS
            if MAX_WAIT_MS > 0 and wait_ms > MAX_WAIT_MS:
                wait_ms = MAX_WAIT_MS
            elapsed_ms = (time.time() - t0) * 1000
            remaining_ms = max(MIN_IDLE_MS, wait_ms - elapsed_ms)
            await sleep_capped(remaining_ms / 1000)

        print(f"[loop] total claims: {claim_count}", flush=True)
        try: await page.close()
        except: pass
        try: await browser.close()
        except: pass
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