#!/usr/bin/env python3
import base64
import contextlib
import hashlib
import http.cookiejar
import io
import json
import os
import random
import re
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
BASE_URL = "https://rollercoin.com"
GAME_URL = BASE_URL + "/game"
DEFAULT_UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36"
)
WIB = timezone(timedelta(hours=7))

SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
]
RCON = [0x00, 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36, 0x6c, 0xd8, 0xab, 0x4d]


def _xtime(a):
    a <<= 1
    if a & 0x100:
        a ^= 0x11B
    return a & 0xFF


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


def _expand_key(key: bytes):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        temp = list(w[i - 1])
        if i % nk == 0:
            temp = temp[1:] + temp[:1]
            temp = [SBOX[b] for b in temp]
            temp[0] ^= RCON[i // nk]
        elif nk > 6 and i % nk == 4:
            temp = [SBOX[b] for b in temp]
        w.append([w[i - nk][j] ^ temp[j] for j in range(4)])
    return w, nr


def _encrypt_block(block: bytes, w, nr):
    s = list(block)
    def add_round_key(rnd):
        for c in range(4):
            for r in range(4):
                s[4 * c + r] ^= w[4 * rnd + c][r]
    add_round_key(0)
    for rnd in range(1, nr + 1):
        # SubBytes
        for i in range(16):
            s[i] = SBOX[s[i]]
        # ShiftRows (column-major layout: s[4*c+r])
        s[1], s[5], s[9], s[13] = s[5], s[9], s[13], s[1]
        s[2], s[6], s[10], s[14] = s[10], s[14], s[2], s[6]
        s[3], s[7], s[11], s[15] = s[15], s[3], s[7], s[11]
        if rnd != nr:
            # MixColumns
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                s[4 * c + 0] = _mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3]
                s[4 * c + 1] = a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3]
                s[4 * c + 2] = a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3)
                s[4 * c + 3] = _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)
        add_round_key(rnd)
    return bytes(s)


def aes_cbc_encrypt_b64(plaintext: str, key: bytes, iv: bytes = b"dYQ9R99bkKLsLHad") -> str:
    data = plaintext.encode("utf-8")
    pad = 16 - (len(data) % 16)
    data += bytes([pad]) * pad
    w, nr = _expand_key(key)
    prev = iv
    out = b""
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        enc = _encrypt_block(blk, w, nr)
        out += enc
        prev = enc
    return base64.b64encode(out).decode()


def game_key(uid: str) -> str:
    # nama field di JS: digit uid diurutkan + uid.slice(0, jumlah_digit) + jumlah_digit
    digits = [int(ch) for ch in uid if ch.isdigit()]
    if not digits:
        return hashlib.md5(b"defaultrollersid").hexdigest()
    prefix = uid[:len(digits)]
    raw = "".join(str(d) for d in sorted(digits)) + prefix + str(sum(digits))
    return hashlib.md5(raw.encode()).hexdigest()


def encode_start(game_number: int, uid: str) -> str:
    import json
    return aes_cbc_encrypt_b64(json.dumps({"game_number": game_number}, separators=(",", ":")), game_key(uid).encode())


def encode_result(power, time_ms, user_game_id, win_status, uid: str) -> str:
    import json
    payload = {"power": power, "time": time_ms, "user_game_id": user_game_id, "win_status": win_status}
    return aes_cbc_encrypt_b64(json.dumps(payload, separators=(",", ":")), game_key(uid).encode())

WS_URL = "wss://ws.rollercoin.com/cmd"


