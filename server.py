"""Embedded ultra-lightweight LAN status dashboard (stdlib http.server)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING

import config

if TYPE_CHECKING:
    from collector import MonitorCollector

DASHBOARD_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>夕小语 · 局域网监控面板</title>
<style>
  :root {
    --bg: #0f1117; --card: #181c26; --border: #262c3d;
    --text: #e6eaf2; --muted: #8b95a9; --ok: #34d399;
    --warn: #fbbf24; --err: #f87171; --accent: #60a5fa;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
    background: var(--bg); color: var(--text); padding: 16px;
    max-width: 720px; margin: 0 auto; line-height: 1.5;
  }
  header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
  h1 { font-size: 18px; font-weight: 600; }
  .ts { font-size: 12px; color: var(--muted); }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 12px; }
  .card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: 12px; padding: 14px;
  }
  .card h2 { font-size: 13px; color: var(--muted); margin-bottom: 10px; font-weight: 500; }
  .metric { margin-bottom: 8px; }
  .metric-row { display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 4px; }
  .bar { height: 7px; background: #23293a; border-radius: 99px; overflow: hidden; }
  .fill { height: 100%; background: var(--accent); border-radius: 99px; transition: width .3s; }
  .fill.ok { background: var(--ok); } .fill.warn { background: var(--warn); } .fill.err { background: var(--err); }
  .pills { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
  .pill {
    display: flex; align-items: center; justify-content: space-between;
    background: #131620; border: 1px solid var(--border); border-radius: 8px;
    padding: 7px 10px; font-size: 12px;
  }
  .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-right: 6px; }
  .dot.on { background: var(--ok); box-shadow: 0 0 6px var(--ok); }
  .dot.off { background: var(--err); }
  .sub { font-size: 11px; color: var(--muted); margin-top: 4px; }
  .links { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  .btn {
    text-decoration: none; color: var(--text); background: #232a3b;
    border: 1px solid var(--border); border-radius: 8px; padding: 6px 12px; font-size: 12px;
  }
  .btn:hover { border-color: var(--accent); }
  .dl-row { display: flex; gap: 8px; margin-top: 8px; }
  .dl-input {
    flex: 1; background: #111520; color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 8px 10px; font-size: 13px; outline: none;
  }
  .dl-input:focus { border-color: var(--accent); }
  .dl-btn {
    background: #2563eb; color: #fff; border: none; border-radius: 8px;
    padding: 8px 16px; font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap;
  }
  .dl-btn:hover { background: #3b82f6; }
  .dl-btn:disabled { opacity: .5; cursor: not-allowed; }
  .dl-msg { font-size: 12px; margin-top: 6px; min-height: 18px; }
</style>
</head>
<body>
  <header>
    <h1>✦ 夕小语 · 主机监控</h1>
    <span class="ts" id="ts">加载中...</span>
  </header>

  <div class="grid">
    <div class="card">
      <h2>系统资源 (<span id="host">-</span>)</h2>
      <div class="metric">
        <div class="metric-row"><span>CPU</span><span id="cpu">-</span></div>
        <div class="bar"><div class="fill" id="cpu-bar"></div></div>
      </div>
      <div class="metric">
        <div class="metric-row"><span>内存</span><span id="ram">-</span></div>
        <div class="bar"><div class="fill" id="ram-bar"></div></div>
      </div>
      <div class="metric">
        <div class="metric-row"><span>C 盘</span><span id="disk">-</span></div>
        <div class="bar"><div class="fill" id="disk-bar"></div></div>
      </div>
      <div class="sub" id="uptime">开机时长: -</div>
    </div>

    <div class="card">
      <h2>服务状态</h2>
      <div class="pills" id="services"></div>
      <div class="sub" id="watchdog" style="margin-top:8px;word-break:break-all;"></div>
    </div>
  </div>

  <div class="card" style="margin-bottom:12px;">
    <h2>温度监控</h2>
    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;text-align:center;">
      <div class="pill" style="flex-direction:column;gap:2px;"><span style="color:var(--muted)">CPU</span><strong id="t-cpu">--</strong></div>
      <div class="pill" style="flex-direction:column;gap:2px;"><span style="color:var(--muted)">核显</span><strong id="t-gpu">--</strong></div>
      <div class="pill" style="flex-direction:column;gap:2px;"><span style="color:var(--muted)">硬盘</span><strong id="t-ssd">--</strong></div>
    </div>
  </div>

  <div class="card" style="margin-bottom:12px;">
    <h2>API 用量账本（本地只读估算 · <span id="month">-</span>）</h2>
    <div class="metric">
      <div class="metric-row"><span>Gemini ($10/月)</span><span id="gem-val">-</span></div>
      <div class="bar"><div class="fill" id="gem-bar"></div></div>
      <div class="sub" id="gem-sub">-</div>
    </div>
    <div class="metric" style="margin-top:10px;">
      <div class="metric-row"><span>Qwen (¥20/月)</span><span id="qwen-val">-</span></div>
      <div class="bar"><div class="fill" id="qwen-bar"></div></div>
      <div class="sub" id="qwen-sub">-</div>
    </div>
    <div class="sub" id="agy-sub" style="margin-top:8px;">-</div>
  </div>

  <div class="card" style="margin-bottom:12px;">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <h2 style="margin-bottom:0;">⬇ Aria2 远程下载 <span id="aria2-stat" style="color:var(--text);font-weight:400;margin-left:6px;">检测中...</span></h2>
      <a class="btn" id="ariang-link" href="/ariang" target="_blank" style="padding:4px 10px;">📊 打开 AriaNg 查看进度 ↗</a>
    </div>
    <div class="dl-row">
      <input class="dl-input" id="dl-url" type="text" placeholder="粘贴 HTTP/HTTPS 直链或 magnet:? 磁力链接，回车即可开始下载..." onkeydown="if(event.key==='Enter')startDownload()">
      <button class="dl-btn" id="dl-btn" onclick="startDownload()">开始下载</button>
    </div>
    <div class="dl-msg" id="dl-msg"></div>
  </div>

  <div class="card">
    <h2>快捷入口</h2>
    <div class="links" id="links"></div>
  </div>

<script>
function barClass(p){ return p >= 90 ? 'err' : (p >= 78 ? 'warn' : 'ok'); }
async function refresh(){
  try {
    const r = await fetch('/api/status');
    const d = await r.json();
    const s = d.system, sv = d.services, u = d.usage;
    document.getElementById('ts').textContent = '更新于 ' + d.ts;
    document.getElementById('host').textContent = s.hostname + ' · ' + s.lan_ip;

    document.getElementById('cpu').textContent = s.cpu_percent + '%';
    const cb = document.getElementById('cpu-bar');
    cb.style.width = s.cpu_percent + '%'; cb.className = 'fill ' + barClass(s.cpu_percent);

    document.getElementById('ram').textContent = s.ram_used_gb + '/' + s.ram_total_gb + ' GB (' + s.ram_percent + '%)';
    const rb = document.getElementById('ram-bar');
    rb.style.width = s.ram_percent + '%'; rb.className = 'fill ' + barClass(s.ram_percent);

    document.getElementById('disk').textContent = '剩 ' + s.disk_free_gb + ' GB (' + s.disk_percent + '%)';
    const db = document.getElementById('disk-bar');
    db.style.width = s.disk_percent + '%'; db.className = 'fill ' + barClass(s.disk_percent);

    const t = s.temps || {};
    const setT = (id, v, w, e) => {
      const el = document.getElementById(id);
      if (v == null) { el.textContent = '--'; el.style.color = 'var(--muted)'; return; }
      el.textContent = v.toFixed(1) + '°C';
      el.style.color = v >= e ? 'var(--err)' : (v >= w ? 'var(--warn)' : 'var(--ok)');
    };
    setT('t-cpu', t.cpu_c, 75, 85);
    setT('t-gpu', t.gpu_c, 75, 85);
    setT('t-ssd', t.ssd_c, 60, 70);

    document.getElementById('uptime').textContent = '开机时长: ' + s.uptime + ' · 虚拟内存: ' + s.swap_used_gb + '/' + s.swap_total_gb + ' GB';

    const items = [
      ['AstrBot', sv.astrbot.online, sv.astrbot.ram_mb ? sv.astrbot.ram_mb + 'MB' : ''],
      ['NeroNet', sv.neronet.online, sv.neronet.ram_mb ? sv.neronet.ram_mb + 'MB' : ''],
      ['OneBot WS', sv.onebot_ws.online, sv.onebot_ws.online ? '已连接' : '断开'],
      ['QQ NT', sv.qq.online, sv.qq.ram_mb ? sv.qq.ram_mb + 'MB' : ''],
      ['Clash 代理', sv.clash.online, ':7897'],
      ['Antigravity', sv.antigravity.online, sv.antigravity.ram_mb ? sv.antigravity.ram_mb + 'MB' : '未运行'],
      ['Aria2 下载', sv.aria2 && sv.aria2.online, sv.aria2 && sv.aria2.online ? (sv.aria2.ram_mb + 'MB') : '离线']
    ];
    document.getElementById('services').innerHTML = items.map(([n,on,meta]) =>
      `<div class="pill"><span><i class="dot ${on?'on':'off'}"></i>${n}</span><span style="color:var(--muted)">${meta}</span></div>`
    ).join('');
    document.getElementById('watchdog').textContent = '看门狗: ' + sv.watchdog;

    document.getElementById('month').textContent = u.month;
    const g = u.gemini, q = u.qwen, a = u.antigravity_activity;
    const gb = document.getElementById('gem-bar');
    gb.style.width = g.pct + '%'; gb.className = 'fill ' + barClass(g.pct);
    if (g.balance && g.balance.enabled) {
      const b = g.balance;
      document.getElementById('gem-val').textContent = `剩 ${b.symbol}${b.remaining.toFixed(1)} / 花 ${b.symbol}${b.spent.toFixed(1)} (${g.pct}%)`;
      document.getElementById('gem-sub').textContent = `校准后 ${b.since_calls}次 (${b.currency} ${b.symbol}${b.initial}) · 免费层 ${g.free_month_calls||0}次 · 今日 $${g.today_usd.toFixed(3)} (${g.today_calls}次)`;
    } else {
      document.getElementById('gem-val').textContent = '$' + g.month_usd.toFixed(3) + ' / $' + g.budget_usd + ' (' + g.pct + '%)';
      document.getElementById('gem-sub').textContent = `今日 $${g.today_usd.toFixed(3)} (${g.today_calls}次) · 本月 ${g.month_calls}次 (私聊${g.month_private}/群聊${g.month_group})`;
    }

    const qb = document.getElementById('qwen-bar');
    qb.style.width = q.pct + '%'; qb.className = 'fill ' + barClass(q.pct);
    if (q.official && q.official.ok) {
      document.getElementById('qwen-val').textContent = `实付 ¥${q.official.month_payable_cny.toFixed(2)} / 余额 ¥${q.official.balance_cny.toFixed(2)}`;
      document.getElementById('qwen-sub').textContent = `官方百炼原价 ¥${q.official.month_gross_cny.toFixed(2)} (免费额度抵扣 ¥${q.official.month_discount_cny.toFixed(2)}) · 今日 ${q.today_calls}次 / 本月 ${q.month_calls}次`;
    } else {
      document.getElementById('qwen-val').textContent = '¥' + q.month_cny.toFixed(3) + ' / ¥' + q.budget_cny + ' (' + q.pct + '%)';
      document.getElementById('qwen-sub').textContent = `今日 ¥${q.today_cny.toFixed(3)} (${q.today_calls}次) · 本月 ${q.month_calls}次`;
    }

    const fmtTok = n => n >= 1e6 ? (n/1e6).toFixed(2)+'M' : (n >= 1e3 ? (n/1e3).toFixed(1)+'k' : ''+n);
    document.getElementById('agy-sub').textContent = `Antigravity：5h ${a.h5_calls||0}轮 (${fmtTok(a.h5_tokens||0)}) · 7d ${a.d7_calls||0}轮 (${fmtTok(a.d7_tokens||0)})（${a.note}）`;

    const host = location.hostname;
    if (sv.aria2) {
      const a2 = sv.aria2;
      const spd = a2.speed_kbs >= 1024 ? (a2.speed_kbs/1024).toFixed(2)+' MB/s' : a2.speed_kbs.toFixed(1)+' KB/s';
      document.getElementById('aria2-stat').textContent = a2.online
        ? `● 在线 · 活跃 ${a2.active} / 等待 ${a2.waiting} · ${spd}`
        : '○ 离线';
      const ariangUrl = a2.secret_b64
        ? `/ariang#!/settings/rpc/set/http/${host}/${a2.rpc_port}/jsonrpc/${a2.secret_b64}`
        : '/ariang';
      document.getElementById('ariang-link').href = ariangUrl;
    }
    document.getElementById('links').innerHTML = `
      <a class="btn" href="http://${host}:6185" target="_blank">🤖 AstrBot WebUI</a>
      <a class="btn" href="http://${host}:5099" target="_blank">🌐 NeroNet 管理页</a>
      <a class="btn" href="https://aistudio.google.com/spend" target="_blank">📊 Google AI Studio 账单</a>
      <a class="btn" href="https://bailian.console.aliyun.com/?tab=model#/model-usage" target="_blank">🧾 阿里云百炼用量</a>
    `;
  } catch (e) {}
}
async function startDownload(){
  const inp = document.getElementById('dl-url');
  const btn = document.getElementById('dl-btn');
  const msg = document.getElementById('dl-msg');
  const url = (inp.value || '').trim();
  if (!url) { msg.style.color = 'var(--warn)'; msg.textContent = '请先粘贴下载链接或磁力链接'; return; }
  btn.disabled = true; btn.textContent = '提交中...';
  msg.style.color = 'var(--muted)'; msg.textContent = '正在发送给 Aria2...';
  try {
    const r = await fetch('/api/aria2/add', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({url})
    });
    const d = await r.json();
    if (d.ok) {
      msg.style.color = 'var(--ok)';
      msg.textContent = `✅ 已开始下载（共 ${d.count} 个任务，GID: ${(d.gids||[]).join(', ')}）— 可点击右上角打开 AriaNg 查看进度`;
      inp.value = '';
      setTimeout(refresh, 800);
    } else {
      msg.style.color = 'var(--err)';
      msg.textContent = '❌ 提交失败：' + (d.error || '未知错误');
    }
  } catch (e) {
    msg.style.color = 'var(--err)';
    msg.textContent = '❌ 请求异常：' + e;
  } finally {
    btn.disabled = false; btn.textContent = '开始下载';
  }
}
refresh();
setInterval(refresh, 5000);
</script>
</body>
</html>
"""


def start_lan_server(collector: "MonitorCollector") -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass  # silent

        def do_GET(self):
            if self.path == "/api/status":
                body = json.dumps(collector.snapshot(), ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path.startswith("/ariang"):
                if config.ARIANG_HTML_PATH.exists():
                    body = config.ARIANG_HTML_PATH.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    body = "AriaNg 未安装".encode("utf-8")
                    self.send_response(404)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
            else:
                body = DASHBOARD_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def do_POST(self):
            if self.path == "/api/aria2/add":
                try:
                    length = int(self.headers.get("Content-Length", "0") or 0)
                    raw = self.rfile.read(min(length, 65536)).decode("utf-8", errors="ignore")
                    data = json.loads(raw) if raw else {}
                    res = collector.aria2_add_uris(str(data.get("url") or ""))
                except Exception as e:
                    res = {"ok": False, "error": str(e)}
                body = json.dumps(res, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

    httpd = ThreadingHTTPServer(("0.0.0.0", config.MONITOR_HTTP_PORT), Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd
