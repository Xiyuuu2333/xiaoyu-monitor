"""Xiaoyu Windows Lightweight Desktop Widget (Tkinter + LAN HTTP Dashboard)."""
from __future__ import annotations

import datetime as dt
import json
import socket
import sys
import threading
import tkinter as tk
from tkinter import simpledialog
from pathlib import Path
from typing import Any

import actions
import config
from collector import MonitorCollector
from icons import load_button_icons
from server import start_lan_server

STATE_FILE = Path(__file__).parent / "widget_state.json"

# Theme palette (Obsidian Dark Glass)
BG = "#12151e"
CARD = "#191e2b"
BORDER = "#2a3245"
TEXT = "#e8ecf4"
MUTED = "#8b95a9"
OK = "#34d399"
WARN = "#fbbf24"
ERR = "#f87171"
ACCENT = "#60a5fa"
BTN_BG = "#22293a"
BTN_HOVER = "#2d374e"
BAR_BG = "#252c3d"

FONT_MAIN = ("Microsoft YaHei UI", 11)
FONT_BOLD = ("Microsoft YaHei UI", 11, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 13, "bold")
FONT_SMALL = ("Microsoft YaHei UI", 10)
FONT_TINY = ("Microsoft YaHei UI", 9)
BAR_WIDTH = 380
BAR_HEIGHT = 9


def _bar_color(pct: float) -> str:
    if pct >= 90:
        return ERR
    if pct >= 78:
        return WARN
    return OK


class ProgressBar(tk.Canvas):
    def __init__(self, master, width=BAR_WIDTH, height=BAR_HEIGHT, **kwargs):
        super().__init__(
            master, width=width, height=height, bg=BAR_BG, highlightthickness=0, **kwargs
        )
        self._bar_w = width
        self._bar_h = height
        self._rect = self.create_rectangle(0, 0, 0, height, fill=OK, width=0)

    def set_value(self, pct: float, color: str | None = None) -> None:
        p = max(0.0, min(100.0, float(pct)))
        w = int(self._bar_w * p / 100.0)
        self.coords(self._rect, 0, 0, w, self._bar_h)
        self.itemconfig(self._rect, fill=color or _bar_color(p))


