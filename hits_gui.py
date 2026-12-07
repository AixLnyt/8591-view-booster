# -*- coding: utf-8 -*-
"""8591 多商品瀏覽量增量 GUI  v11
- 修正 萬/億 解析（1.1萬 -> 11000）
- 讀取優先抓頁面 __NUXT_DATA__ 精確 hit_count，失敗才用 API
- 新增商品可用空白/逗號分隔
執行： ..\\py\\.venv\\Scripts\\python.exe hits_gui.py
"""
import os, io, re, time, queue, random, threading
import tkinter as tk
from tkinter import ttk, messagebox
import requests
from PIL import Image, ImageTk

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(APP_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

BASE = "https://m.8591.com.tw"
DETAIL_PAGE = BASE + "/v3/mall/detail/"
BROWSE = BASE + "/v3/api/mall/browse"
DETAIL_API = BASE + "/v3/api/mall/detail"
AID = "3005"

UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
UA_DESK = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
UA_LIST = [UA_DESK, UA_MOBILE]
FIRE_HDR = {"User-Agent": UA_MOBILE, "Referer": "https://m.8591.com.tw/"}

THUMB_W, THUMB_H = 128, 96
PROG_W, PROG_H = 230, 22

PROXY_SOURCES = [
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt",
    "https://raw.githubusercontent.com/mmpx12/proxy-list/master/http.txt",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",
    "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/proxies.txt",
    "https://raw.githubusercontent.com/zloi-user/hideip.me/main/http.txt",
    "https://raw.githubusercontent.com/ALIILAPRO/Proxy/main/http.txt",
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&timeout=10000&country=all",
]

IP_RE = re.compile(r'^(\d{1,3}(?:\.\d{1,3}){3}):(\d+)$')
V_RE = re.compile(r'瀏覽\s*([\d.,]+)\s*([萬万億亿])?')
S_RE = re.compile(r'已售\s*([\d.,]+)\s*([萬万億亿])?')
# Nuxt payload 物件裡的值是索引，真值緊接在 } 之後
EXACT_RE = re.compile(
    r'"hit_count":\d+,"sell_count":\d+,"web_views":\d+,"mobile_views":\d+'
    r'(?:,"interest_count":\d+)?\}'
    r'((?:,\d+){4,5})')
HIT_RE = re.compile(r'"hit_count":(\d+),"sell_count":(\d+)')

FONT = ("Microsoft JhengHei", 10)
FONT_S = ("Microsoft JhengHei", 9)
MONO = ("Consolas", 11)

_UNITS = {"萬": 10000, "万": 10000, "億": 10 ** 8, "亿": 10 ** 8}
_SESSION = requests.Session()
_warm_done = [False]


def _rnd():
    return random.randint(100000, 999999)


def _to_int(x):
    """支援 11290 / '3472' / '1.1萬' / '3,472'。"""
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, (int, float)):
        return int(x)
    s = str(x).strip()
    if not s:
        return 0
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*([萬万億亿]?)", s)
    if not m:
        return 0
    try:
        num = float(m.group(1).replace(",", ""))
    except Exception:
        return 0
    if m.group(2):
        num *= _UNITS.get(m.group(2), 1)
    return int(round(num))


