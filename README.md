# 手游文案抓取工具

从 **TapTap（国内）** 和 **Google Play（海外）** 抓取手游信息，自动清洗后生成 **2–4 句短视频口播文案**（爽点/机制/剧情三种风格），并自动下载游戏 **icon**。

## 功能

- ✅ TapTap 搜索 + 详情抓取（国内手游首选）
- ✅ Google Play 搜索 + 详情抓取（海外手游）
- ✅ 自动清洗文案（去 HTML/表情/免责声明/健康游戏忠告等）
- ✅ 生成 3 版短视频文案（爽点版/机制版/剧情版）
- ✅ 自动下载游戏 icon 到 `output/icons/`
- ✅ 输出 `.md`（人类可读）和 `.json`（程序可用）

## 安装

```powershell
cd D:\wealth\code
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 用法

### 方式 1：双击 bat 文件（推荐，避免中文乱码）

- **`run.bat`** → TapTap（国内手游）
- **`run_gplay.bat`** → Google Play（海外手游）

双击后会询问：
1. 输入游戏名（中文）
2. 是否输入英文名以提高搜索准确度（推荐，尤其是搜不到时）

**示例**：
```
请输入游戏名（中文）: 贪婪地牢
是否输入英文名以提高搜索准确度？(Y/N，默认N): Y
请输入游戏英文名（可选，直接回车跳过）: Greedy Dungeon
```

### 方式 2：命令行

#### TapTap（国内手游，默认）

```powershell
# 只用中文名
.\.venv\Scripts\python scripts\generate_copy.py --term "原神"

# 同时用中英文名（提高搜索准确度）
.\.venv\Scripts\python scripts\generate_copy.py --term "贪婪地牢" --english "Greedy Dungeon"
```

#### Google Play（海外手游）

```powershell
.\.venv\Scripts\python scripts\generate_copy.py --term "Genshin Impact" --source gplay
.\.venv\Scripts\python scripts\generate_copy.py --term "PUBG Mobile" --source gplay
```

### 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--term` | 游戏名（中文，必填） | - |
| `--english` / `--en` | 游戏英文名（可选，提高搜索准确度） | - |
| `--source` | 数据源：`taptap` / `gplay` | `taptap` |
| `--lang` | Google Play 语言 | `zh-CN` |
| `--outdir` | 输出目录 | `output` |
| `--no-icon` | 不下载 icon 和封面图 | 否 |

### 搜索策略

- 如果提供了英文名：**优先使用英文名搜索**，如果没结果再用中文名搜索
- 如果只提供了中文名：直接使用中文名搜索
- 如果有多个结果：会优先选择最匹配的（同时包含中英文关键词的结果）

## 输出示例

运行后会在 `output/` 生成：

```
output/
├── 原神_12345_taptap_20260107_180000.md      # 文案（人类可读）
├── 原神_12345_taptap_20260107_180000.json    # 结构化数据
└── icons/
    └── 原神_12345.png                         # 游戏 icon
```

### 文案示例

```markdown
## 短视频口播文案（2–4 句）

### 爽点版
这款《原神》你别错过！在提瓦特大陆上展开冒险，探索七国风光...

### 机制版
想找一款上手快但越玩越上头的？《原神》可以看看。开放世界动作RPG...

### 剧情版
如果你喜欢有氛围的故事向体验，《原神》很值得一试。寻找失散的血亲...
```

## 注意事项

- **TapTap**：国内手游覆盖最全，中文描述质量高，推荐优先使用
- **自动补充 Google Play 数据**：
  - 脚本会自动尝试从 Google Play 获取补充信息（更多截图、更详细的描述等）
  - **如果需要访问 Google Play，请确保你的网络环境可以访问（需要 VPN/代理）**
  - 如果 Google Play 访问失败，只显示警告，不影响主流程，仍然使用 TapTap 数据
  - 如果配置了系统代理，脚本会自动使用（通过 requests 库）
- **英文名搜索**：如果中文名搜不到或搜错了，强烈建议输入英文名提高准确度（例如"贪婪地牢"可能搜到"贪婪洞窟"，但输入 "Greedy Dungeon" 就能准确找到）
- **icon 和封面图下载**：自动保存到 `output/游戏名/` 文件夹
  - `icon.png` - 游戏图标
  - `cover1.jpg`, `cover2.jpg` 等 - 封面图候选（高分辨率，至少 800x600）
  - 脚本会自动下载多个封面图候选（来自 TapTap + Google Play），你可以查看文件夹选择最喜欢的

## 文件说明

```
D:\wealth\code\
├── scripts/
│   └── generate_copy.py    # 主脚本
├── output/                  # 输出目录
│   └── icons/              # icon 存放目录
├── requirements.txt
└── README.md
```
