# Xiaoyu Monitor (夕小语桌面监控挂件 + 局域网监控面板)

一款专为 Windows 小主机 / AstrBot + NeroNet 运行环境设计的超轻量桌面悬浮监控挂件，内置局域网 Web 监控面板（默认端口 `6188`）。零重型前端依赖，内存占用约 25~50 MB。

## ✨ 核心特性

- **系统占用监控**：实时监控 CPU（跨线程精准采样）、内存（80% 黄 / 90% 红预警）、C 盘空间与开机时长。
- **独立温度监控模块**：对接开源 [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor)（本地 `127.0.0.1:8085/data.json`），实时显示 **CPU / 核显 / 硬盘** 温度并支持高温变色告警。
- **服务运行态监控**：实时检测 `AstrBot`、`NeroNet`、`OneBot WS`、`QQ NT`、`Clash`、`Antigravity` 在线状态与内存占用。
- **合规 API 用量监控**：
  - **Gemini**：只读聚合本地 SQLite 账本（`data_v4.db` 与 `companion-v2.sqlite3`），统计当日/本月调用次数与费用估算。
  - **阿里云百炼 / Qwen**：支持配置**只读 RAM 子账号**（`AliyunBSSReadOnlyAccess`），通过阿里云官方 BSSOpenApi 查询实时余额与本月账单（原价、免费额度抵扣、实付）。
  - **Antigravity**：统计本地 5h / 7d 对话活跃度参考（不探测任何未公开接口）。
- **手机 App 风格 3×2 快捷入口**：支持自定义原生图标，一键直达 AstrBot 控制台、NeroNet、Antigravity、重启后端、日志目录与局域网监控页。
- **桌面悬浮交互**：暗色磨砂卡片、可拖拽并记忆位置、置顶开关（📌）、迷你状态条折叠（—）、右键菜单、单实例防多开。
- **内置局域网监控页**：无需额外安装 Web 服务器，同一局域网下的手机或电脑浏览器打开 `http://<主机IP>:6188` 即可实时查看。

## 🚀 快速开始

### 1. 环境要求
- Windows 10 / 11
- Python 3.10+（需安装 `psutil`、`Pillow`；若已安装 AstrBot 桌面版，可直接复用其内置 Python）

```bash
pip install psutil pillow
```

### 2. 启动挂件
直接双击 `start_monitor.bat` 或 `start_monitor.vbs`（无黑框后台启动），也可命令行运行：

```bash
pythonw widget.py
```

### 3. （可选）配置阿里云官方只读账单
1. 复制 `secrets.example.json` 为 `secrets.json`（已被 `.gitignore` 忽略，切勿提交到公开仓库）。
2. 在阿里云 RAM 控制台创建只读子账号并仅授予 **`AliyunBSSReadOnlyAccess`** 权限，填入 AccessKey：

```json
{
  "aliyun_access_key_id": "YOUR_READONLY_ACCESS_KEY_ID",
  "aliyun_access_key_secret": "YOUR_READONLY_ACCESS_KEY_SECRET"
}
```

### 4. （可选）开启硬件温度监控
1. 下载开源 [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases)（v0.9.5+ 配合微软签名驱动 PawnIO）。
2. 在 LibreHardwareMonitor 中开启内置 HTTP Server（`127.0.0.1:8085`）并设为管理员计划任务开机最小化自启。
3. 挂件会自动探测 `http://127.0.0.1:8085/data.json` 并点亮「温度监控」卡片。

## 📁 项目结构

```text
xiaoyu-monitor/
├── widget.py             # Tkinter 桌面悬浮挂件主程序
├── server.py             # 内置局域网 HTTP 监控面板 (:6188)
├── collector.py          # 系统资源、温度、服务与只读 SQLite 采集器
├── aliyun_billing.py     # 阿里云官方 BSSOpenApi 只读账单客户端（纯标准库）
├── icons.py              # 40x40 统一圆角 App 图标生成器
├── actions.py            # 快捷入口与后端重启操作
├── config.py             # 路径、端口、预算与刷新间隔配置
├── start_monitor.vbs     # 无黑框启动脚本
├── start_monitor.bat     # 批处理启动入口
├── secrets.example.json  # 密钥配置模板
└── assets/               # 快捷入口图标资源
```

## 📄 开源协议

MIT License
