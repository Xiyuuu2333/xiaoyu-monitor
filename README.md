# Xiaoyu Monitor | 夕小语桌面监控挂件 + 局域网监控面板

**English** | [中文](#中文说明)

A lightweight Windows floating desktop monitor widget + embedded LAN web dashboard (default port `6188`) designed for low-RAM mini-PCs running AstrBot & NeroNet. Zero heavy frontend frameworks (~25–50 MB RAM).

### ✨ Key Features
- **Resource & Dedicated Temperature Modules**: Real-time cross-thread CPU, RAM (80%/90% alerts), C: disk, uptime, plus a dedicated **Temperature Card** (CPU / iGPU / SSD via local LibreHardwareMonitor `127.0.0.1:8085/data.json`).
- **Service Health Matrix**: Live status & memory footprint for `AstrBot`, `NeroNet`, `OneBot WS`, `QQ NT`, `Clash`, `Antigravity`, and `Aria2`.
- **ToS-Compliant API Usage Tracking**:
  - **Gemini**: Read-only local SQLite ledger + customizable prepaid balance mode (right-click -> calibrate balance; automatically excludes free-tier sources).
  - **Alibaba Cloud / Qwen**: Official read-only RAM (`AliyunBSSReadOnlyAccess`) BSSOpenApi balance & monthly bill query.
  - **Antigravity**: Local 5h/7d transcript activity reference only (strictly ToS-compliant, zero private endpoint probing).
- **Aria2 Remote Downloader + Embedded AriaNg**: Paste HTTP/HTTPS or `magnet:?` links directly on the LAN dashboard (`:6188`) to start downloads, and open built-in `/ariang` with one click.
- **3×2 Smartphone App-Icon Dock**: Uniform 40×40 rounded-square quick launchers, draggable position memory, always-on-top toggle (`📌`), and mini-bar mode (`—`).

### 🚀 Quick Start
```bash
pip install psutil pillow
pythonw widget.py   # or double-click start_monitor.vbs / start_monitor.bat
```
Copy `secrets.example.json` to `secrets.json` if you want official Alibaba Cloud read-only billing.

---

<a id="中文说明"></a>
## 中文说明

一款专为 Windows 小主机 / AstrBot + NeroNet 运行环境设计的超轻量桌面悬浮监控挂件，内置局域网 Web 监控面板（默认端口 `6188`），内存占用约 25~50 MB。

### ✨ 核心特性
- **占用与温度双独立模块**：实时监控 CPU（跨线程精准采样）、内存（80% 黄 / 90% 红预警）、C 盘空间与开机时长；独立**温度监控卡片**对接本地开源 [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor)（`127.0.0.1:8085/data.json`），显示 **CPU / 核显 / 硬盘** 实时温度与高温告警。
- **服务运行态监控**：实时检测 `AstrBot`、`NeroNet`、`OneBot WS`、`QQ NT`、`Clash`、`Antigravity`、`Aria2` 在线状态与内存占用。
- **100% 合规 API 用量监控**：
  - **Gemini**：只读聚合本地 SQLite 账本，支持**余额扣减模式**与右键一键校准余额（自动排除免费层源）。
  - **阿里云百炼 / Qwen**：支持配置只读 RAM 子账号（`AliyunBSSReadOnlyAccess`），通过官方 BSSOpenApi 查询余额与本月账单。
  - **Antigravity**：仅统计本地 5h / 7d 对话活跃度参考，不探测任何未公开接口。
- **内置 Aria2 远程下载栏 + AriaNg**：在局域网监控页直接粘贴直链或 `magnet:?` 磁力链接即可开始下载，右上角一键免密打开内置 `/ariang` 查看进度。
- **手机 App 风格 3×2 快捷入口**：40×40 统一圆角图标、可拖拽记忆位置、置顶开关（📌）与迷你条折叠（—）。

### 🚀 快速开始
1. 安装依赖：`pip install psutil pillow`
2. 双击 `start_monitor.bat` 或 `start_monitor.vbs` 启动挂件；
3. （可选）复制 `secrets.example.json` 为 `secrets.json` 填入阿里云只读 RAM AccessKey；
4. （可选）配置 LibreHardwareMonitor（`:8085`）开启温度卡片，配置无头 Aria2（`:6800`）开启网页下载栏。

## 📄 License
MIT License