def _dig(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _dig(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _dig(v, key)
            if r is not None:
                return r
    return None


def _warm(ua):
    if _warm_done[0]:
        return
    try:
        _SESSION.get(BASE + "/v3/", headers={"User-Agent": ua,
                                             "Accept": "text/html"}, timeout=10)
        _warm_done[0] = True
    except Exception:
        pass


# 頁面請求的四種組合（(額外header, 是否加cache buster, 是否先暖機)）
PAGE_MODES = [
    ({"Accept": "text/html,application/xhtml+xml"}, False, True),
    ({"Accept": "text/html,application/xhtml+xml"}, True, True),
    ({}, False, False),
    ({}, True, False),
]
_best_mode = [0]


def _read_page(mid, ua):
    order = [_best_mode[0]] + [i for i in range(len(PAGE_MODES)) if i != _best_mode[0]]
    for i in order:
        extra, bust, warm = PAGE_MODES[i]
        if warm:
            _warm(ua)
        params = {"aid": AID}
        if bust:
            params["_"] = _rnd()
        hdr = dict({"User-Agent": ua}, **extra)
        try:
            r = _SESSION.get(DETAIL_PAGE + str(mid), params=params, headers=hdr, timeout=12)
        except Exception:
            continue
        t = r.text or ""
        m = EXACT_RE.search(t)
        if m:
            nums = [int(x) for x in m.group(1).split(",") if x]
            if len(nums) >= 4:
                hit, sell, web, mob = nums[0], nums[1], nums[2], nums[3]
                if hit == web + mob:            # 驗證，避免又抓到索引
                    _best_mode[0] = i
                    return hit, sell
        mv, ms = V_RE.search(t), S_RE.search(t)
        if mv and ms:
            _best_mode[0] = i
            return _to_int(mv.group(1) + (mv.group(2) or "")), \
                   _to_int(ms.group(1) + (ms.group(2) or ""))
    return None


def _read_api(mid, ua):
    r = requests.get(DETAIL_API, params={"mall_id": mid, "_": _rnd()},
                     headers={"User-Agent": ua, "Accept": "application/json"}, timeout=12)
    j = r.json()
    v = _dig(j, "page_view")
    if v is None:
        v = _dig(j, "hit_count")
    if v is None:
        return None
    return _to_int(v), _to_int(_dig(j, "sell_count"))


def read_counts(mid):
    """先精確（頁面）後寬鬆（API）；全失敗回 (None, None)。"""
    for _ in range(2):
        for ua in UA_LIST:
            for fn in (_read_page, _read_api):
                try:
                    res = fn(mid, ua)
                    if res is not None:
                        return res
                except Exception:
                    pass
        time.sleep(0.4)
    return None, None


def fetch_meta(mid):
    out = {"thumb": None, "game": None}
    for ua in UA_LIST:
        try:
            j = requests.get(DETAIL_API, params={"mall_id": mid, "_": _rnd()},
                             headers={"User-Agent": ua}, timeout=15).json()
        except Exception:
            continue
        if out["game"] is None:
            gs = _dig(j, "game_server")
            if not gs:
                g = _dig(j, "game_info") or {}
                try:
                    gn = g.get("game", {}).get("name")
                    sn = g.get("server", {}).get("name")
                    if gn:
                        gs = gn + ("/" + sn if sn else "")
                except Exception:
                    gs = None
            if gs:
                out["game"] = str(gs)
        if out["thumb"] is None:
            img = _dig(j, "ware_image")
            if isinstance(img, list) and img:
                u = img[0]
                if isinstance(u, dict):
                    u = u.get("url") or u.get("image") or ""
                if u:
                    out["thumb"] = u if u.startswith("http") else BASE + u
            elif isinstance(img, str) and img:
                out["thumb"] = img
        if out["game"] and out["thumb"]:
            break
    return out


def fmt_eta(sec):
    if sec is None or sec <= 0:
        return "—"
    sec = int(sec)
    if sec < 60:
        return "%ds" % sec
    if sec < 3600:
        return "%dm%02ds" % (sec // 60, sec % 60)
    if sec < 86400:
        return "%dh%02dm" % (sec // 3600, (sec % 3600) // 60)
    return "%dd%02dh" % (sec // 86400, (sec % 86400) // 3600)


def fmt_hms(sec):
    sec = int(sec)
    return "%02d:%02d:%02d" % (sec // 3600, (sec % 3600) // 60, sec % 60)


class Mall(object):
    def __init__(self, mid, target):
        self.mid = str(mid)
        self.target = int(target) if target else 0
        self.start = None
        self.cur = None
        self.sells = None
        self.start_sells = None
        self.hits = 0
        self.done = False
        self.t0 = None
        self.err = False
        self.ui = {}
        self.thumb_img = None
        self.tv = tk.StringVar(value=str(self.target))


class App(object):
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("8591 瀏覽量增量 v11")
        self.root.geometry("1320x950")
        self.malls = []
        self.running = False
        self.q = queue.Queue()
        self.qmax = 500
        self.logq = queue.Queue()
        self.last_used = {}
        self.total_hits = 0
        self.t_start = None
        self.timeout = 7.0
        self.workers_n = 120
        self.cooldown = 45.0
        self.rescan = 90.0
        self.poll = 15.0
        self.last_fetch = 0.0
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._tick()

    def _build(self):
        top = tk.Frame(self.root)
        top.pack(fill="x", padx=8, pady=6)

        def spin(label, val, w=6):
            tk.Label(top, text=label, font=FONT).pack(side="left")
            e = tk.Entry(top, width=w)
            e.insert(0, str(val))
            e.pack(side="left", padx=(2, 10))
            return e

        self.e_workers = spin("並發", 120)
        self.e_timeout = spin("逾時", 7)
        self.e_cool = spin("同IP重試", 45)
        self.e_rescan = spin("重掃", 90)
        self.e_poll = spin("讀取間隔", 15)

        self.btn_run = tk.Button(top, text="開始", width=8, command=self._toggle)
        self.btn_run.pack(side="left", padx=4)
        tk.Button(top, text="測試讀取", width=9, command=self._test_read).pack(side="left", padx=4)
        tk.Button(top, text="冷卻測試", width=9, command=self._cooldown_test).pack(side="left", padx=4)
        tk.Button(top, text="清空Log", width=8, command=self._clear_log).pack(side="left", padx=4)

        add = tk.Frame(self.root)
        add.pack(fill="x", padx=8)
        tk.Label(add, text="商品ID（用空白或換行分隔；可寫  id 目標）", font=FONT).pack(anchor="w")
        self.txt_ids = tk.Text(add, height=3, font=("Consolas", 10))
        self.txt_ids.pack(fill="x")
        row = tk.Frame(add)
        row.pack(fill="x", pady=3)
        tk.Label(row, text="預設目標", font=FONT).pack(side="left")
        self.e_target = tk.Entry(row, width=10)
        self.e_target.insert(0, "8000")
        self.e_target.pack(side="left", padx=(2, 8))
        tk.Button(row, text="新增商品", width=10, command=self._add_from_box).pack(side="left")
        tk.Button(row, text="全部移除", width=10, command=self._remove_all).pack(side="left", padx=6)

        wrap = tk.Frame(self.root)
        wrap.pack(fill="both", expand=True, padx=8, pady=4)
        self.canvas = tk.Canvas(wrap, highlightthickness=0)
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.table = tk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.table, anchor="nw")
        self.table.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        heads = ["縮圖", "商品ID / 遊戲伺服", "目前", "已售", "起始", "實漲", "命中", "目標",
                 "速度", "進度", "預計完成", ""]
        for c, name in enumerate(heads):
            tk.Label(self.table, text=name, font=("Microsoft JhengHei", 10, "bold"),
                     anchor="w").grid(row=0, column=c, sticky="w", padx=5, pady=2)

        tk.Label(self.root, text="Log", font=FONT).pack(anchor="w", padx=8)
        self.log = tk.Text(self.root, height=9, font=("Consolas", 9))
        self.log.pack(fill="both", expand=False, padx=8)
        self.status = tk.Label(self.root, text="待機", anchor="w", font=FONT)
        self.status.pack(fill="x", padx=8, pady=4)

    def _build_row(self, m, r):
        box = tk.Frame(self.table, width=THUMB_W, height=THUMB_H, bg="#e9e9e9",
                       highlightthickness=1, highlightbackground="#c0c0c0")
        box.grid(row=r, column=0, padx=5, pady=3, sticky="w")
        box.grid_propagate(False)
        lbl = tk.Label(box, bg="#e9e9e9", text="無圖", fg="#999")
        lbl.place(x=0, y=0, relwidth=1, relheight=1)
        if m.thumb_img:
            lbl.config(image=m.thumb_img, text="")
        m.ui["thumb"] = lbl

        idbox = tk.Frame(self.table)
        idbox.grid(row=r, column=1, sticky="w", padx=5)
        tk.Label(idbox, text=m.mid, font=MONO).pack(anchor="w")
        m.ui["game"] = tk.Label(idbox, text="遊戲伺服：…", font=FONT_S, fg="#777")
        m.ui["game"].pack(anchor="w")

        for key, col in (("cur", 2), ("sells", 3), ("start", 4), ("gain", 5), ("hits", 6)):
            m.ui[key] = tk.Label(self.table, text="—", font=MONO,
                                 fg=("#0a8a0a" if key == "gain" else "#000"))
            m.ui[key].grid(row=r, column=col, sticky="w", padx=5)

        tk.Entry(self.table, textvariable=m.tv, width=8, justify="center").grid(row=r, column=7, padx=5)

        m.ui["speed"] = tk.Label(self.table, text="—", font=MONO)
        m.ui["speed"].grid(row=r, column=8, sticky="w", padx=5)

        m.ui["prog"] = tk.Canvas(self.table, width=PROG_W, height=PROG_H, highlightthickness=0)
        m.ui["prog"].grid(row=r, column=9, padx=5)

        m.ui["eta"] = tk.Label(self.table, text="—", font=MONO, fg="#0a58ca")
        m.ui["eta"].grid(row=r, column=10, sticky="w", padx=5)

        tk.Button(self.table, text="X", width=3, font=FONT,
                  command=lambda mm=m: self._remove(mm)).grid(row=r, column=11, padx=4)

        self._draw_prog(m)

    def _rebuild_table(self):
        for w in self.table.grid_slaves():
            if int(w.grid_info()["row"]) > 0:
                w.destroy()
        for i, m in enumerate(self.malls, start=1):
            self._build_row(m, i)

    def _draw_prog(self, m):
        c = m.ui.get("prog")
        if not c:
            return
        c.delete("all")
        w, h = PROG_W, PROG_H
        frac = 0.0
        if m.target and m.cur:
            frac = min(1.0, float(m.cur) / float(m.target))
        c.create_rectangle(1, 1, w - 1, h - 1, fill="#ececec", outline="#c8c8c8")
        if frac > 0.005:
            c.create_rectangle(1, 1, max(3, int((w - 1) * frac)), h - 1, fill="#4cc24c", outline="")
        c.create_text(w // 2, h // 2, text="%d%%" % int(frac * 100),
                      font=("Microsoft JhengHei", 9, "bold"), fill="#222")

    # ---------------- 新增商品（空白分隔） ----------------
    def _add_from_box(self):
        raw = self.txt_ids.get("1.0", "end")
        toks = [t for t in re.split(r"[\s,;，、]+", raw) if t]
        if not toks:
            return
        default_target = self.e_target.get().strip() or "0"
        pending = None
        for t in toks:
            d = re.sub(r"[^\d]", "", t)
            if not d:
                continue
            if len(d) >= 7:                      # 7 位以上視為商品ID
                self._add_mall(d, default_target)
                pending = d
            elif pending:                        # 短數字 = 前一筆的目標
                for m in reversed(self.malls):
                    if m.mid == pending:
                        m.target = int(d)
                        m.tv.set(str(d))
                        break
                pending = None
        self.txt_ids.delete("1.0", "end")

    def _add_mall(self, mid, target):
        if any(m.mid == mid for m in self.malls):
            return
        m = Mall(mid, target)
        self.malls.append(m)
        self._build_row(m, len(self.malls))
        threading.Thread(target=self._load_meta, args=(m,), daemon=True).start()
        threading.Thread(target=self._baseline_one, args=(m,), daemon=True).start()

    def _remove(self, m):
        if m in self.malls:
            self.malls.remove(m)
            self._rebuild_table()

    def _remove_all(self):
        self.malls = []
        self._rebuild_table()

    def _load_meta(self, m):
        meta = fetch_meta(m.mid)
        gs = meta.get("game")
        self.root.after(0, lambda: m.ui.get("game") and
                        m.ui["game"].config(text="遊戲伺服：" + (gs or "—")))
        url = meta.get("thumb")
        if not url:
            return
        try:
            data = requests.get(url, headers={"User-Agent": UA_DESK}, timeout=20).content
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img = img.resize((THUMB_W, THUMB_H), Image.LANCZOS)
            m.thumb_img = ImageTk.PhotoImage(img)
            self.root.after(0, lambda: m.ui.get("thumb") and
                            m.ui["thumb"].config(image=m.thumb_img, text=""))
        except Exception:
            self._log("縮圖失敗 %s" % m.mid)

    def _baseline_one(self, m):
        v, s = read_counts(m.mid)
        if v is None:
            m.err = True
            self._log("讀取失敗 %s" % m.mid)
            return
        m.err = False
        m.cur, m.sells = v, s
        if m.start is None:
            m.start = v

    def _baseline_all(self):
        for m in list(self.malls):
            v, s = read_counts(m.mid)
            if v is not None:
                m.cur, m.sells, m.start, m.start_sells = v, s, v, s
                m.t0 = time.time()

    def _apply_settings(self):
        def gi(e, d):
            try:
                return type(d)(float(e.get()))
            except Exception:
                return d
        self.workers_n = int(gi(self.e_workers, 120))
        self.timeout = gi(self.e_timeout, 7.0)
        self.cooldown = gi(self.e_cool, 45.0)
        self.rescan = gi(self.e_rescan, 90.0)
        self.poll = gi(self.e_poll, 15.0)

    def _toggle(self):
        self._stop() if self.running else self._start()

    def _start(self):
        if not self.malls:
            messagebox.showinfo("提示", "請先新增商品")
            return
        self._apply_settings()
        for m in self.malls:
            m.hits = 0
            m.done = False
            m.t0 = time.time()
        self.running = True
        self.total_hits = 0
        self.t_start = time.time()
        self.btn_run.config(text="停止")
        self._log("=== 開始 ===")
        threading.Thread(target=self._baseline_all, daemon=True).start()
        threading.Thread(target=self._producer, daemon=True).start()
        for _ in range(self.workers_n):
            threading.Thread(target=self._worker, daemon=True).start()
        threading.Thread(target=self._monitor, daemon=True).start()

    def _stop(self):
        self.running = False
        self.btn_run.config(text="開始")
        self._log("=== 停止 ===")

    def _fetch_proxies(self):
        out = []
        for u in PROXY_SOURCES:
            try:
                for line in requests.get(u, timeout=20).text.splitlines():
                    line = line.strip()
                    if IP_RE.match(line):
                        out.append(line)
            except Exception:
                pass
        if os.path.isdir(DATA_DIR):
            for fn in os.listdir(DATA_DIR):
                if fn.startswith("proxies") and fn.endswith(".txt"):
                    try:
                        for line in open(os.path.join(DATA_DIR, fn), errors="ignore"):
                            line = line.strip()
                            if IP_RE.match(line):
                                out.append(line)
                    except Exception:
                        pass
        out = list(set(out))
        try:
            with open(os.path.join(DATA_DIR, "proxies_live.txt"), "w") as f:
                f.write("\n".join(out))
        except Exception:
            pass
        return out

    def _producer(self):
        while self.running:
            try:
                if self.q.qsize() < self.qmax and (time.time() - self.last_fetch) > self.rescan:
                    self.last_fetch = time.time()
                    batch = self._fetch_proxies()
                    random.shuffle(batch)
                    self._log("代理候選 %d 條" % len(batch))
                    for p in batch:
                        if not self.running or self.q.full():
                            break
                        if (time.time() - self.last_used.get(p, 0)) < self.cooldown:
                            continue
                        self.q.put(p)
            except Exception as e:
                self._log("掃描錯誤: %s" % e)
            time.sleep(1)

    def _worker(self):
        while self.running:
            try:
                p = self.q.get(timeout=1)
            except queue.Empty:
                continue
            proxies = {"http": "http://" + p, "https": "http://" + p}
            for m in list(self.malls):
                if not self.running:
                    break
                if m.done:
                    continue
                url = "%s?mall_id=%s&_=%d" % (BROWSE, m.mid, _rnd())
                try:
                    code = requests.get(url, headers=FIRE_HDR, timeout=self.timeout,
                                        proxies=proxies).status_code
                except Exception:
                    code = 0
                self.last_used[p] = time.time()
                if code == 200:
                    m.hits += 1
                    self.total_hits += 1
                    self._log("+1 %s via %s" % (m.mid, p))
                    try:
                        with open(os.path.join(DATA_DIR, "ok_%s.txt" % m.mid), "a") as f:
                            f.write(p + "\n")
                    except Exception:
                        pass

    def _monitor(self):
        while self.running:
            try:
                for m in list(self.malls):
                    v, s = read_counts(m.mid)
                    if v is None:
                        m.err = True
                        continue
                    m.err = False
                    m.cur, m.sells = v, s
                    if m.start is None:
                        m.start, m.start_sells, m.t0 = v, s, time.time()
                    try:
                        m.target = int(m.tv.get())
                    except Exception:
                        pass
                    if m.target and v >= m.target and not m.done:
                        m.done = True
                        self._log("★ %s 已達標 %d" % (m.mid, m.target))
            except Exception as e:
                self._log("monitor 錯誤: %s" % e)
            time.sleep(self.poll)

    def _test_read(self):
        mid = self.malls[0].mid if self.malls else "2405225225"

        def run():
            self._log("---- 測試讀取 %s ----" % mid)
            for i, (extra, bust, warm) in enumerate(PAGE_MODES):
                if warm:
                    _warm(UA_DESK)
                params = {"aid": AID}
                if bust:
                    params["_"] = _rnd()
                try:
                    r = _SESSION.get(DETAIL_PAGE + str(mid), params=params,
                                     headers=dict({"User-Agent": UA_DESK}, **extra),
                                     timeout=12)
                    t = r.text or ""
                    ex = EXACT_RE.search(t)
                    self._log("頁面模式%d HTTP %s len=%d payload=%s"
                              % (i, r.status_code, len(t), ex.group(0)[:60] if ex else "MISS"))
                except Exception as e:
                    self._log("頁面模式%d 例外 %s" % (i, e))
            v, s = read_counts(mid)
            self._log("==> read_counts = %s %s" % (v, s))
            meta = fetch_meta(mid)
            self._log("遊戲伺服 = %s" % meta.get("game"))

        threading.Thread(target=run, daemon=True).start()

    def _cooldown_test(self):
        def run():
            cands = self._fetch_proxies()
            random.shuffle(cands)
            m = self.malls[0] if self.malls else Mall("2398973614", 0)
            v0, _ = read_counts(m.mid)
            self._log("冷卻測試 baseline views=%s" % v0)
            for p in cands[:30]:
                url = "%s?mall_id=%s&_=%d" % (BROWSE, m.mid, _rnd())
                try:
                    if requests.get(url, headers=FIRE_HDR, timeout=7,
                                    proxies={"http": "http://" + p,
                                             "https": "http://" + p}).status_code != 200:
                        continue
                    time.sleep(2)
                    v1, _ = read_counts(m.mid)
                    self._log("代理 %s -> views %s (+%s)" % (p, v1, (v1 - v0) if (v1 and v0) else "?"))
                    if v1 and v0 and v1 > v0:
                        self._log("★ 找到乾淨可用代理：%s" % p)
                        return
                except Exception:
                    continue
            self._log("30 條都失敗")
        threading.Thread(target=run, daemon=True).start()

    def _log(self, s):
        self.logq.put(s)

    def _clear_log(self):
        self.log.delete("1.0", "end")

    def _drain(self):
        n = 0
        while n < 200:
            try:
                s = self.logq.get_nowait()
            except queue.Empty:
                break
            self.log.insert("end", time.strftime("[%H:%M:%S] ") + s + "\n")
            n += 1
        if n:
            lines = int(self.log.index("end-1c").split(".")[0])
            if lines > 3000:
                self.log.delete("1.0", "%d.0" % (lines - 2500))
            self.log.see("end")

    def _tick(self):
        try:
            self._drain()
            now = time.time()
            for m in self.malls:
                if m.cur is None:
                    m.ui["cur"].config(text="ERR", fg="#c00")
                    m.ui["sells"].config(text="ERR", fg="#c00")
                else:
                    m.ui["cur"].config(text=str(m.cur), fg="#000")
                    m.ui["sells"].config(text=str(m.sells))
                if m.start is not None:
                    m.ui["start"].config(text=str(m.start))
                gain = (m.cur - m.start) if (m.cur is not None and m.start is not None) else 0
                m.ui["gain"].config(text=("+%d" % gain) if gain else "0")
                m.ui["hits"].config(text=str(m.hits))
                eta_txt, spd_txt = "—", "—"
                if m.t0 and m.cur is not None:
                    el = now - m.t0
                    if el > 20 and gain > 0:
                        rate = gain / el
                        spd_txt = "%.2f/分" % (rate * 60)
                        if m.target and m.cur < m.target:
                            eta_txt = fmt_eta((m.target - m.cur) / rate)
                        elif m.target:
                            eta_txt = "達標"
                m.ui["speed"].config(text=spd_txt)
                m.ui["eta"].config(text=eta_txt)
                self._draw_prog(m)
            if self.running and self.t_start:
                self.status.config(text="執行中  %s   |   總命中 %d   |   佇列 %d"
                                        % (fmt_hms(now - self.t_start), self.total_hits, self.q.qsize()))
            elif not self.running:
                self.status.config(text="待機   商品 %d 筆" % len(self.malls))
        except Exception as e:
            self._log("tick 錯誤: %s" % e)
        self.root.after(1000, self._tick)

    def _on_close(self):
        self.running = False
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()