class WS:
    def __init__(self, url, user_agent="", origin="https://rollercoin.com", timeout=15):
        u = urllib.parse.urlsplit(url)
        self.host = u.hostname
        self.port = u.port or (443 if u.scheme == "wss" else 80)
        self.path = u.path + ("?" + u.query if u.query else "")
        self.sock = socket.create_connection((self.host, self.port), timeout=timeout)
        if u.scheme == "wss":
            ctx = ssl.create_default_context()
            self.sock = ctx.wrap_socket(self.sock, server_hostname=self.host)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {self.path} HTTP/1.1\r\n"
            f"Host: {self.host}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            f"Origin: {origin}\r\n"
            f"User-Agent: {user_agent}\r\n"
            "\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("closed during handshake")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        status = head.split(b"\r\n")[0].decode("utf-8", "replace")
        if " 101 " not in status:
            raise ConnectionError("handshake failed: " + status + " | " + head[:300].decode("utf-8", "replace"))
        self.buf = rest
        self.sock.settimeout(1.0)

    def _read_exact(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("socket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, text, opcode=1):
        payload = text.encode() if isinstance(text, str) else text
        mask = os.urandom(4)
        header = bytearray([0x80 | opcode])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def send_json(self, obj):
        self.send(json.dumps(obj))

    def recv_frame(self):
        b1, b2 = self._read_exact(2)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack(">H", self._read_exact(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", self._read_exact(8))[0]
        mask = self._read_exact(4) if masked else None
        payload = self._read_exact(n)
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return opcode, payload

    def recv_json(self, timeout=1.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                opcode, payload = self.recv_frame()
            except socket.timeout:
                continue
            if opcode == 9:
                self.send(payload, opcode=10)
                continue
            if opcode == 8:
                return {"__close__": payload.decode("utf-8", "replace")}
            if opcode == 1:
                text = payload.decode("utf-8", "replace")
                try:
                    return json.loads(text)
                except Exception:
                    return {"__raw__": text[:1000]}
        return None

    def close(self):
        try:
            self.send(b"", opcode=8)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass



def load_config():
    cfg = {
        "query_file": "query.txt",
        "user_agent": DEFAULT_UA,
        "timezone": "Asia/Jakarta",
        "proxy": None,
        "solver": {
            "solve_url": "http://127.0.0.1:8081/solve",
            "status_url": "http://127.0.0.1:8081/status",
            "timeout": 480,
            "poll_interval": 2,
        },
    }
    path = BASE_DIR / "config.json"
    if path.exists():
        try:
            user_cfg = json.loads(path.read_text(encoding="utf-8"))
            solver = user_cfg.pop("solver", None)
            cfg.update(user_cfg)
            if solver:
                cfg["solver"].update(solver)
        except Exception as e:
            print(f"[config] gagal baca config.json: {e}")
    return cfg


def read_query_line(path: Path):
    if not path.exists():
        return "", "", ""
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 3:
            return parts[0], parts[1], parts[2]
        if len(parts) == 2:
            return parts[0], parts[1], ""
        return "", parts[0], ""
    return "", "", ""


def write_query_line(path: Path, access: str, refresh: str, csrf: str):
    lines = []
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
    new_line = f"{access}|{refresh}|{csrf}"
    replaced = False
    for i, line in enumerate(lines):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        lines[i] = new_line
        replaced = True
        break
    if not replaced:
        lines.insert(0, new_line)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def jwt_payload(token: str):
    try:
        part = token.split(".")[1]
        part += "=" * (-len(part) % 4)
        return json.loads(base64.urlsafe_b64decode(part))
    except Exception:
        return {}


def jwt_exp(token: str) -> int:
    try:
        return int(jwt_payload(token).get("exp", 0))
    except Exception:
        return 0


def token_is_valid(token: str, leeway: int = 30) -> bool:
    exp = jwt_exp(token)
    return bool(exp) and exp > time.time() + leeway


def parse_iso_utc(value: str):
    if not value:
        return None
    s = value.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def mask(token: str, n: int = 18) -> str:
    if not token:
        return "(kosong)"
    return token[:n] + "..." if len(token) > n else token


def _now_wib():
    return datetime.now(timezone.utc).astimezone(WIB)


def _today_wib():
    return _now_wib().strftime("%Y-%m-%d")


class SolverError(Exception):
    pass


class GostSolver:
    def __init__(self, cfg):
        self.cfg = cfg
        self.solve_url = cfg.get("solve_url", "http://127.0.0.1:8081/solve")
        self.status_url = cfg.get("status_url", "http://127.0.0.1:8081/status").rstrip("/")
        self.timeout = int(cfg.get("timeout", 480))
        self.poll_interval = float(cfg.get("poll_interval", 2))

    def _post_json(self, url, payload, timeout=30):
        data = json.dumps(payload).encode()
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))

    def _get_json(self, url, timeout=30):
        req = urllib.request.Request(url, method="GET")
        req.add_header("Accept", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))

    def solve(self, url: str, user_agent: str, proxy: str | None = None):
        payload = {"url": url, "user_agent": user_agent}
        if proxy:
            payload["proxy"] = proxy
        print(f"[solver] minta solve Cloudflare: {url}")
        try:
            res = self._post_json(self.solve_url, payload)
        except Exception as e:
            raise SolverError(f"gagal hubungi gost solver {self.solve_url}: {e}")
        task_id = res.get("task_id")
        if not task_id:
            raise SolverError(f"respon solver tidak ada task_id: {res}")
        print(f"[solver] task {task_id} queued, polling status...")
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            time.sleep(self.poll_interval)
            try:
                st = self._get_json(f"{self.status_url}/{task_id}")
            except Exception as e:
                print(f"[solver] poll error: {e}")
                continue
            status = st.get("status")
            if status == "completed":
                print(f"[solver] selesai, dapat {len(st.get('cookies') or [])} cookies")
                return st.get("cookies") or [], st.get("user_agent") or user_agent
            if status == "failed":
                raise SolverError(f"solver gagal: {st.get('error')}")
        raise SolverError("timeout menunggu solver")


class RefreshError(Exception):
    pass


class LoginError(Exception):
    pass


class RollercoinAuth:
    def __init__(self, access_token="", refresh_token="", csrf_token="", config=None, query_path=None):
        self.cfg = config or load_config()
        self.query_path = Path(query_path) if query_path else BASE_DIR / self.cfg.get("query_file", "query.txt")
        self.user_agent = self.cfg.get("user_agent") or DEFAULT_UA
        self.timezone = self.cfg.get("timezone", "Asia/Jakarta")
        self.proxy = self.cfg.get("proxy")
        self.solver = GostSolver(self.cfg.get("solver", {}))

        self.access_token = (access_token or "").strip()
        self.refresh_token = (refresh_token or "").strip()
        self.csrf_token = (csrf_token or "").strip()

        self.jar = http.cookiejar.CookieJar()
        handlers = [urllib.request.HTTPCookieProcessor(self.jar)]
        if self.proxy:
            proxy_url = self._normalize_proxy(self.proxy)
            handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
        self.opener = urllib.request.build_opener(*handlers)
        self._lock = threading.RLock()

        if self.csrf_token:
            self._set_csrf_cookie(self.csrf_token, "2099-01-01T00:00:00Z")

    @staticmethod
    def _normalize_proxy(proxy: str) -> str:
        p = proxy.strip()
        if "://" in p:
            return p
        parts = p.split(":")
        if len(parts) == 4:
            host, port, user, pw = parts
            return f"http://{urllib.parse.quote(user, safe='')}:{urllib.parse.quote(pw, safe='')}@{host}:{port}"
        return "http://" + p

    def _set_csrf_cookie(self, token: str, expiration: str):
        value = urllib.parse.quote(
            json.dumps({"expiration": expiration, "token": token}, separators=(",", ":")), safe=""
        )
        ck = http.cookiejar.Cookie(
            version=0, name="x-csrf", value=value, port=None, port_specified=False,
            domain="rollercoin.com", domain_specified=True, domain_initial_dot=False,
            path="/", path_specified=True, secure=False, expires=None, discard=True,
            comment=None, comment_url=None, rest={}, rfc2109=False,
        )
        self.jar.set_cookie(ck)

    def _load_cookies(self, cookies):
        for c in cookies or []:
            name = c.get("name")
            if not name:
                continue
            domain = c.get("domain") or "rollercoin.com"
            path = c.get("path") or "/"
            expires = c.get("expiry", c.get("expires"))
            try:
                expires = int(expires) if expires is not None else None
            except Exception:
                expires = None
            ck = http.cookiejar.Cookie(
                version=0, name=name, value=c.get("value", ""), port=None, port_specified=False,
                domain=domain, domain_specified=True, domain_initial_dot=domain.startswith("."),
                path=path, path_specified=True, secure=bool(c.get("secure", True)),
                expires=expires, discard=expires is None, comment=None, comment_url=None,
                rest={}, rfc2109=False,
            )
            self.jar.set_cookie(ck)

    def _read_csrf_cookie(self):
        for c in self.jar:
            if c.name == "x-csrf" and "rollercoin" in (c.domain or ""):
                try:
                    data = json.loads(urllib.parse.unquote(c.value))
                    return data.get("token"), data.get("expiration")
                except Exception:
                    return c.value, None
        return None, None

    def _http(self, method, url, headers=None, body=None, timeout=30):
        data = body.encode("utf-8") if isinstance(body, str) else body
        req = urllib.request.Request(url, data=data, method=method)
        for k, v in (headers or {}).items():
            if v is not None:
                req.add_header(k, v)
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    @staticmethod
    def _is_cf_challenge(status, headers, raw):
        if status not in (403, 503):
            return False
        for k, v in (headers or {}).items():
            if k.lower() == "cf-mitigated" and "challenge" in str(v).lower():
                return True
        text = raw[:3000].decode("utf-8", "ignore").lower()
        return any(s in text for s in (
            "just a moment", "cf-challenge", "challenge-platform",
            "enable javascript and cookies", "cf_chl_opt",
        ))

    def _base_headers(self, with_json=False):
        h = {
            "Accept": "application/json",
            "X-Timezone": self.timezone,
            "Origin": BASE_URL,
            "Referer": GAME_URL,
            "User-Agent": self.user_agent,
        }
        if with_json:
            h["Content-Type"] = "application/json"
        return h

    def _handle_cf(self, status, headers, raw, url):
        if not self._is_cf_challenge(status, headers, raw):
            return False
        print(f"[cf] kena Cloudflare challenge (HTTP {status}) -> solve via gost/chorme")
        cookies, ua = self.solver.solve(GAME_URL, self.user_agent, self.proxy)
        self._load_cookies(cookies)
        if ua:
            self.user_agent = ua
        tok, exp = self._read_csrf_cookie()
        if tok:
            self.csrf_token = tok
        return True

    def _csrf_valid(self):
        tok, exp = self._read_csrf_cookie()
        if not tok:
            return False
        dt = parse_iso_utc(exp)
        if dt is None:
            return True
        return dt > datetime.now(timezone.utc)

    def ensure_csrf(self):
        if self._csrf_valid():
            tok, _ = self._read_csrf_cookie()
            self.csrf_token = tok
            return tok
        print("[csrf] cookie x-csrf kosong/expired -> GET /api/common/get-pixel")
        status, headers, raw = self._http("GET", BASE_URL + "/api/common/get-pixel", headers=self._base_headers())
        if self._handle_cf(status, headers, raw, BASE_URL + "/api/common/get-pixel"):
            status, headers, raw = self._http("GET", BASE_URL + "/api/common/get-pixel", headers=self._base_headers())
        tok, exp = self._read_csrf_cookie()
        if not tok and self.csrf_token:
            self._set_csrf_cookie(self.csrf_token, "2099-01-01T00:00:00Z")
            tok = self.csrf_token
        if not tok:
            raise LoginError(f"gagal dapat CSRF token (HTTP {status}): {raw[:200]!r}")
        self.csrf_token = tok
        self._persist()
        return tok

    def _persist(self):
        if not self.access_token and not self.refresh_token:
            return
        try:
            write_query_line(self.query_path, self.access_token, self.refresh_token, self.csrf_token)
        except Exception as e:
            print(f"[token] gagal simpan query.txt: {e}")

    def refresh(self):
        with self._lock:
            if not self.refresh_token:
                raise RefreshError("refresh token kosong (isi query.txt)")
            print(f"[auth] POST /api/auth/refresh (refresh_token={mask(self.refresh_token)})")
            body = json.dumps({"refresh_token": self.refresh_token, "platform": "web"})
            headers = self._base_headers(with_json=True)
            status, resp_headers, raw = self._http("POST", BASE_URL + "/api/auth/refresh", headers=headers, body=body)
            if self._handle_cf(status, resp_headers, raw, BASE_URL + "/api/auth/refresh"):
                status, resp_headers, raw = self._http("POST", BASE_URL + "/api/auth/refresh", headers=headers, body=body)
            try:
                data = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                raise RefreshError(f"respon refresh bukan JSON (HTTP {status}): {raw[:300]!r}")
            if not data.get("success"):
                err = data.get("error") or f"HTTP {status}"
                raise RefreshError(err)
            d = data.get("data") or {}
            new_access = d.get("access_token") or ""
            new_refresh = d.get("refresh_token") or ""
            if not new_access:
                raise RefreshError(f"respon refresh tidak berisi access_token: {data}")
            self.access_token = new_access
            if new_refresh:
                self.refresh_token = new_refresh
            self._persist()
            print(f"[auth] refresh OK. access={mask(self.access_token)} exp={self._fmt_exp(self.access_token)}")
            print(f"[auth] refresh_token baru={mask(self.refresh_token)} exp={self._fmt_exp(self.refresh_token)}")
            return self.access_token

    @staticmethod
    def _fmt_exp(token):
        exp = jwt_exp(token)
        if not exp:
            return "?"
        return datetime.fromtimestamp(exp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    def get_access_token(self):
        if not self.access_token or not token_is_valid(self.access_token):
            self.refresh()
        return self.access_token

    def api(self, method, path, json_body=None, auth=True, retry_401=True):
        url = path if path.startswith("http") else BASE_URL + path
        for attempt in range(3):
            csrf = self.ensure_csrf() if auth else None
            headers = self._base_headers(with_json=json_body is not None)
            if auth:
                token = self.get_access_token()
                headers["Authorization"] = f"Bearer {token}"
                headers["CSRF-Token"] = csrf
            body = json.dumps(json_body) if json_body is not None else None
            status, resp_headers, raw = self._http(method, url, headers=headers, body=body)
            if self._handle_cf(status, resp_headers, raw, url):
                continue
            if status == 401 and auth and retry_401:
                print("[auth] API balas 401 -> refresh token lalu retry")
                self.access_token = ""
                self.refresh()
                retry_401 = False
                continue
            try:
                data = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                data = {"success": False, "error": raw[:300].decode("utf-8", "replace")}
            if isinstance(data, dict):
                data["status"] = status
            return data
        raise LoginError("request gagal setelah beberapa percobaan")

    def login(self):
        print("[login] cek access token...")
        if self.access_token and token_is_valid(self.access_token):
            print(f"[login] access token masih valid s/d {self._fmt_exp(self.access_token)}")
        else:
            print("[login] access token kosong/expired -> login pakai refresh token")
            self.refresh()

        res = self.api("GET", "/api/profile/user-profile-data")
        if not res.get("success"):
            raise LoginError(f"login gagal: {res.get('error') or res}")
        data = res.get("data") or {}
        print("[login] BERHASIL!")
        print(f"        id    : {data.get('id')}")
        print(f"        name  : {data.get('name')}")
        print(f"        email : {data.get('email')}")
        print(f"        banned: {data.get('is_banned')}")
        return data


def claim_daily(auth: RollercoinAuth):
    res = auth.api("POST", "/api/season/collect-daily")
    if res.get("success"):
        data = res.get("data") or {}
        print(f"[daily] BERHASIL claim daily bonus | claim_date={data.get('claim_date')} | level_up={data.get('is_level_up')}")
        return True
    err = str(res.get("error") or "")
    if "already" in err.lower():
        print("[daily] sudah diklaim hari ini")
    else:
        print(f"[daily] gagal: {err or res} (HTTP {res.get('status')})")
    return False


def claim_quests(auth: RollercoinAuth):
    total = 0
    for qtype in ("daily", "weekly", "personalized"):
        try:
            res = auth.api("GET", f"/api/quests/tasks?type={qtype}")
        except Exception as e:
            print(f"[quest] gagal ambil quest {qtype}: {e}")
            continue
        if not res.get("success"):
            continue
        for t in (res.get("data") or {}).get("tasks") or []:
            if t.get("is_claimed") or t.get("blocked_tasks"):
                continue
            try:
                prog = int(t.get("progress") or 0)
                need = int(t.get("count_repeats") or 0)
            except Exception:
                continue
            if need <= 0 or prog < need:
                continue
            title = ((t.get("title") or {}).get("en") or t.get("type") or "").strip()
            try:
                r = auth.api("POST", "/api/quests/collect-tasks", json_body={"task_id": t.get("id"), "type": qtype})
            except Exception as e:
                print(f"[quest] error klaim {qtype} {title}: {e}")
                continue
            if r.get("success"):
                total += 1
                print(f"[quest] klaim {qtype}: {title} -> BERHASIL")
            else:
                print(f"[quest] gagal klaim {qtype}: {title} -> {r.get('error') or r.get('status')}")
    if total == 0:
        print("[quest] tidak ada reward quest yang siap diklaim")
    return total


def claim_achievements(auth: RollercoinAuth):
    total = 0
    try:
        res = auth.api("GET", "/api/main/achievements/tasks-progress")
    except Exception as e:
        print(f"[achievement] gagal ambil progress: {e}")
        return 0
    if not res.get("success"):
        print(f"[achievement] gagal ambil progress: {res.get('error')}")
        return 0
    groups = res.get("data") or {}
    ids = []
    for items in (groups.values() if isinstance(groups, dict) else []):
        for it in items or []:
            if it.get("is_completed") and not it.get("is_claimed") and it.get("id"):
                ids.append(it["id"])
    for aid in ids:
        try:
            r = auth.api("POST", "/api/main/achievements/claim", json_body={"id": aid})
        except Exception as e:
            print(f"[achievement] error klaim {aid}: {e}")
            continue
        if r.get("success"):
            total += 1
            print(f"[achievement] klaim {aid} -> BERHASIL")
        else:
            print(f"[achievement] gagal klaim {aid}: {r.get('error') or r.get('status')}")
    if total == 0:
        print("[achievement] tidak ada achievement yang siap diklaim")
    return total


def claim_puzzle_event(auth: RollercoinAuth):
    total = 0
    try:
        res = auth.api("GET", "/api/events/spin-event/tasks-list")
    except Exception as e:
        print(f"[event] gagal ambil task event: {e}")
        return 0
    if not res.get("success") or not (res.get("data") or {}).get("available"):
        print("[event] tidak ada event puzzle aktif / task kosong")
        return 0
    for t in (res.get("data") or {}).get("tasks") or []:
        if t.get("is_claimed"):
            continue
        try:
            prog = int(t.get("progress") or 0)
            need = int(t.get("count_repeats") or 0)
        except Exception:
            continue
        if need <= 0 or prog < need:
            continue
        title = ((t.get("title") or {}).get("en") or t.get("type") or "").strip()
        try:
            r = auth.api("POST", "/api/events/spin-event/claim-task", json_body={"task_id": t.get("id")})
        except Exception as e:
            print(f"[event] error klaim task {title}: {e}")
            continue
        if r.get("success"):
            total += 1
            print(f"[event] klaim task puzzle: {title} -> BERHASIL")
        else:
            print(f"[event] gagal klaim task {title}: {r.get('error') or r.get('status')}")
    if total == 0:
        print("[event] tidak ada task puzzle yang siap diklaim")
    return total


def claim_mystery_drops(auth: RollercoinAuth):
    try:
        res = auth.api("GET", "/api/mystery-boxes-drops/state")
        inst = ((res.get("data") or {}).get("instance")) if res.get("success") else None
        if not inst:
            return 0
        r = auth.api("POST", "/api/mystery-boxes-drops/collect", json_body={})
        if r.get("success"):
            print("[mystery] klaim drop mystery box -> BERHASIL")
            return 1
        print(f"[mystery] gagal klaim drop: {r.get('error') or r.get('status')}")
    except Exception as e:
        print(f"[mystery] error klaim drop: {e}")
    return 0


def open_mystery_boxes(auth: RollercoinAuth):
    opened = 0
    try:
        res = auth.api("GET", "/api/storage/inventory/mystery-boxes?skip=0&limit=50")
    except Exception as e:
        print(f"[mystery] gagal ambil inventory: {e}")
        return 0
    if not res.get("success"):
        return 0
    for it in (res.get("data") or {}).get("items") or []:
        if it.get("is_locked") or it.get("locked"):
            continue
        box_id = it.get("mystery_boxes_id") or it.get("_id")
        qty = int(it.get("quantity") or 0)
        if not box_id or qty <= 0:
            continue
        for _ in range(min(qty, 10)):
            try:
                r = auth.api("POST", "/api/mystery-boxes/open", json_body={"mystery_box_id": box_id, "quantity": 1})
            except Exception as e:
                print(f"[mystery] error buka box {box_id}: {e}")
                break
            if not r.get("success"):
                break
            opened += 1
    if opened:
        print(f"[mystery] buka {opened} mystery box -> BERHASIL")
    return opened


def open_loot_boxes(auth: RollercoinAuth):
    opened = 0
    try:
        res = auth.api("GET", "/api/storage/inventory/loot-boxes?sort=date&sort_direction=-1&skip=0&limit=24")
    except Exception as e:
        print(f"[lootbox] gagal ambil inventory: {e}")
        return 0
    if not res.get("success"):
        return 0
    for it in (res.get("data") or {}).get("items") or []:
        box_id = it.get("_id") or it.get("lootbox_id")
        qty = int(it.get("quantity") or 0)
        if not box_id or qty <= 0:
            continue
        for _ in range(min(qty, 10)):
            try:
                r = auth.api("POST", "/api/storage/inventory/loot-boxes/open",
                             json_body={"lootbox_id": box_id, "quantity": 1})
            except Exception as e:
                print(f"[lootbox] error buka {box_id}: {e}")
                break
            if not r.get("success"):
                break
            opened += 1
    if opened:
        print(f"[lootbox] buka {opened} loot box -> BERHASIL")
    return opened


def season_info(auth: RollercoinAuth):
    try:
        res = auth.api("GET", "/api/season/event-user-stats?info=all")
        cfg = auth.api("GET", "/api/season/event-config")
    except Exception as e:
        print(f"[season] gagal ambil info: {e}")
        return None
    if not res.get("success"):
        return None
    d = res.get("data") or {}
    c = cfg.get("data") or {}
    season = d.get("season") or c.get("season") or {}
    stats = d.get("user_stats") or {}
    return {
        "level": d.get("user_season_pass_level") or 0,
        "user_level": stats.get("user_level") or 0,
        "xp": stats.get("xp") or 0,
        "level_step": season.get("level_step") or 200,
        "max_level": season.get("max_general_levels_count") or 60,
    }


def claim_season_rewards(auth: RollercoinAuth):
    try:
        res = auth.api("GET", "/api/season/user-rewards?skip=0&limit=200")
        items = (res.get("data") or {}).get("items") or []
        ready = [it for it in items if it.get("is_ready_to_claim") and not it.get("is_claimed")]
        if not ready:
            print("[season] belum ada reward season yang siap diklaim")
            return 0
        r = auth.api("POST", "/api/season/claim-reward", json_body={"is_claim_all": True})
        if r.get("success"):
            print(f"[season] klaim {len(ready)} reward season -> BERHASIL")
            return len(ready)
        print(f"[season] gagal klaim reward season: {r.get('error') or r.get('status')}")
    except Exception as e:
        print(f"[season] error klaim reward: {e}")
    return 0


def show_season_progress(auth: RollercoinAuth):
    info = season_info(auth)
    if not info:
        return None
    step = int(info.get("level_step") or 200)
    xp = int(info.get("xp") or 0)
    lvl = int(info.get("user_level") or (xp // step + 1))
    to_next = step - (xp % step)
    print(f"[season] level {lvl}/{info.get('max_level')} | XP {xp} | {to_next} XP ke level berikutnya")
    return info


def check_expeditions(auth: RollercoinAuth):
    try:
        res = auth.api("GET", "/api/pets/user-pets?type=hamsters&skip=0&limit=1")
    except Exception as e:
        print(f"[ekspedisi] error cek hamster: {e}")
        return 0
    total = int((res.get("data") or {}).get("total") or 0) if res.get("success") else 0
    if total <= 0:
        print("[ekspedisi] tidak ada hamster -> skip")
        return 0
    claimed = 0
    try:
        ex = auth.api("GET", "/api/expeditions/user-expeditions")
    except Exception as e:
        print(f"[ekspedisi] error ambil expedition: {e}")
        return 0
    for ue in ex.get("data") or []:
        if not isinstance(ue, dict):
            continue
        eid = ue.get("users_expeditions_id")
        if not eid:
            continue
        finished = bool(ue.get("is_finished") or ue.get("can_claim"))
        end = ue.get("end_date") or ue.get("end_time")
        if not finished and end:
            dt = parse_iso_utc(str(end))
            finished = bool(dt and dt.timestamp() <= time.time())
        if not finished:
            continue
        try:
            r = auth.api("POST", "/api/expeditions/finish", json_body={"users_expeditions_id": eid})
            if r.get("success"):
                claimed += 1
                print(f"[ekspedisi] klaim expedition {eid} -> BERHASIL")
        except Exception as e:
            print(f"[ekspedisi] error finish: {e}")
    if claimed == 0:
        print("[ekspedisi] ada hamster, tapi tidak ada expedition selesai untuk diklaim")
    return claimed


def claim_gym(auth: RollercoinAuth):
    total = 0
    try:
        res = auth.api("GET", "/api/gym/user-config")
    except Exception as e:
        print(f"[gym] gagal ambil config: {e}")
        return 0
    if not res.get("success"):
        return 0
    d = res.get("data") or {}
    if d.get("is_hall_claimed") is False:
        try:
            r = auth.api("POST", "/api/gym/claim-free-hall", json_body={})
            if r.get("success"):
                total += 1
                print("[gym] klaim free hall -> BERHASIL")
        except Exception as e:
            print(f"[gym] error klaim free hall: {e}")
    now = time.time()
    for hall in d.get("halls") or []:
        for slot in hall.get("slots") or []:
            tr = slot.get("training")
            if not tr or tr.get("is_claimed"):
                continue
            finished = bool(tr.get("is_finished") or tr.get("can_claim") or tr.get("is_complete"))
            end = tr.get("end_date") or tr.get("end_time")
            if not finished and end:
                dt = parse_iso_utc(end)
                finished = bool(dt and dt.timestamp() <= now)
            if not finished:
                continue
            eq = slot.get("equipment") or {}
            pet = tr.get("pet") or {}
            body = {
                "users_gym_equipment_id": eq.get("users_gym_equipment_id"),
                "is_with_coach": bool(tr.get("is_with_coach")),
                "users_pets_id": pet.get("users_pets_id") or tr.get("users_pets_id"),
            }
            try:
                r = auth.api("POST", "/api/gym/claim-training", json_body=body)
                if r.get("success"):
                    total += 1
                    print("[gym] klaim training -> BERHASIL")
            except Exception as e:
                print(f"[gym] error klaim training: {e}")
    if total == 0:
        print("[gym] tidak ada reward gym yang siap diklaim")
    return total


def claim_forge(auth: RollercoinAuth):
    total = 0
    try:
        res = auth.api("GET", "/api/forge/user-crafting-list")
    except Exception as e:
        print(f"[forge] gagal ambil crafting list: {e}")
        return 0
    if not res.get("success"):
        return 0
    data = res.get("data")
    items = data if isinstance(data, list) else (data or {}).get("items") or []
    for it in items or []:
        offer_id = it.get("crafting_offer_id") or it.get("_id")
        if not offer_id:
            continue
        prog = it.get("progress") or {}
        done = bool(
            it.get("unclaimed_count")
            or it.get("unclaimedCount")
            or it.get("is_ready_to_claim")
            or prog.get("is_in_progress") is False
        )
        if not done:
            continue
        try:
            r = auth.api("POST", "/api/forge/claim", json_body={"crafting_offer_id": offer_id})
            if r.get("success"):
                total += 1
                print("[forge] klaim hasil craft -> BERHASIL")
        except Exception as e:
            print(f"[forge] error klaim craft: {e}")
    if total == 0:
        print("[forge] tidak ada hasil craft yang siap diklaim")
    return total


def claim_leaderboard(auth: RollercoinAuth):
    try:
        res = auth.api("GET", "/api/leaderboards/finished-leaderboard-info")
        if not res.get("success"):
            return 0
        d = res.get("data") or {}
        if not (d.get("rewards") or []):
            return 0
        r = auth.api("POST", "/api/leaderboards/claim-leaderboard-reward", json_body={})
        if r.get("success"):
            print("[leaderboard] klaim reward leaderboard -> BERHASIL")
            return 1
        print(f"[leaderboard] gagal klaim: {r.get('error') or r.get('status')}")
    except Exception as e:
        print(f"[leaderboard] error: {e}")
    return 0


def recharge_electricity_free(auth: RollercoinAuth):
    try:
        res = auth.api("GET", "/api/league/user-electricity-info")
        if not res.get("success"):
            return 0
        d = res.get("data") or {}
        active = int(d.get("active_cells_count") or 0)
        total = int(d.get("total_cells_count") or 0)
        free_cells = int(d.get("total_free_cells_count") or 0)
        if total and active >= total:
            return 0
        if free_cells <= 0 and int(d.get("user_batteries_count") or 0) <= 0:
            return 0
        r = auth.api("POST", "/api/league/recharge-electricity-free", json_body={})
        if r.get("success"):
            print("[listrik] recharge gratis -> BERHASIL")
            return 1
    except Exception as e:
        print(f"[listrik] error recharge gratis: {e}")
    return 0


def optimize_mining(auth: RollercoinAuth, profile: dict):
    try:
        leagues = (profile or {}).get("leagues_ids") or []
        if not leagues:
            return 0
        league_id = leagues[0]
        res = auth.api("GET", f"/api/league/user-settings?league_id={league_id}")
        if not res.get("success"):
            return 0
        settings = []
        changed = False
        for s in res.get("data") or []:
            target = 100 if s.get("currency") == "RLT" else 0
            if int(s.get("percent") or 0) != target:
                changed = True
            item = {"currency": s.get("currency"), "percent": target, "league_id": league_id}
            if s.get("_id"):
                item["_id"] = s.get("_id")
            settings.append(item)
        if not changed:
            print("[mining] setting sudah 100% RLT")
            return 0
        r = auth.api("POST", "/api/league/update-settings", json_body={"settings": settings})
        if r.get("success"):
            print("[mining] setting 100% power ke RLT -> BERHASIL")
            return 1
        print(f"[mining] gagal update settings: {r.get('error') or r.get('status')}")
    except Exception as e:
        print(f"[mining] error: {e}")
    return 0


def run_free_claims(auth: RollercoinAuth, profile: dict):
    print("\n[claim] ===== AUTO CLAIM FITUR GRATIS =====")
    actions = [
        ("quest", lambda: claim_quests(auth)),
        ("achievement", lambda: claim_achievements(auth)),
        ("event", lambda: claim_puzzle_event(auth)),
        ("mystery-drop", lambda: claim_mystery_drops(auth)),
        ("mystery-box", lambda: open_mystery_boxes(auth)),
        ("loot-box", lambda: open_loot_boxes(auth)),
        ("season", lambda: claim_season_rewards(auth)),
        ("gym", lambda: claim_gym(auth)),
        ("forge", lambda: claim_forge(auth)),
        ("leaderboard", lambda: claim_leaderboard(auth)),
        ("listrik", lambda: recharge_electricity_free(auth)),
        ("mining", lambda: optimize_mining(auth, profile)),
        ("ekspedisi", lambda: check_expeditions(auth)),
    ]
    for name, fn in actions:
        try:
            fn()
        except Exception as e:
            print(f"[claim] {name} error: {e}")


def quick_claim(auth: RollercoinAuth, profile: dict):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            claim_daily(auth)
        except Exception:
            pass
        try:
            run_free_claims(auth, profile)
        except Exception:
            pass
    for line in buf.getvalue().splitlines():
        if "BERHASIL" in line:
            print(line)


GAME_NAMES = {
    1: "Coinclick", 2: "Token Blaster", 3: "Flappy Rocket", 4: "Cryptonoid",
    5: "Coin-match", 6: "Crypto Hamster", 7: "2048 Coins", 8: "Coin-Flip",
    9: "Dr.Hamster", 10: "Token Surfer: Snow Ride", 11: "Lambo Rider",
    12: "Hamster Climber", 13: "Coin Fisher", 14: "Mission Hamspossible",
    15: "Crypto Hex",
}
GAME_DURATION = {
    1: 40, 2: 40, 3: 40, 4: 60, 5: 70, 6: 40, 7: 60, 8: 60, 9: 60,
    10: 60, 11: 60, 12: 60, 13: 60, 14: 60, 15: 60,
}
LEVEL_DURATION = {
    13: [40, 35, 35, 30, 25, 25, 25, 25, 25, 25],
    14: [45, 45, 40, 40, 35, 35, 30, 30, 25, 25],
    15: [30, 34, 38, 42, 46, 50, 54, 58, 62, 70],
}
GAME_REWARDS = {
    1: [0, 6000, 6000, 6000, 6000, 7200, 7200, 7200, 7200, 8400, 8400],
    2: [0, 32760, 36120, 38610, 42000, 44805, 47700, 50310, 53235, 56160, 70200],
    3: [0, 11880, 12960, 13650, 14700, 15750, 16800, 17850, 18900, 19950, 21000],
    4: [0, 33840, 34560, 36000, 37440, 38160, 39600, 54720, 55680, 57600, 58560],
    5: [0, 10800, 10980, 11160, 13230, 13440, 13650, 13860, 14070, 14280, 15630],
    6: [0, 30450, 32460, 34530, 36660, 38850, 41130, 43440, 45840, 48270, 50760],
    7: [0, 5040, 5355, 5670, 5985, 6300, 6615, 6930, 7245, 7560, 7875],
    8: [0, 5760, 5760, 5760, 7680, 8040, 8040, 8040, 10050, 10050, 10050],
    9: [0, 15060, 16470, 17790, 19020, 20130, 21150, 22050, 22920, 23670, 24330],
    10: [0, 17640, 19110, 20580, 22050, 23520, 24990, 26460, 27930, 29400, 30870],
    11: [0, 32640, 34875, 37125, 39360, 41595, 43845, 46080, 48315, 50565, 52800],
    12: [0, 12750, 14850, 16650, 18600, 20400, 22350, 24300, 26250, 28200, 30000],
    13: [0, 12750, 14850, 16650, 18600, 20400, 22350, 24300, 26250, 28200, 30000],
    14: [0, 35000, 40000, 45000, 50000, 55000, 60000, 65000, 70000, 75000, 80000],
    15: [0, 12750, 14850, 16650, 18600, 20400, 22350, 24300, 26250, 28200, 30000],
}
REST_START_HOUR = 4
REST_END_HOUR = 6
REST_END_MINUTE = 30
LOSE_CHANCE = 0.10


class GameError(Exception):
    pass


def game_duration(gid: int, level: int) -> int:
    if gid in LEVEL_DURATION:
        arr = LEVEL_DURATION[gid]
        return arr[min(max(level, 1), len(arr)) - 1]
    return GAME_DURATION.get(gid, 60)


def load_game_state(path: Path):
    today = _today_wib()
    data = {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    if not isinstance(data, dict) or data.get("date") != today:
        data = {
            "date": today,
            "played": 0,
            "wins": 0,
            "losses": 0,
            "last_loss_game": None,
        }
        save_game_state(path, data)
        print(f"[game] hari baru {today}")
    return data


def save_game_state(path: Path, data: dict):
    try:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    except Exception as e:
        print(f"[game] gagal simpan state: {e}")


def fetch_game_quests(auth: RollercoinAuth):
    out = []
    try:
        res = auth.api("GET", "/api/quests/tasks?type=daily")
    except Exception as e:
        print(f"[game] gagal ambil quest: {e}")
        return out
    if not res.get("success"):
        return out
    for t in (res.get("data") or {}).get("tasks") or []:
        if t.get("type") != "games_by_number" or t.get("is_claimed"):
            continue
        if t.get("blocked_tasks"):
            continue
        ad = t.get("additional_data") or {}
        try:
            gid = int(ad.get("game_id") or 0)
        except Exception:
            gid = 0
        if gid <= 0:
            continue
        need = int(t.get("count_repeats") or 0) - int(t.get("progress") or 0)
        if need > 0:
            out.append({
                "game_id": gid,
                "remaining": need,
                "name": ad.get("game_name") or GAME_NAMES.get(gid, str(gid)),
            })
    return out


class GameSession:
    def __init__(self, auth: RollercoinAuth, uid: str):
        self.auth = auth
        self.uid = uid
        self.ws = None
        self.games = {}
        self.last_played = None

    def connect(self):
        self.close()
        token = self.auth.get_access_token()
        url = WS_URL + "?token=" + urllib.parse.quote(token, safe="")
        self.ws = WS(url, user_agent=self.auth.user_agent)
        self._send("profile_data")
        self._send("games_data_request")
        deadline = time.time() + 10
        while time.time() < deadline:
            msg = self.ws.recv_json(timeout=1.0)
            if not msg:
                continue
            if "__close__" in msg:
                raise GameError(f"WS ditutup saat handshake: {msg['__close__']}")
            if msg.get("cmd") == "games_data_response":
                self._apply_games(msg.get("cmdval") or [])
                return
        raise GameError("tidak dapat games_data_response dari WS")

    def close(self):
        if self.ws:
            try:
                self.ws.close()
            except Exception:
                pass
            self.ws = None

    def _send(self, cmd, cmdval=None):
        payload = {"cmd": cmd}
        if cmdval is not None:
            payload["cmdval"] = cmdval
        self.ws.send_json(payload)

    def _wait(self, wanted, timeout=12):
        deadline = time.time() + timeout
        while time.time() < deadline:
            msg = self.ws.recv_json(timeout=1.0)
            if not msg:
                continue
            if "__close__" in msg:
                raise GameError(f"WS ditutup: {msg['__close__']}")
            if msg.get("cmd") in wanted:
                return msg
        return None

    def _apply_games(self, arr):
        for g in arr or []:
            try:
                gid = int(g.get("game_number"))
            except Exception:
                continue
            lvl = g.get("level") or {}
            self.games[gid] = {
                "level": int(lvl.get("level") or 1),
                "progress": int(lvl.get("progress") or 0),
                "size": int(lvl.get("size") or 3),
                "cool_down": int(g.get("cool_down") or 0),
                "cool_down_max": int(g.get("cool_down_max") or 30),
            }

    def refresh_games(self, timeout=6):
        self._send("games_data_request")
        msg = self._wait({"games_data_response"}, timeout=timeout)
        if msg:
            self._apply_games(msg.get("cmdval") or [])
            return True
        return False

    def play_one(self, gid: int, deliberate_loss: bool = False):
        info = self.games.get(gid)
        if not info:
            return {"ok": False, "game": gid, "error": "data game tidak ada"}
        if info.get("cool_down", 0) > 0:
            return {"ok": False, "game": gid, "error": "masih cooldown"}
        enc = encode_start(gid, self.uid)
        res = self.auth.api("POST", f"/api/game/encode-start-game-data/{self.uid}?seccode=", json_body={"data": enc})
        if not res.get("success"):
            return {"ok": False, "game": gid, "error": f"encode-start: {res.get('error') or res.get('status')}"}
        self._send("game_start_request", res.get("data"))
        msg = self._wait({"game_start_response", "game_finished_error", "notice_error"}, timeout=12)
        if not msg or msg.get("cmd") != "game_start_response":
            cmd = msg.get("cmd") if msg else "timeout"
            return {"ok": False, "game": gid, "error": f"tidak ada game_start_response ({cmd})"}
        start = msg.get("cmdval") or {}
        if int(start.get("cool_down") or 0) > 0:
            return {"ok": False, "game": gid, "error": "masih cooldown"}
        user_game_id = start.get("user_game_id")
        gnum = int(start.get("game_number") or gid)
        level = int((start.get("level") or {}).get("level") or 1)
        level = max(1, min(level, 10))
        rewards = GAME_REWARDS.get(gnum) or [0] * 11
        reward = rewards[min(level, len(rewards) - 1)]
        duration = game_duration(gnum, level)
        wait_s = duration + random.uniform(2.0, 4.5)
        win = not deliberate_loss
        end_at = time.time() + wait_s
        while time.time() < end_at:
            try:
                self.ws.recv_json(timeout=min(1.0, max(0.1, end_at - time.time())))
            except ConnectionError as e:
                return {"ok": False, "game": gnum, "error": f"WS putus saat nunggu game: {e}"}
        power = reward if win else 0
        win_status = 3 if win else 2
        enc_res = encode_result(power, int(time.time() * 1000), user_game_id, win_status, self.uid)
        res = self.auth.api("POST", f"/api/game/encode-data/{self.uid}", json_body={"data": enc_res})
        if not res.get("success"):
            return {"ok": False, "game": gnum, "error": f"encode-data: {res.get('error') or res.get('status')}"}
        self._send("game_end_request", res.get("data"))
        end_msg = self._wait({"game_finished_accepted", "game_finished_error", "notice_error"}, timeout=15)
        if not end_msg:
            return {"ok": False, "game": gnum, "error": "timeout nunggu game_finished"}
        if end_msg.get("cmd") != "game_finished_accepted":
            return {"ok": False, "game": gnum, "error": f"finish ditolak: {json.dumps(end_msg)[:220]}"}
        acc = end_msg.get("cmdval") or {}
        got_power = int(acc.get("power") or 0)
        got_status = int(acc.get("win_status") or 0)
        gs = self.games.setdefault(gnum, {"level": level, "progress": 0, "size": 3, "cool_down": 0, "cool_down_max": 30})
        gs["cool_down"] = int(gs.get("cool_down_max") or 30) or 30
        gs["progress"] = int(gs.get("progress") or 0) + 1
        if gs["progress"] >= int(gs.get("size") or 3):
            gs["progress"] = 0
            gs["level"] = min(10, int(gs.get("level") or 1) + 1)
        try:
            self.refresh_games(timeout=5)
        except Exception:
            pass
        return {
            "ok": True,
            "game": gnum,
            "name": GAME_NAMES.get(gnum, str(gnum)),
            "level": level,
            "win": got_status == 3,
            "power": got_power,
            "duration": acc.get("duration"),
        }


def _available_games(sess: GameSession):
    return [gid for gid, info in sess.games.items() if int(info.get("cool_down") or 0) <= 0]


def _level_of(sess: GameSession, gid: int) -> int:
    return int((sess.games.get(gid) or {}).get("level") or 1)


def count_level10(sess: GameSession) -> int:
    return sum(1 for info in sess.games.values() if int(info.get("level") or 1) >= 10)


def choose_game(sess: GameSession, quests):
    available = _available_games(sess)
    if not available:
        return None
    for q in sorted(quests, key=lambda x: -x["remaining"]):
        if q["remaining"] > 0 and q["game_id"] in available:
            return q["game_id"]
    not10 = [g for g in available if _level_of(sess, g) < 10]
    if not10:
        lowest = min(_level_of(sess, g) for g in not10)
        pool = [g for g in not10 if _level_of(sess, g) == lowest]
    else:
        pool = available
    if len(pool) > 1 and getattr(sess, "last_played", None) in pool:
        alt = [g for g in pool if g != sess.last_played]
        if alt:
            pool = alt
    gid = random.choice(pool)
    sess.last_played = gid
    return gid


def pick_loss_victim(sess: GameSession, quests, state):
    if random.random() >= LOSE_CHANCE:
        return None
    if count_level10(sess) < 3:
        return None
    quest_ids = {q["game_id"] for q in quests if q["remaining"] > 0}
    eligible = [
        g for g in _available_games(sess)
        if _level_of(sess, g) >= 10 and g not in quest_ids and g != state.get("last_loss_game")
    ]
    if not eligible:
        return None
    victim = random.choice(eligible)
    state["last_loss_game"] = victim
    return victim


def min_cooldown(sess: GameSession) -> float:
    cds = [int(info.get("cool_down") or 0) for info in sess.games.values()]
    if not cds:
        return 5.0
    m = min(cds)
    if m <= 0:
        return 1.0
    return min(m, 35) + random.uniform(0.3, 0.8)


def run_auto_games(auth: RollercoinAuth, profile: dict):
    uid = (profile or {}).get("id") or ""
    if not uid:
        print("[game] uid tidak ada -> skip auto game")
        return None

    state_path = BASE_DIR / "game_state.json"
    state = load_game_state(state_path)

    while True:
        now_wib = _now_wib()
        rest_end = now_wib.replace(hour=REST_END_HOUR, minute=REST_END_MINUTE, second=0, microsecond=0)
        rest_start = now_wib.replace(hour=REST_START_HOUR, minute=0, second=0, microsecond=0)
        if rest_start <= now_wib < rest_end:
            print(f"[game] jam istirahat ({now_wib.strftime('%H:%M')} WIB) -> tidak main game")
            return state

        session_target = random.randint(8, 20)
        print(f"[game] mulai sesi: target {session_target} game | total hari ini {state['played']}")

        quests = fetch_game_quests(auth)
        if quests:
            print("[game] target quest: " + ", ".join(f"{q['name']} ({q['remaining']}x menang)" for q in quests))
        else:
            print("[game] target quest game: -")

        sess = GameSession(auth, uid)
        try:
            sess.connect()
        except Exception as e:
            print(f"[game] gagal connect WS: {e}")
            return state

        lvl_txt = ", ".join(f"{GAME_NAMES.get(g, g)} L{(sess.games[g] or {}).get('level', 1)}" for g in sorted(sess.games))
        print(f"[game] level sekarang: {lvl_txt}")
        print(f"[game] game level 10: {count_level10(sess)}/15 | kalah sengaja hanya di game level 10 (setelah >=3 lvl10)")

        played = wins = losses = power_total = 0
        fail_streak = 0
        try:
            while played < session_target:
                victim = pick_loss_victim(sess, quests, state)
                if victim is not None:
                    gid = victim
                    deliberate_loss = True
                else:
                    gid = choose_game(sess, quests)
                    deliberate_loss = False
                if gid is None:
                    wait_s = min_cooldown(sess)
                    print(f"[game] semua game cooldown, tunggu {wait_s:.1f}s...")
                    time.sleep(wait_s)
                    try:
                        sess.refresh_games()
                    except Exception as e:
                        print(f"[game] refresh games gagal: {e}")
                        break
                    continue
                try:
                    res = sess.play_one(gid, deliberate_loss=deliberate_loss)
                except Exception as e:
                    res = {"ok": False, "game": gid, "error": str(e)}
                if not res.get("ok"):
                    fail_streak += 1
                    print(f"[game] gagal main game {gid}: {res.get('error')}")
                    if fail_streak >= 3:
                        print("[game] 3x gagal berturut-turut -> hentikan sesi")
                        break
                    time.sleep(random.uniform(2.0, 6.0))
                    try:
                        sess.refresh_games()
                    except Exception:
                        try:
                            print("[game] reconnect WS...")
                            sess.connect()
                        except Exception as e2:
                            print(f"[game] reconnect gagal: {e2}")
                    continue
                fail_streak = 0
                played += 1
                state["played"] = int(state["played"]) + 1
                if res.get("win"):
                    wins += 1
                    state["wins"] = int(state.get("wins") or 0) + 1
                    for q in quests:
                        if q["game_id"] == res.get("game") and q["remaining"] > 0:
                            q["remaining"] -= 1
                    quests = [q for q in quests if q["remaining"] > 0]
                else:
                    losses += 1
                    state["losses"] = int(state.get("losses") or 0) + 1
                power_total += int(res.get("power") or 0)
                save_game_state(state_path, state)
                status = "MENANG" if res.get("win") else "kalah sengaja"
                print(
                    f"[game] #{played}/{session_target} {res.get('name')} lv{res.get('level')} -> {status} "
                    f"+{res.get('power')} power | lvl10 {count_level10(sess)}/15 | total {state['played']}"
                )
                quick_claim(auth, profile)
                if played < session_target:
                    pause = random.uniform(2.0, 5.0)
                    if random.random() < 0.10:
                        pause += random.uniform(5.0, 15.0)
                    print(f"[game] jeda {pause:.1f}s...")
                    time.sleep(pause)
        finally:
            sess.close()

        print(
            f"[game] sesi selesai: {played} game | menang {wins}, kalah {losses} | "
            f"total power +{power_total} | total hari ini {state['played']}"
        )
        if played == 0:
            print("[game] tidak bisa main lagi -> berhenti dulu")
            return state
        state = load_game_state(state_path)
        pause = random.uniform(5.0, 15.0)
        print(f"[game] istirahat {pause:.0f}s lalu lanjut sesi berikutnya...")
        time.sleep(pause)


LOOP_DELAY_MIN = 30
LOOP_DELAY_MAX = 120


def _seconds_until_next_day_wib() -> float:
    now = _now_wib()
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60.0, (nxt - now).total_seconds()) + random.uniform(300, 900)


def _sleep_with_info(seconds: float, reason: str = ""):
    mins = seconds / 60.0
    if reason:
        print(f"[loop] {reason} -> tidur {mins:.1f} menit...")
    else:
        print(f"[loop] tidur {mins:.1f} menit...")
    end = time.time() + seconds
    while True:
        left = end - time.time()
        if left <= 0:
            break
        time.sleep(min(left, 30.0))


def _run_cycle(auth: RollercoinAuth):
    try:
        profile = auth.login()
    except RefreshError:
        raise
    except LoginError as e:
        print(f"[loop] login gagal (sementara): {e}")
        return False
    except Exception as e:
        print(f"[loop] error tak terduga saat login: {e}")
        return False

    try:
        claim_daily(auth)
        run_free_claims(auth, profile)
        show_season_progress(auth)
        run_auto_games(auth, profile)
        claim_quests(auth)
        claim_season_rewards(auth)
        show_season_progress(auth)
    except RefreshError:
        raise
    except Exception as e:
        print(f"[loop] error saat siklus: {e}")
    return True


def main():
    cfg = load_config()
    query_path = BASE_DIR / cfg.get("query_file", "query.txt")
    access, refresh, csrf = read_query_line(query_path)

    if not refresh and not access:
        print(f"query.txt tidak ada / kosong: {query_path}")
        print("Isi dengan refresh token dari browser:")
        print("  localStorage.getItem('refreshToken')")
        sys.exit(1)

    print(f"[init] query file : {query_path}")
    print(f"[init] refresh    : {mask(refresh)} exp={RollercoinAuth._fmt_exp(refresh)}")
    print(f"[init] access     : {mask(access)} exp={RollercoinAuth._fmt_exp(access)}")
    print(f"[init] csrf       : {mask(csrf)}")
    print("[init] mode loop abadi ON (Ctrl+C untuk stop)")

    auth = RollercoinAuth(access, refresh, csrf, config=cfg, query_path=query_path)

    while True:
        try:
            ok = _run_cycle(auth)
        except RefreshError as e:
            print(f"\n[GAGAL] refresh token ditolak server: {e}")
            print("Kemungkinan refresh token sudah dirotasi / session sudah tidak aktif.")
            print("Ambil ulang dari browser (tutup tab RollerCoin dulu supaya tidak dirotasi lagi):")
            print("  copy(localStorage.getItem('refreshToken'))")
            print("lalu paste ke query.txt dan jalankan ulang: python3 bot.py")
            sys.exit(2)
        except KeyboardInterrupt:
            print("\n[loop] dihentikan manual.")
            sys.exit(0)

        if ok:
            wait_s = random.uniform(LOOP_DELAY_MIN, LOOP_DELAY_MAX)
            _sleep_with_info(wait_s, "istirahat antar siklus")
        else:
            _sleep_with_info(120.0, "retry setelah error")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[loop] dihentikan manual.")