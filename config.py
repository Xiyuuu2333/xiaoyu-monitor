"""Configuration for Xiaoyu Desktop Monitor & LAN Dashboard."""
from pathlib import Path

HOME = Path.home()
ASTRBOT_DIR = HOME / ".astrbot"
DATA_DIR = ASTRBOT_DIR / "data"

# Local paths (read-only monitoring)
ASTRBOT_DB = DATA_DIR / "data_v4.db"
COMPANION_DB = (
    DATA_DIR
    / "plugin_data"
    / "astrbot_plugin_private_companion"
    / "installations"
    / "main"
    / "runtime"
    / "companion-v2.sqlite3"
)
WATCHDOG_LOG = ASTRBOT_DIR / "logs" / "watchdog.log"
BACKEND_LOG = ASTRBOT_DIR / "logs" / "backend.log"
LOGS_DIR = ASTRBOT_DIR / "logs"
STACK_BAT = ASTRBOT_DIR / "start_xiaoyu_stack.bat"
ANTIGRAVITY_EXE = HOME / "AppData" / "Local" / "Programs" / "antigravity" / "Antigravity.exe"
ANTIGRAVITY_BRAIN_DIR = HOME / ".gemini" / "antigravity" / "brain"

# Ports
ASTRBOT_WEBUI_PORT = 6185
ASTRBOT_ONEBOT_PORT = 6199
NERONET_WEBUI_PORT = 5099
CLASH_PROXY_PORT = 7897
MONITOR_HTTP_PORT = 6188
LHM_DATA_URL = "http://127.0.0.1:8085/data.json"
ARIA2_RPC_PORT = 6800
ARIA2_RPC_URL = f"http://127.0.0.1:{ARIA2_RPC_PORT}/jsonrpc"
ARIA2_CONF_PATH = HOME / "aria2" / "aria2.conf"
ARIANG_HTML_PATH = HOME / "aria2" / "ariang" / "index.html"

# Quick links
URL_ASTRBOT_WEBUI = f"http://127.0.0.1:{ASTRBOT_WEBUI_PORT}"
URL_NERONET_WEBUI = f"http://127.0.0.1:{NERONET_WEBUI_PORT}"
URL_AI_STUDIO_BILLING = "https://aistudio.google.com/spend"
URL_BAILIAN_BILLING = "https://bailian.console.aliyun.com/?tab=model#/model-usage"

# Monthly budgets & public pricing estimates (per 1M tokens)
GEMINI_MONTHLY_BUDGET_USD = 10.0
GEMINI_PRICE_INPUT_PER_M = 1.50
GEMINI_PRICE_CACHED_PER_M = 0.075
GEMINI_PRICE_OUTPUT_PER_M = 7.50

QWEN_MONTHLY_BUDGET_CNY = 20.0
QWEN_PRICE_INPUT_PER_M = 0.15
QWEN_PRICE_CACHED_PER_M = 0.03
QWEN_PRICE_OUTPUT_PER_M = 1.50

# Refresh intervals
FAST_POLL_MS = 5000      # System & service status (5s)
USAGE_CACHE_SEC = 60     # SQLite usage aggregation cache (60s)
