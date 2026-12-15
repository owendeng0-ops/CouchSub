# CouchSub · 客厅字幕

> 让主机游戏（PS5）的离线警用电台中文字幕，直接叠在你的电视原生 HDMI 画面上——无需采集卡、无需把电脑画面投回电视、电脑端零外放回声。

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

## 架构概览

```text
PS5 ────────── HDMI 原生画面 + 手柄直连 ──────────→ 电视 (VIDAA / Android TV)
 │                                                        ↑
 │ Remote Play / PeaSyo 音频流                            │ 仅传输警频中文字幕
 ↓                                                        │ (LAN 只读 HTTP :18765)
Windows PC                                                │
 ├─ 虚拟声卡隔离 (PeaSyo → Steam Streaming Speakers)       │
 ├─ 离线四库音频指纹识别 (gta6Localization + GameSub)       │
 └─ CouchSub 桥接与健康监测服务 ────────────────────────────┘
```

玩家继续用电视直连 PS5 的原生 4K/HDR HDMI 画面和主机手柄，Windows 电脑只作为后台音频识别节点，将实时识别出的警频中文字幕推送到电视左上角悬浮层。

## 核心特点

- **极简原生 Android TV 悬浮窗客户端（`android-tv/`）**
  - 使用 Android 原生 `TextView` + `WindowManager` 绘制，不依赖 `WebView`、AndroidX、ADB 或后台保活服务。
  - 仅申请 `INTERNET` 和 `SYSTEM_ALERT_WINDOW` 两个权限，编译后 APK 仅约 **15 KB**。
  - 已在海信 **VIDAA 电视**（Android TV 底层）实机验证直接叠在 PS5 HDMI 游戏画面之上。
  - 平时无警频播报时自动隐藏不遮挡画面，识别到警频时自动弹出。
- **客厅无回声虚拟音频隔离（`scripts/route-audio-virtual.ps1`）**
  - 通过 Windows 应用级音频策略将串流软件（如 `PeaSyo4Desk.exe`）单独定向至虚拟播放设备（如 `Steam Streaming Speakers`），电脑物理音箱完全无游戏外放声，同时不影响电脑上其他软件正常使用音箱。
- **局域网只读桥接与稳定性增强（`windows/live.py`、`windows/bridge.py`）**
  - 本地控制面板仅监听 `127.0.0.1:18766`，局域网 `:18765` 仅暴露只读警频字幕状态和手机查看页。
  - 显式启用 `GAMESUB_GROUPED_COMPAT=process`，解决 `GameSub` 独立目录时警频快速扫描原生 DLL 被跳过的问题。
  - 短字幕延长保持（`1.3s`）、12 秒电视显示链路自检（`03-TV-Check.cmd`）、连续 15 秒断音自动在电视端提醒检查串流、以及轮转诊断日志（`stream-health.log`）。

## 目录结构

```text
CouchSub/
├── android-tv/                  # 原生 Android TV 悬浮字幕源码（org.localline.tvhud）
│   ├── AndroidManifest.xml
│   ├── BUILD.txt
│   ├── res/drawable/mark.xml
│   └── src/org/localline/tvhud/
│       ├── Address.java         # 私有局域网 IPv4 校验
│       ├── Main.java            # 遥控器友好配置页与 90 秒离线测试入口
│       └── Strip.java           # 原生悬浮条与 260ms 轮询服务
├── windows/
│   ├── bridge.py                # 局域网只读 HTTP 桥接与固定版本上游引擎引导
│   ├── live.py                  # 增强实时服务（短字幕保持、断音提醒、显示测试、健康日志）
│   ├── 01-Test.cmd              # 阶段 1：局域网时钟测试（无需游戏与字幕库）
│   ├── 02-Live.cmd              # 阶段 2：一键启动实时字幕识别服务
│   └── 03-TV-Check.cmd          # 诊断：向电视发送 12 秒显示通道测试
├── scripts/
│   └── route-audio-virtual.ps1  # Windows 10/11 单应用虚拟声卡隔离脚本
├── docs/
│   └── guide.html               # 完整图文安装与排障指南
├── LICENSE                      # GNU GPL v3.0
└── README.md
```

