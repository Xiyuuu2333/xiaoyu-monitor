"""Read-only system, service, and compliant API usage collector."""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import re
import socket
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import psutil

import aliyun_billing
import config

LOCAL_TZ = dt.datetime.now().astimezone().tzinfo


def _get_lan_ip() -> str:
    """Return real RFC1918 LAN IPv4 address, skipping Clash TUN (198.18.x.x)."""
    candidates: list[str] = []
    try:
        for iface, addrs in psutil.net_if_addrs().items():
            if "clash" in iface.lower() or "mihomo" in iface.lower() or "meta" in iface.lower():
                continue
            for a in addrs:
                if a.family == socket.AF_INET:
                    ip = a.address
                    if ip.startswith(("127.", "169.254.", "198.18.", "198.19.")):
                        continue
                    if ip.startswith(("192.168.", "10.", "172.")):
                        candidates.append(ip)
    except Exception:
        pass
    if candidates:
        return candidates[0]
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def _format_uptime(boot_ts: float) -> str:
    secs = max(0, int(time.time() - boot_ts))
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days > 0:
        return f"{days}d {hours}h {mins}m"
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def _open_sqlite_ro(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.exists():
        return None
    uri = f"file:{db_path.as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=2.0)


def _parse_utc_to_local(ts_str: str | None) -> dt.datetime | None:
    if not ts_str:
        return None
    try:
        s = ts_str.strip().replace("Z", "+00:00")
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(LOCAL_TZ)
    except Exception:
        return None


class MonitorCollector:
    """Thread-safe lightweight collector for system, services, and local usage ledgers."""

    def __init__(self) -> None:
        self._lan_ip = _get_lan_ip()
        self._usage_cache: dict[str, Any] = {}
        self._usage_ts: float = 0.0
        self._aliyun_cache: dict[str, Any] = {"enabled": False}
        self._aliyun_ts: float = 0.0
        # Thread-safe CPU delta state (psutil.cpu_percent(None) is thread-local in psutil 7.x)
        self._cpu_lock = threading.Lock()
        self._last_cpu_times = psutil.cpu_times()
        self._last_cpu_ts = time.monotonic()
        self._last_cpu_pct = 0.0
        self._temp_cache: dict[str, Any] = {"ok": False, "cpu_c": None, "gpu_c": None, "ssd_c": None}
        self._temp_ts: float = 0.0
        self._no_proxy_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    @staticmethod
    def _parse_temp_c(val_str: str) -> float | None:
        m = re.search(r"(-?\d+(?:[.,]\d+)?)", val_str or "")
        if not m:
            return None
        try:
            v = float(m.group(1).replace(",", "."))
            return round(v, 1) if -20.0 <= v <= 130.0 else None
        except ValueError:
            return None

    def collect_temps(self) -> dict[str, Any]:
        """Read CPU/GPU/SSD temperatures from local LibreHardwareMonitor JSON (no proxy)."""
        now = time.monotonic()
        if now - self._temp_ts < 3.0 and self._temp_cache.get("ok"):
            return self._temp_cache
        result: dict[str, Any] = {"ok": False, "cpu_c": None, "gpu_c": None, "ssd_c": None}
        try:
            with self._no_proxy_opener.open(config.LHM_DATA_URL, timeout=1.2) as resp:
                tree = json.loads(resp.read().decode("utf-8", errors="ignore"))
        except Exception:
            self._temp_ts = now
            self._temp_cache = result
            return result

        cpu_cands: list[tuple[int, float]] = []
        gpu_cands: list[tuple[int, float]] = []
        ssd_cands: list[tuple[int, float]] = []

        def walk(node: dict[str, Any], hw_kind: str = "", in_temp: bool = False) -> None:
            text = str(node.get("Text", ""))
            tl = text.lower()
            img = str(node.get("ImageURL", "")).lower()

            cur_kind = hw_kind
            if "cpu.png" in img or "ryzen" in tl or "intel core" in tl:
                cur_kind = "cpu"
            elif any(x in img for x in ("ati.png", "nvidia.png", "intelgpu")) or "radeon" in tl or "geforce" in tl:
                cur_kind = "gpu"
            elif "hdd.png" in img or "nvme" in tl or "ssd" in tl:
                cur_kind = "ssd"
            elif "mainboard.png" in img:
                cur_kind = "board"

            cur_temp = in_temp or (tl == "temperatures" or "temperature.png" in img)
            children = node.get("Children") or []

            if not children and cur_temp:
                val = self._parse_temp_c(str(node.get("Value", "")))
                if val is not None:
                    if cur_kind == "cpu":
                        if tl == "gfx" or "gpu" in tl:
                            gpu_cands.append((0, val))
                        else:
                            prio = 0 if ("tctl" in tl or "tdie" in tl) else (1 if "package" in tl else (2 if "core" in tl else 3))
                            cpu_cands.append((prio, val))
                    elif cur_kind == "gpu":
                        prio = 0 if ("gpu core" in tl or tl == "core") else (1 if "vr soc" in tl else 2)
                        gpu_cands.append((prio, val))
                    elif cur_kind == "ssd":
                        prio = 0 if (tl == "temperature" or "composite" in tl) else 1
                        ssd_cands.append((prio, val))
            for ch in children:
                walk(ch, cur_kind, cur_temp)

        walk(tree)
        if cpu_cands:
            cpu_cands.sort(key=lambda x: x[0])
            result["cpu_c"] = cpu_cands[0][1]
        if gpu_cands:
            gpu_cands.sort(key=lambda x: x[0])
            result["gpu_c"] = gpu_cands[0][1]
        if ssd_cands:
            ssd_cands.sort(key=lambda x: x[0])
            result["ssd_c"] = ssd_cands[0][1]

        result["ok"] = any(result[k] is not None for k in ("cpu_c", "gpu_c", "ssd_c"))
        self._temp_ts = now
        self._temp_cache = result
        return result

    def _sample_cpu_percent(self) -> float:
        with self._cpu_lock:
            now_ts = time.monotonic()
            if now_ts - self._last_cpu_ts < 0.25:
                return self._last_cpu_pct
            cur = psutil.cpu_times()
            prev = self._last_cpu_times
            d_user = max(0.0, cur.user - prev.user)
            d_sys = max(0.0, cur.system - prev.system)
            d_idle = max(0.0, cur.idle - prev.idle)
            busy = d_user + d_sys
            total = busy + d_idle
            self._last_cpu_times = cur
            self._last_cpu_ts = now_ts
            if total > 0.0:
                self._last_cpu_pct = round(min(100.0, max(0.0, (busy / total) * 100.0)), 1)
            return self._last_cpu_pct

    def get_aria2_secret(self) -> str:
        try:
            if config.ARIA2_CONF_PATH.exists():
                for line in config.ARIA2_CONF_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
                    s = line.strip()
                    if s.startswith("rpc-secret="):
                        return s.split("=", 1)[1].strip()
        except Exception:
            pass
        return ""

    def aria2_rpc(self, method: str, extra_params: list[Any] | None = None, timeout: float = 3.0) -> dict[str, Any]:
        secret = self.get_aria2_secret()
        params: list[Any] = [f"token:{secret}"] if secret else []
        if extra_params:
            params.extend(extra_params)
        payload = json.dumps({"jsonrpc": "2.0", "id": "xiaoyu", "method": method, "params": params}).encode("utf-8")
        req = urllib.request.Request(
            config.ARIA2_RPC_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with self._no_proxy_opener.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))

    def aria2_add_uris(self, raw_text: str) -> dict[str, Any]:
        lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
        if not lines:
            return {"ok": False, "error": "请输入下载链接或磁力链接"}
        gids: list[str] = []
        errors: list[str] = []
        for url in lines:
            try:
                res = self.aria2_rpc("aria2.addUri", [[url]], timeout=5.0)
                if "result" in res:
                    gids.append(str(res["result"]))
                else:
                    errors.append(str(res.get("error") or "未知 RPC 错误"))
            except Exception as e:
                errors.append(str(e))
        if gids:
            return {"ok": True, "gids": gids, "count": len(gids), "errors": errors}
        return {"ok": False, "error": "; ".join(errors) or "添加下载失败"}

    def collect_system(self) -> dict[str, Any]:
        cpu = self._sample_cpu_percent()
        vm = psutil.virtual_memory()
        sm = psutil.swap_memory()
        disk = psutil.disk_usage("C:\\")
        return {
            "hostname": socket.gethostname(),
            "lan_ip": self._lan_ip,
            "cpu_percent": round(cpu, 1),
            "ram_used_gb": round(vm.used / (1024 ** 3), 2),
            "ram_total_gb": round(vm.total / (1024 ** 3), 2),
            "ram_avail_gb": round(vm.available / (1024 ** 3), 2),
            "ram_percent": round(vm.percent, 1),
            "swap_used_gb": round(sm.used / (1024 ** 3), 2),
            "swap_total_gb": round(sm.total / (1024 ** 3), 2),
            "disk_free_gb": round(disk.free / (1024 ** 3), 1),
            "disk_total_gb": round(disk.total / (1024 ** 3), 1),
            "disk_percent": round(disk.percent, 1),
            "uptime": _format_uptime(psutil.boot_time()),
            "temps": self.collect_temps(),
        }

    def collect_services(self) -> dict[str, Any]:
        listening_ports: dict[int, int] = {}
        onebot_established = False
        try:
            for c in psutil.net_connections(kind="tcp"):
                if c.status == psutil.CONN_LISTEN and c.laddr:
                    listening_ports[c.laddr.port] = c.pid or 0
                elif c.status == psutil.CONN_ESTABLISHED:
                    lp = c.laddr.port if c.laddr else 0
                    rp = c.raddr.port if c.raddr else 0
                    if lp == config.ASTRBOT_ONEBOT_PORT or rp == config.ASTRBOT_ONEBOT_PORT:
                        onebot_established = True
        except Exception:
            pass

        # Process RSS summary
        astrbot_pid = listening_ports.get(config.ASTRBOT_WEBUI_PORT, 0)
        neronet_pid = listening_ports.get(config.NERONET_WEBUI_PORT, 0)
        astrbot_mb = 0.0
        neronet_mb = 0.0
        qq_mb = 0.0
        qq_running = False
        agy_mb = 0.0
        agy_running = False
        aria2_mb = 0.0

        for proc in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                info = proc.info
                pid = info["pid"]
                name = (info["name"] or "").lower()
                rss_mb = (info["memory_info"].rss / (1024 ** 2)) if info["memory_info"] else 0.0
                if pid == astrbot_pid:
                    astrbot_mb = round(rss_mb, 1)
                if pid == neronet_pid:
                    neronet_mb = round(rss_mb, 1)
                if name == "qq.exe":
                    qq_running = True
                    qq_mb += rss_mb
                elif "antigravity" in name:
                    agy_running = True
                    agy_mb += rss_mb
                elif name == "aria2c.exe":
                    aria2_mb += rss_mb
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        # Watchdog last line
        watchdog_line = "暂无巡检记录"
        if config.WATCHDOG_LOG.exists():
            try:
                with config.WATCHDOG_LOG.open("r", encoding="utf-8", errors="ignore") as f:
                    lines = [ln.strip() for ln in f if ln.strip()]
                if lines:
                    watchdog_line = lines[-1][-80:]
            except Exception:
                pass

        return {
            "astrbot": {
                "online": config.ASTRBOT_WEBUI_PORT in listening_ports,
                "onebot_port": config.ASTRBOT_ONEBOT_PORT in listening_ports,
                "pid": astrbot_pid,
                "ram_mb": astrbot_mb,
            },
            "neronet": {
                "online": config.NERONET_WEBUI_PORT in listening_ports,
                "pid": neronet_pid,
                "ram_mb": neronet_mb,
            },
            "onebot_ws": {
                "online": onebot_established,
            },
            "qq": {
                "online": qq_running,
                "ram_mb": round(qq_mb, 1),
            },
            "clash": {
                "online": config.CLASH_PROXY_PORT in listening_ports,
            },
            "antigravity": {
                "online": agy_running,
                "ram_mb": round(agy_mb, 1),
            },
            "aria2": self._collect_aria2_stat(config.ARIA2_RPC_PORT in listening_ports, round(aria2_mb, 1)),
            "watchdog": watchdog_line,
        }

    def _collect_aria2_stat(self, online: bool, ram_mb: float) -> dict[str, Any]:
        sec = self.get_aria2_secret()
        sec_b64 = base64.b64encode(sec.encode("utf-8")).decode("ascii") if sec else ""
        info: dict[str, Any] = {
            "online": online,
            "ram_mb": ram_mb,
            "active": 0,
            "waiting": 0,
            "speed_kbs": 0.0,
            "rpc_port": config.ARIA2_RPC_PORT,
            "secret_b64": sec_b64,
        }
        if online:
            try:
                res = self.aria2_rpc("aria2.getGlobalStat", timeout=1.2).get("result") or {}
                info["active"] = int(res.get("numActive") or 0)
                info["waiting"] = int(res.get("numWaiting") or 0)
                info["speed_kbs"] = round(int(res.get("downloadSpeed") or 0) / 1024.0, 1)
            except Exception:
                pass
        return info

    def collect_usage(self, force: bool = False) -> dict[str, Any]:
        now = time.time()
        if not force and self._usage_cache and (now - self._usage_ts) < config.USAGE_CACHE_SEC:
            return self._usage_cache

        now_local = dt.datetime.now(LOCAL_TZ)
        today_str = now_local.strftime("%Y-%m-%d")
        month_str = now_local.strftime("%Y-%m")

        gemini = {
            "today_calls": 0,
            "today_usd": 0.0,
            "month_calls": 0,
            "month_private": 0,
            "month_group": 0,
            "month_in": 0,
            "month_cached": 0,
            "month_out": 0,
            "month_usd": 0.0,
            "free_today_calls": 0,
            "free_month_calls": 0,
            "since_calls": 0,
            "since_usd": 0.0,
            "budget_usd": config.GEMINI_MONTHLY_BUDGET_USD,
            "balance": {"enabled": False},
        }
        bal_cfg: dict[str, Any] = {}
        bal_since_dt: dt.datetime | None = None
        bal_file = Path(__file__).parent / "gemini_balance.json"
        if bal_file.exists():
            try:
                bal_cfg = json.loads(bal_file.read_text(encoding="utf-8-sig"))
                if bal_cfg.get("since_local"):
                    bal_since_dt = dt.datetime.strptime(
                        str(bal_cfg["since_local"]).strip(), "%Y-%m-%d %H:%M:%S"
                    ).replace(tzinfo=LOCAL_TZ)
            except Exception:
                bal_cfg = {}
                bal_since_dt = None
        qwen = {
            "today_calls": 0,
            "today_cny": 0.0,
            "month_calls": 0,
            "month_in": 0,
            "month_cached": 0,
            "month_out": 0,
            "month_cny": 0.0,
            "budget_cny": config.QWEN_MONTHLY_BUDGET_CNY,
        }

        # 1. Read AstrBot data_v4.db -> provider_stats
        conn = _open_sqlite_ro(config.ASTRBOT_DB)
        if conn is not None:
            try:
                cur = conn.cursor()
                cur.execute(
                    "SELECT created_at, umo, provider_id, token_input_other, "
                    "token_input_cached, token_output FROM provider_stats "
                    "WHERE status = 'completed'"
                )
                for created_at, umo, pid, t_in, t_cached, t_out in cur.fetchall():
                    t_local = _parse_utc_to_local(created_at)
                    if not t_local:
                        continue
                    d_str = t_local.strftime("%Y-%m-%d")
                    m_str = t_local.strftime("%Y-%m")
                    if m_str != month_str:
                        continue
                    t_in = int(t_in or 0)
                    t_cached = int(t_cached or 0)
                    t_out = int(t_out or 0)
                    pid_l = (pid or "").lower()
                    if "gemini" in pid_l:
                        if "free" in pid_l:
                            gemini["free_month_calls"] += 1
                            if d_str == today_str:
                                gemini["free_today_calls"] += 1
                        else:
                            cost = (
                                t_in * config.GEMINI_PRICE_INPUT_PER_M
                                + t_cached * config.GEMINI_PRICE_CACHED_PER_M
                                + t_out * config.GEMINI_PRICE_OUTPUT_PER_M
                            ) / 1_000_000.0
                            gemini["month_calls"] += 1
                            gemini["month_in"] += t_in
                            gemini["month_cached"] += t_cached
                            gemini["month_out"] += t_out
                            gemini["month_usd"] += cost
                            if umo and "GroupMessage" in umo:
                                gemini["month_group"] += 1
                            else:
                                gemini["month_private"] += 1
                            if d_str == today_str:
                                gemini["today_calls"] += 1
                                gemini["today_usd"] += cost
                            if bal_since_dt is not None and t_local >= bal_since_dt:
                                gemini["since_calls"] += 1
                                gemini["since_usd"] += cost
                    elif "qwen" in pid_l:
                        cost = (
                            t_in * config.QWEN_PRICE_INPUT_PER_M
                            + t_cached * config.QWEN_PRICE_CACHED_PER_M
                            + t_out * config.QWEN_PRICE_OUTPUT_PER_M
                        ) / 1_000_000.0
                        qwen["month_calls"] += 1
                        qwen["month_in"] += t_in
                        qwen["month_cached"] += t_cached
                        qwen["month_out"] += t_out
                        qwen["month_cny"] += cost
                        if d_str == today_str:
                            qwen["today_calls"] += 1
                            qwen["today_cny"] += cost
            except Exception:
                pass
            finally:
                conn.close()

        # 2. Read private_companion -> model_calls (Qwen background calls)
        conn2 = _open_sqlite_ro(config.COMPANION_DB)
        if conn2 is not None:
            try:
                cur = conn2.cursor()
                cur.execute(
                    "SELECT started_at, provider_json, input_tokens, "
                    "cached_input_tokens, output_tokens FROM model_calls "
                    "WHERE input_tokens IS NOT NULL OR output_tokens IS NOT NULL"
                )
                for started_at, pjson, t_in, t_cached, t_out in cur.fetchall():
                    if not pjson or "qwen" not in pjson.lower():
                        continue
                    t_local = _parse_utc_to_local(started_at)
                    if not t_local:
                        continue
                    d_str = t_local.strftime("%Y-%m-%d")
                    m_str = t_local.strftime("%Y-%m")
                    if m_str != month_str:
                        continue
                    t_in = int(t_in or 0)
                    t_cached = int(t_cached or 0)
                    t_out = int(t_out or 0)
                    uncached = max(0, t_in - t_cached)
                    cost = (
                        uncached * config.QWEN_PRICE_INPUT_PER_M
                        + t_cached * config.QWEN_PRICE_CACHED_PER_M
                        + t_out * config.QWEN_PRICE_OUTPUT_PER_M
                    ) / 1_000_000.0
                    qwen["month_calls"] += 1
                    qwen["month_in"] += uncached
                    qwen["month_cached"] += t_cached
                    qwen["month_out"] += t_out
                    qwen["month_cny"] += cost
                    if d_str == today_str:
                        qwen["today_calls"] += 1
                        qwen["today_cny"] += cost
            except Exception:
                pass
            finally:
                conn2.close()

        gemini["today_usd"] = round(gemini["today_usd"], 4)
        gemini["month_usd"] = round(gemini["month_usd"], 4)
        gemini["since_usd"] = round(gemini["since_usd"], 4)
        if bal_cfg and float(bal_cfg.get("initial_balance") or 0) > 0:
            init_b = float(bal_cfg["initial_balance"])
            rate = float(bal_cfg.get("usd_rate") or 1.0)
            spent_local = round(gemini["since_usd"] * rate, 2)
            rem_local = round(max(0.0, init_b - spent_local), 2)
            gemini["balance"] = {
                "enabled": True,
                "currency": str(bal_cfg.get("currency") or "JPY"),
                "symbol": str(bal_cfg.get("symbol") or "¥"),
                "initial": init_b,
                "spent": spent_local,
                "remaining": rem_local,
                "since_calls": gemini["since_calls"],
                "since_local": str(bal_cfg.get("since_local") or ""),
            }
            gemini["pct"] = round(min(100.0, (spent_local / max(0.01, init_b)) * 100.0), 1)
        else:
            gemini["pct"] = round(
                min(100.0, (gemini["month_usd"] / max(0.01, gemini["budget_usd"])) * 100.0), 1
            )
        qwen["today_cny"] = round(qwen["today_cny"], 4)
        qwen["month_cny"] = round(qwen["month_cny"], 4)
        qwen["pct"] = round(
            min(100.0, (qwen["month_cny"] / max(0.01, qwen["budget_cny"])) * 100.0), 1
        )

        # 3. Compliant Antigravity 5h / 7d local activity reference (local transcript logs only)
        agy_5h_calls = 0
        agy_5h_tokens = 0
        agy_7d_calls = 0
        agy_7d_tokens = 0
        agy_today = 0
        agy_month = 0
        cutoff_5h = now_local - dt.timedelta(hours=5)
        cutoff_7d = now_local - dt.timedelta(days=7)
        if config.ANTIGRAVITY_BRAIN_DIR.exists():
            try:
                for entry in os.scandir(config.ANTIGRAVITY_BRAIN_DIR):
                    if not entry.is_dir():
                        continue
                    mtime = dt.datetime.fromtimestamp(entry.stat().st_mtime, tz=LOCAL_TZ)
                    if mtime.strftime("%Y-%m") == month_str:
                        agy_month += 1
                    if mtime.strftime("%Y-%m-%d") == today_str:
                        agy_today += 1
                    tlog = Path(entry.path) / ".system_generated" / "logs" / "transcript.jsonl"
                    if not tlog.exists():
                        continue
                    try:
                        t_mtime = dt.datetime.fromtimestamp(tlog.stat().st_mtime, tz=LOCAL_TZ)
                        if t_mtime < cutoff_7d:
                            continue
                        with tlog.open("r", encoding="utf-8", errors="ignore") as f:
                            for line in f:
                                if '"PLANNER_RESPONSE"' not in line:
                                    continue
                                try:
                                    obj = json.loads(line)
                                except Exception:
                                    continue
                                if obj.get("type") != "PLANNER_RESPONSE":
                                    continue
                                ts = _parse_utc_to_local(obj.get("created_at"))
                                if not ts or ts < cutoff_7d:
                                    continue
                                toks = int(obj.get("input_tokens") or 0) + int(obj.get("output_tokens") or 0)
                                agy_7d_calls += 1
                                agy_7d_tokens += toks
                                if ts >= cutoff_5h:
                                    agy_5h_calls += 1
                                    agy_5h_tokens += toks
                    except Exception:
                        continue
            except Exception:
                pass

        # 4. Official Alibaba Cloud BSSOpenApi billing (cached 1 hour)
        if force or not self._aliyun_cache.get("ok") or (now - self._aliyun_ts) >= 3600:
            self._aliyun_cache = aliyun_billing.fetch_aliyun_billing(month_str)
            self._aliyun_ts = now

        if self._aliyun_cache.get("ok"):
            official_payable = float(self._aliyun_cache.get("month_payable_cny") or 0.0)
            qwen["official"] = self._aliyun_cache
            # Progress bar tracks official payable if >0, else official gross
            bar_cny = official_payable if official_payable > 0 else float(self._aliyun_cache.get("month_gross_cny") or qwen["month_cny"])
            qwen["pct"] = round(min(100.0, (bar_cny / max(0.01, qwen["budget_cny"])) * 100.0), 1)

        # Optional user-provided bridge file (if a compliant plugin exports quota JSON locally)
        bridge_file = Path(__file__).parent / "agy_quota_bridge.json"
        agy_bridge = None
        if bridge_file.exists():
            try:
                agy_bridge = json.loads(bridge_file.read_text(encoding="utf-8"))
            except Exception:
                agy_bridge = None

        self._usage_cache = {
            "month": month_str,
            "updated_at": now_local.strftime("%H:%M:%S"),
            "gemini": gemini,
            "qwen": qwen,
            "antigravity_activity": {
                "today_sessions": agy_today,
                "month_sessions": agy_month,
                "h5_calls": agy_5h_calls,
                "h5_tokens": agy_5h_tokens,
                "d7_calls": agy_7d_calls,
                "d7_tokens": agy_7d_tokens,
                "bridge": agy_bridge,
                "note": "本地 5h/7d 统计（非官方余额）",
            },
        }
        self._usage_ts = now
        return self._usage_cache

    def snapshot(self, force_usage: bool = False) -> dict[str, Any]:
        return {
            "ts": dt.datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S"),
            "system": self.collect_system(),
            "services": self.collect_services(),
            "usage": self.collect_usage(force=force_usage),
        }