class XiaoyuDesktopWidget:
    def __init__(self) -> None:
        self.collector = MonitorCollector()
        self.httpd = None
        try:
            self.httpd = start_lan_server(self.collector)
        except OSError:
            pass  # Port already bound

        self.state = self._load_state()
        self.mini_mode: bool = bool(self.state.get("mini_mode", False))
        self.topmost: bool = bool(self.state.get("topmost", True))
        self._drag_x = 0
        self._drag_y = 0
        self._poll_busy = False

        self.root = tk.Tk()
        self.root.title("夕小语监控")
        self.root.overrideredirect(True)
        self.root.configure(bg=BORDER)
        self.root.attributes("-alpha", 0.94)
        self.root.attributes("-topmost", self.topmost)
        self.icons = load_button_icons(size=40)

        self._build_ui()
        self._build_context_menu()
        self._apply_geometry()
        self._apply_mode()
        self._tick()

    def _load_state(self) -> dict[str, Any]:
        if STATE_FILE.exists():
            try:
                return json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save_state(self) -> None:
        try:
            data = {
                "x": self.root.winfo_x(),
                "y": self.root.winfo_y(),
                "mini_mode": self.mini_mode,
                "topmost": self.topmost,
            }
            STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _apply_geometry(self) -> None:
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        x = self.state.get("x", max(20, sw - 460))
        y = self.state.get("y", 28)
        self.root.geometry(f"+{x}+{y}")

    def _make_btn(self, parent, text: str, cmd, padx=10, pady=5, fg=TEXT, icon=None) -> tk.Label:
        kw: dict[str, Any] = {
            "text": f" {text}" if icon else text,
            "font": FONT_SMALL,
            "fg": fg,
            "bg": BTN_BG,
            "padx": padx,
            "pady": pady,
            "cursor": "hand2",
        }
        if icon is not None:
            kw["image"] = icon
            kw["compound"] = "left"
        lbl = tk.Label(parent, **kw)
        lbl.bind("<Button-1>", lambda e: cmd())
        lbl.bind("<Enter>", lambda e: lbl.config(bg=BTN_HOVER))
        lbl.bind("<Leave>", lambda e: lbl.config(bg=BTN_BG))
        return lbl

    def _make_app_tile(self, parent, text: str, cmd, icon=None) -> tuple[tk.Frame, tk.Label]:
        """Phone app-icon style tile: big icon on top, centered text below, uniform size."""
        tile = tk.Frame(parent, bg=BTN_BG, padx=6, pady=10, cursor="hand2")
        ico_lbl = tk.Label(tile, image=icon, bg=BTN_BG, cursor="hand2") if icon else tk.Label(tile, text="★", font=FONT_TITLE, fg=ACCENT, bg=BTN_BG, cursor="hand2")
        ico_lbl.pack(pady=(0, 6))
        txt_lbl = tk.Label(tile, text=text, font=FONT_TINY, fg=TEXT, bg=BTN_BG, cursor="hand2")
        txt_lbl.pack()

        def _enter(_e):
            tile.config(bg=BTN_HOVER)
            ico_lbl.config(bg=BTN_HOVER)
            txt_lbl.config(bg=BTN_HOVER)

        def _leave(_e):
            tile.config(bg=BTN_BG)
            ico_lbl.config(bg=BTN_BG)
            txt_lbl.config(bg=BTN_BG)

        for w in (tile, ico_lbl, txt_lbl):
            w.bind("<Button-1>", lambda _e: cmd())
            w.bind("<Enter>", _enter)
            w.bind("<Leave>", _leave)
        return tile, txt_lbl

    def _build_ui(self) -> None:
        # Outer 1px border frame
        self.container = tk.Frame(self.root, bg=BG, padx=14, pady=12)
        self.container.pack(fill="both", expand=True, padx=1, pady=1)

        # --- Title bar (draggable) ---
        self.title_bar = tk.Frame(self.container, bg=BG)
        self.title_bar.pack(fill="x")

        self.title_lbl = tk.Label(
            self.title_bar, text="✦ 夕小语 · 监控", font=FONT_TITLE, fg=TEXT, bg=BG, cursor="fleur"
        )
        self.title_lbl.pack(side="left")

        for w in (self.title_bar, self.title_lbl):
            w.bind("<Button-1>", self._start_drag)
            w.bind("<B1-Motion>", self._on_drag)
            w.bind("<ButtonRelease-1>", lambda e: self._save_state())

        # Header controls
        ctrl = tk.Frame(self.title_bar, bg=BG)
        ctrl.pack(side="right")

        self.btn_pin = self._make_btn(
            ctrl, "📌", self._toggle_topmost, padx=5, pady=1, fg=ACCENT if self.topmost else MUTED
        )
        self.btn_pin.pack(side="left", padx=2)

        self.btn_mini = self._make_btn(ctrl, "—", self._toggle_mini, padx=6, pady=1, fg=MUTED)
        self.btn_mini.pack(side="left", padx=2)

        btn_ref = self._make_btn(ctrl, "↻", lambda: self._tick(force_usage=True), padx=5, pady=1, fg=MUTED)
        btn_ref.pack(side="left", padx=2)

        btn_close = self._make_btn(ctrl, "×", self._quit, padx=6, pady=1, fg=MUTED)
        btn_close.pack(side="left", padx=(2, 0))

        # --- Mini bar (shown only when collapsed) ---
        self.mini_frame = tk.Frame(self.container, bg=BG)
        self.mini_lbl = tk.Label(
            self.mini_frame, text="加载中...", font=FONT_SMALL, fg=TEXT, bg=BG, anchor="w"
        )
        self.mini_lbl.pack(fill="x", pady=(4, 0))

        # --- Full body ---
        self.body = tk.Frame(self.container, bg=BG)

        # Sub-header (LAN IP + uptime)
        self.sub_lbl = tk.Label(
            self.body, text="主机加载中...", font=FONT_SMALL, fg=MUTED, bg=BG, anchor="w"
        )
        self.sub_lbl.pack(fill="x", pady=(2, 6))

        # 1. System Resources Card
        sys_card = tk.Frame(self.body, bg=CARD, padx=12, pady=10)
        sys_card.pack(fill="x", pady=(0, 8))

        self.cpu_lbl = self._metric_row(sys_card, "CPU")
        self.cpu_bar = ProgressBar(sys_card, width=BAR_WIDTH)
        self.cpu_bar.pack(fill="x", pady=(3, 7))

        self.ram_lbl = self._metric_row(sys_card, "内存")
        self.ram_bar = ProgressBar(sys_card, width=BAR_WIDTH)
        self.ram_bar.pack(fill="x", pady=(3, 7))

        self.disk_lbl = self._metric_row(sys_card, "C 盘")
        self.disk_bar = ProgressBar(sys_card, width=BAR_WIDTH)
        self.disk_bar.pack(fill="x", pady=(3, 0))

        # 1.5 Dedicated Temperature Monitor Card
        temp_card = tk.Frame(self.body, bg=CARD, padx=12, pady=10)
        temp_card.pack(fill="x", pady=(0, 8))
        tk.Label(temp_card, text="温度监控", font=FONT_SMALL, fg=MUTED, bg=CARD, anchor="w").pack(
            fill="x", pady=(0, 6)
        )
        temp_grid = tk.Frame(temp_card, bg=CARD)
        temp_grid.pack(fill="x")
        for col in range(3):
            temp_grid.columnconfigure(col, weight=1, uniform="temp_cell")

        self.temp_vals: dict[str, tk.Label] = {}
        for col, (tkey, tlabel) in enumerate((("cpu_c", "CPU"), ("gpu_c", "核显"), ("ssd_c", "硬盘"))):
            cell = tk.Frame(temp_grid, bg=BG, padx=8, pady=6)
            cell.grid(row=0, column=col, sticky="ew", padx=3)
            tk.Label(cell, text=tlabel, font=FONT_TINY, fg=MUTED, bg=BG).pack()
            val_lbl = tk.Label(cell, text="--", font=FONT_BOLD, fg=MUTED, bg=BG)
            val_lbl.pack(pady=(2, 0))
            self.temp_vals[tkey] = val_lbl

        # 2. Services Grid
        svc_card = tk.Frame(self.body, bg=CARD, padx=12, pady=10)
        svc_card.pack(fill="x", pady=(0, 8))
        tk.Label(svc_card, text="服务运行态", font=FONT_SMALL, fg=MUTED, bg=CARD, anchor="w").pack(
            fill="x", pady=(0, 6)
        )

        grid = tk.Frame(svc_card, bg=CARD)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        self.svc_labels: dict[str, tuple[tk.Label, tk.Label]] = {}
        svc_defs = [
            ("astrbot", "AstrBot", 0, 0),
            ("neronet", "NeroNet", 0, 1),
            ("onebot_ws", "OneBot WS", 1, 0),
            ("qq", "QQ NT", 1, 1),
            ("clash", "Clash", 2, 0),
            ("antigravity", "Antigravity", 2, 1),
        ]
        for key, title, r, c in svc_defs:
            cell = tk.Frame(grid, bg=BG, padx=8, pady=5)
            cell.grid(row=r, column=c, sticky="ew", padx=3, pady=3)
            dot = tk.Label(cell, text="●", font=("Segoe UI", 10), fg=MUTED, bg=BG)
            dot.pack(side="left")
            tk.Label(cell, text=f" {title}", font=FONT_SMALL, fg=TEXT, bg=BG).pack(side="left")
            meta = tk.Label(cell, text="-", font=FONT_SMALL, fg=MUTED, bg=BG)
            meta.pack(side="right")
            self.svc_labels[key] = (dot, meta)

        # 3. API Usage Card
        api_card = tk.Frame(self.body, bg=CARD, padx=12, pady=10)
        api_card.pack(fill="x", pady=(0, 8))

        api_hdr = tk.Frame(api_card, bg=CARD)
        api_hdr.pack(fill="x", pady=(0, 6))
        self.api_title = tk.Label(
            api_hdr, text="API 本月估算（本地账本）", font=FONT_SMALL, fg=MUTED, bg=CARD
        )
        self.api_title.pack(side="left")

        # Gemini
        gem_row = tk.Frame(api_card, bg=CARD)
        gem_row.pack(fill="x")
        self.gem_title = tk.Label(gem_row, text="Gemini ($10)", font=FONT_SMALL, fg=TEXT, bg=CARD)
        self.gem_title.pack(side="left")
        gem_bill = tk.Label(gem_row, text="账单↗", font=FONT_SMALL, fg=ACCENT, bg=CARD, cursor="hand2")
        gem_bill.pack(side="right")
        gem_bill.bind("<Button-1>", lambda e: actions.open_ai_studio_billing())
        self.gem_val = tk.Label(gem_row, text="-", font=FONT_SMALL, fg=TEXT, bg=CARD)
        self.gem_val.pack(side="right", padx=(0, 8))

        self.gem_bar = ProgressBar(api_card, width=BAR_WIDTH)
        self.gem_bar.pack(fill="x", pady=(3, 3))
        self.gem_sub = tk.Label(api_card, text="-", font=FONT_TINY, fg=MUTED, bg=CARD, anchor="w")
        self.gem_sub.pack(fill="x", pady=(0, 7))

        # Qwen
        qwen_row = tk.Frame(api_card, bg=CARD)
        qwen_row.pack(fill="x")
        tk.Label(qwen_row, text="Qwen (¥20)", font=FONT_SMALL, fg=TEXT, bg=CARD).pack(side="left")
        qwen_bill = tk.Label(qwen_row, text="账单↗", font=FONT_SMALL, fg=ACCENT, bg=CARD, cursor="hand2")
        qwen_bill.pack(side="right")
        qwen_bill.bind("<Button-1>", lambda e: actions.open_bailian_billing())
        self.qwen_val = tk.Label(qwen_row, text="-", font=FONT_SMALL, fg=TEXT, bg=CARD)
        self.qwen_val.pack(side="right", padx=(0, 8))

        self.qwen_bar = ProgressBar(api_card, width=BAR_WIDTH)
        self.qwen_bar.pack(fill="x", pady=(3, 3))
        self.qwen_sub = tk.Label(api_card, text="-", font=FONT_TINY, fg=MUTED, bg=CARD, anchor="w")
        self.qwen_sub.pack(fill="x", pady=(0, 7))

        # Antigravity local activity reference
        self.agy_sub = tk.Label(
            api_card,
            text="Antigravity: 本地活跃参考加载中...",
            font=FONT_TINY,
            fg=MUTED,
            bg=CARD,
            anchor="w",
        )
        self.agy_sub.pack(fill="x")

        # 4. Quick Launchers (3x2 uniform smartphone app-icon grid)
        app_grid = tk.Frame(self.body, bg=BG)
        app_grid.pack(fill="x", pady=(2, 0))
        for col in range(3):
            app_grid.columnconfigure(col, weight=1, uniform="app_tile")

        tile_defs = [
            ("AstrBot 控制台", actions.open_astrbot_webui, "astrbot", 0, 0),
            ("NeroNet", actions.open_neronet_webui, "neronet", 0, 1),
            ("Antigravity", actions.launch_antigravity, "antigravity", 0, 2),
            ("重启后端", self._on_restart, "restart", 1, 0),
            ("日志目录", actions.open_logs_dir, "logs", 1, 1),
            ("局域网监控页", actions.open_lan_dashboard, "web", 1, 2),
        ]
        for text, cmd, ikey, r, c in tile_defs:
            tile, txt_lbl = self._make_app_tile(app_grid, text, cmd, icon=self.icons.get(ikey))
            tile.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            if ikey == "restart":
                self.btn_restart = txt_lbl

    def _metric_row(self, parent, title: str) -> tk.Label:
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x")
        tk.Label(row, text=title, font=FONT_SMALL, fg=MUTED, bg=CARD).pack(side="left")
        val = tk.Label(row, text="-", font=FONT_SMALL, fg=TEXT, bg=CARD)
        val.pack(side="right")
        return val

    def _build_context_menu(self) -> None:
        self.menu = tk.Menu(self.root, tearoff=0, bg=CARD, fg=TEXT, activebackground=BTN_HOVER)
        self.menu.add_command(label="立即刷新", command=lambda: self._tick(force_usage=True))
        self.menu.add_command(label="校准 Gemini 余额...", command=self._calibrate_gemini_balance)
        self.menu.add_command(label="切换迷你条 / 完整卡片", command=self._toggle_mini)
        self.menu.add_command(label="切换窗口置顶", command=self._toggle_topmost)
        self.menu.add_separator()
        self.menu.add_command(label="打开局域网监控页", command=actions.open_lan_dashboard)
        self.menu.add_command(label="打开 AriaNg 下载页", command=lambda: actions.open_url(f"http://127.0.0.1:{config.MONITOR_HTTP_PORT}/ariang"))
        self.menu.add_command(label="打开 AstrBot 控制台", command=actions.open_astrbot_webui)
        self.menu.add_command(label="启动 Antigravity", command=actions.launch_antigravity)
        self.menu.add_separator()
        self.menu.add_command(label="退出监控挂件", command=self._quit)
        self.root.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))

    def _start_drag(self, event) -> None:
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag(self, event) -> None:
        x = self.root.winfo_x() + event.x - self._drag_x
        y = self.root.winfo_y() + event.y - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    def _toggle_topmost(self) -> None:
        self.topmost = not self.topmost
        self.root.attributes("-topmost", self.topmost)
        self.btn_pin.config(fg=ACCENT if self.topmost else MUTED)
        self._save_state()

    def _toggle_mini(self) -> None:
        self.mini_mode = not self.mini_mode
        self._apply_mode()
        self._save_state()

    def _apply_mode(self) -> None:
        if self.mini_mode:
            self.body.pack_forget()
            self.mini_frame.pack(fill="x")
            self.btn_mini.config(text="▢")
        else:
            self.mini_frame.pack_forget()
            self.body.pack(fill="x")
            self.btn_mini.config(text="—")

    def _calibrate_gemini_balance(self) -> None:
        bal_file = Path(__file__).parent / "gemini_balance.json"
        cur_init = 800.0
        cur_rate = 152.0
        cur_ccy = "JPY"
        cur_sym = "¥"
        if bal_file.exists():
            try:
                old = json.loads(bal_file.read_text(encoding="utf-8-sig"))
                cur_init = float(old.get("initial_balance") or 800.0)
                cur_rate = float(old.get("usd_rate") or 152.0)
                cur_ccy = str(old.get("currency") or "JPY")
                cur_sym = str(old.get("symbol") or "¥")
            except Exception:
                pass
        val = simpledialog.askfloat(
            "校准 Gemini 余额",
            f"请输入当前 Gemini 可用余额（单位：{cur_ccy}，如 800）：",
            initialvalue=cur_init,
            minvalue=0.0,
            parent=self.root,
        )
        if val is None:
            return
        data = {
            "currency": cur_ccy,
            "symbol": cur_sym,
            "initial_balance": round(float(val), 2),
            "usd_rate": cur_rate,
            "since_local": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        bal_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self._tick(force_usage=True)

    def _on_restart(self) -> None:
        self.btn_restart.config(text="重启中...", fg=WARN)

        def _done():
            self.root.after(0, lambda: self.btn_restart.config(text="重启后端", fg=TEXT))

        actions.restart_astrbot_async(on_done=_done)

    def _tick(self, force_usage: bool = False) -> None:
        if not self._poll_busy:
            self._poll_busy = True

            def _bg():
                try:
                    snap = self.collector.snapshot(force_usage=force_usage)
                    self.root.after(0, lambda s=snap: self._render(s))
                except Exception:
                    pass
                finally:
                    self._poll_busy = False

            threading.Thread(target=_bg, daemon=True).start()
        if not force_usage:
            self.root.after(config.FAST_POLL_MS, self._tick)

    def _render(self, snap: dict[str, Any]) -> None:
        s = snap["system"]
        sv = snap["services"]
        u = snap["usage"]
        g = u["gemini"]
        q = u["qwen"]
        a = u["antigravity_activity"]

        # Mini bar text
        ab_dot = "●" if sv["astrbot"]["online"] else "○"
        nn_dot = "●" if sv["neronet"]["online"] else "○"
        t = s.get("temps") or {}
        cpu_t_str = f" {t['cpu_c']:.0f}°C" if t.get("cpu_c") is not None else ""
        g_bal = g.get("balance") or {}
        gem_mini = (
            f"Gem剩{g_bal['symbol']}{g_bal['remaining']:.0f}"
            if g_bal.get("enabled")
            else f"${g['month_usd']:.2f}"
        )
        self.mini_lbl.config(
            text=f"CPU {s['cpu_percent']:.0f}%{cpu_t_str} | RAM {s['ram_used_gb']}/{s['ram_total_gb']}G | "
            f"AB{ab_dot} NN{nn_dot} | {gem_mini} ¥{q['month_cny']:.2f}"
        )

        # Full card
        self.sub_lbl.config(
            text=f"{s['hostname']} · http://{s['lan_ip']}:{config.MONITOR_HTTP_PORT} · 开机 {s['uptime']}"
        )

        self.cpu_lbl.config(text=f"{s['cpu_percent']:.1f}%")
        self.cpu_bar.set_value(s["cpu_percent"])

        ram_color = _bar_color(s["ram_percent"])
        self.ram_lbl.config(
            text=f"{s['ram_used_gb']:.2f} / {s['ram_total_gb']:.2f} GB ({s['ram_percent']:.0f}%)",
            fg=ERR if s["ram_percent"] >= 90 else (WARN if s["ram_percent"] >= 80 else TEXT),
        )
        self.ram_bar.set_value(s["ram_percent"], ram_color)

        self.disk_lbl.config(text=f"剩 {s['disk_free_gb']:.1f} GB ({s['disk_percent']:.0f}%)")
        self.disk_bar.set_value(s["disk_percent"])

        # Dedicated Temperature Card
        temp_thresholds = {
            "cpu_c": (75.0, 85.0),
            "gpu_c": (75.0, 85.0),
            "ssd_c": (60.0, 70.0),
        }
        for tkey, (warn_c, err_c) in temp_thresholds.items():
            lbl = self.temp_vals[tkey]
            val = t.get(tkey)
            if val is not None:
                v = float(val)
                fg = ERR if v >= err_c else (WARN if v >= warn_c else OK)
                lbl.config(text=f"{v:.1f}°C", fg=fg)
            else:
                lbl.config(text="--", fg=MUTED)

        # Services
        svc_meta = {
            "astrbot": (sv["astrbot"]["online"], f"{sv['astrbot']['ram_mb']:.0f}M" if sv["astrbot"]["online"] else "离线"),
            "neronet": (sv["neronet"]["online"], f"{sv['neronet']['ram_mb']:.0f}M" if sv["neronet"]["online"] else "离线"),
            "onebot_ws": (sv["onebot_ws"]["online"], "已连" if sv["onebot_ws"]["online"] else "断开"),
            "qq": (sv["qq"]["online"], f"{sv['qq']['ram_mb']:.0f}M" if sv["qq"]["online"] else "离线"),
            "clash": (sv["clash"]["online"], ":7897" if sv["clash"]["online"] else "离线"),
            "antigravity": (sv["antigravity"]["online"], f"{sv['antigravity']['ram_mb']:.0f}M" if sv["antigravity"]["online"] else "未开"),
        }
        for key, (online, meta) in svc_meta.items():
            dot_lbl, meta_lbl = self.svc_labels[key]
            dot_lbl.config(fg=OK if online else (MUTED if key == "antigravity" else ERR))
            meta_lbl.config(text=meta)

        # API Usage
        self.api_title.config(text=f"API 用量（{u['month']} · 更新 {u['updated_at']}）")
        if g_bal.get("enabled"):
            sym = g_bal["symbol"]
            self.gem_title.config(text=f"Gemini ({g_bal['currency']} {sym}{g_bal['initial']:.0f})")
            self.gem_val.config(
                text=f"剩 {sym}{g_bal['remaining']:.1f} / 花 {sym}{g_bal['spent']:.1f} ({g['pct']:.0f}%)"
            )
            self.gem_bar.set_value(g["pct"], _bar_color(g["pct"]))
            free_m = g.get("free_month_calls", 0)
            self.gem_sub.config(
                text=f"校准后 {g_bal['since_calls']}次 · 免费层 {free_m}次 · 今日 ${g['today_usd']:.3f} ({g['today_calls']}次)"
            )
        else:
            self.gem_title.config(text=f"Gemini (${g['budget_usd']:.0f})")
            self.gem_val.config(text=f"${g['month_usd']:.3f} ({g['pct']:.0f}%)")
            self.gem_bar.set_value(g["pct"], _bar_color(g["pct"]))
            self.gem_sub.config(
                text=f"今日 ${g['today_usd']:.3f} ({g['today_calls']}次) · 本月 {g['month_calls']}次 (私{g['month_private']}/群{g['month_group']})"
            )

        off = q.get("official")
        if off and off.get("ok"):
            self.qwen_val.config(
                text=f"实付 ¥{off['month_payable_cny']:.2f} / 余额 ¥{off['balance_cny']:.2f}"
            )
            self.qwen_bar.set_value(q["pct"], _bar_color(q["pct"]))
            self.qwen_sub.config(
                text=f"官方百炼原价 ¥{off['month_gross_cny']:.2f} (抵扣 ¥{off['month_discount_cny']:.2f}) · 今日 {q['today_calls']}次 / 本月 {q['month_calls']}次"
            )
        else:
            self.qwen_val.config(text=f"¥{q['month_cny']:.3f} ({q['pct']:.0f}%)")
            self.qwen_bar.set_value(q["pct"], _bar_color(q["pct"]))
            self.qwen_sub.config(
                text=f"今日 ¥{q['today_cny']:.3f} ({q['today_calls']}次) · 本月 {q['month_calls']}次"
            )

        def _fmt_tok(n: int) -> str:
            if n >= 1_000_000:
                return f"{n / 1_000_000:.2f}M"
            if n >= 1_000:
                return f"{n / 1_000:.1f}k"
            return str(n)

        bridge = a.get("bridge")
        if isinstance(bridge, dict) and ("h5_pct" in bridge or "d7_pct" in bridge):
            h5 = bridge.get("h5_pct", "-")
            d7 = bridge.get("d7_pct", "-")
            upd = bridge.get("updated_at", "")
            self.agy_sub.config(text=f"AGY 额度桥接: 5h 剩 {h5}% · 7d 剩 {d7}% ({upd})")
        else:
            self.agy_sub.config(
                text=(
                    f"AGY 5h: {a.get('h5_calls', 0)}轮({_fmt_tok(a.get('h5_tokens', 0))}) · "
                    f"7d: {a.get('d7_calls', 0)}轮({_fmt_tok(a.get('d7_tokens', 0))}) [本地参考]"
                )
            )

    def _quit(self) -> None:
        self._save_state()
        if self.httpd:
            self.httpd.shutdown()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def _acquire_single_instance_lock() -> socket.socket | None:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 46188))
        s.listen(1)
        return s
    except OSError:
        return None


if __name__ == "__main__":
    import traceback
    try:
        lock_sock = _acquire_single_instance_lock()
        if lock_sock is None:
            sys.exit(0)
        app = XiaoyuDesktopWidget()
        app.run()
    except Exception:
        (Path(__file__).parent / "crash.log").write_text(
            traceback.format_exc(), encoding="utf-8"
        )
        raise