## 快速开始

详细步骤也可直接用浏览器打开 [docs/guide.html](docs/guide.html) 查看。

### 1. 确认电视支持 HDMI 悬浮窗（90 秒离线测试）

1. 从本仓库 [Releases](../../releases) 下载 `TV-Captions.apk`（或按 [android-tv/BUILD.txt](android-tv/BUILD.txt) 自行编译），通过 U 盘安装到电视。
2. 打开电视上的 **「警频字幕」** → 点击 **「授权悬浮窗」**。
3. 点击 **「测试 90 秒」**，立刻切换电视到 PS5 的 HDMI 输入，确认左上角倒计时正常叠在游戏画面上持续走动。

### 2. 验证局域网连接（时钟测试）

1. 确保 Windows 电脑与电视在同一家庭局域网。
2. 双击运行 `windows/01-Test.cmd`，记下窗口显示的电脑局域网 IP（端口默认 `18765`）。
3. 在电视「警频字幕」中输入该 IP，点击 **「显示实时字幕」** 并切回 HDMI，确认左上角显示随电脑时间跳动的模拟字幕。
4. 测试通过后按 `Ctrl+C` 关闭 `01-Test.cmd`。

### 3. 准备上游字幕库与游戏串流

本仓库**不包含**任何第三方游戏音频、字幕数据库或串流软件，请自行从官方渠道准备：

1. 安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)（`winget install --id=astral-sh.uv -e`）或 Python 3.9+。
2. 在 PS5 开启远程游玩，电脑安装 PS Remote Play 或 PeaSyo 接收游戏音频（建议双账号保持主机手柄直连；并在游戏音频设置中关闭手柄警用电台和手柄扬声器）。
3. 从 [Veyra-NRVideo Releases](https://github.com/Likely7/Veyra-NRVideo/releases) 下载对应显卡的 **Full 4-Ch RadioSub** 完整四库版，校验并解压后初始化得到 `GameSub` 文件夹。

### 4. 启动实时字幕与虚拟声卡隔离

1. 双击运行 `windows/02-Live.cmd`，首次运行按提示将 `GameSub` 文件夹拖入窗口回车，脚本会自动拉取并校验固定版本的上游识别程序并同步依赖。
2. （可选，强烈推荐）保持串流软件运行后，执行虚拟声卡隔离脚本，让串流音频只进虚拟声卡、电脑音箱完全无外放：
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\route-audio-virtual.ps1 -AppName "PeaSyo4Desk.exe" -DeviceMatch "Steam Streaming Speakers"
   ```
3. 待电脑控制页 `http://127.0.0.1:18766/` 显示四库 **4/4 就绪**、音频电平跳动后，在电视「警频字幕」中点击 **「显示实时字幕」** 并切回 PS5 HDMI。
4. 需要随时确认电视显示链路时，可双击 `windows/03-TV-Check.cmd` 发送 12 秒测试字样。

### 可选环境变量

| 变量名 | 说明 |
|---|---|
| `COUCHSUB_PS5_IP` | 指定 PS5 局域网 IP（默认自动监测局域网内 `:9295` TCP 状态） |
| `COUCHSUB_TV_IP` | 指定记录健康日志的电视 IP（默认自动选取最活跃的局域网客户端） |

## 安全与隐私说明

- 局域网 `:18765` 仅接受 RFC1918 私有局域网访问，且仅转发当前警频字幕文本与基础状态，不暴露音频流、设备名或历史记录。
- 本机控制页仅绑定 `127.0.0.1:18766`。
- 仅在可信家庭局域网内使用，请勿将端口映射至公网。

## 致谢与开源许可

CouchSub 的离线音频指纹识别引擎与字幕资源依赖以下优秀开源项目（均需用户自行从上游获取）：

- [gta6Localization](https://github.com/hu19940121/gta6Localization) — 离线 Web HUD 与识别调度框架（GPL-3.0）
- [Veyra-NRVideo](https://github.com/Likely7/Veyra-NRVideo) — `GameSub` 离线音频指纹识别与四库字幕资源

本项目基于 **GNU General Public License v3.0** 开源，完整条款见 [LICENSE](LICENSE)。
