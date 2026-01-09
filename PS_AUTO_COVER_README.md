# Photoshop 自动套模板功能使用说明

## 功能概述

自动调用 Photoshop，将下载的 icon 和封面图套入你的模板 PSD，并导出最终的 JPG 封面图。

## 准备工作

### 1. 准备模板 PSD 文件

创建一个 Photoshop 模板文件，包含以下图层：

- **icon 图层**（默认名称：`icon`）：用于放置游戏图标
- **cover 图层**（默认名称：`cover`）：用于放置封面图

**图层名称可以自定义**，在调用时通过参数指定。

### 2. 确保 Photoshop 已安装

脚本会自动检测 Photoshop 的安装路径。如果检测不到，可能需要：

- 手动指定 Photoshop 路径
- 或将 Photoshop 添加到系统 PATH

支持的 Photoshop 版本：
- Photoshop 2024
- Photoshop 2023
- Photoshop 2022
- Photoshop 2021
- Photoshop CC 2019/2018

## 使用方法

### 方法一：通过 generate_copy.py 自动调用（推荐）

在运行 `generate_copy.py` 时添加 `--ps-template` 参数：

```bash
python scripts/generate_copy.py --ps-template "template.psd"
```

**完整流程：**

1. 脚本会自动下载 icon 和封面图
2. 提示你选择一张封面图（输入数字 1-N）
3. 自动调用 Photoshop 处理
4. 生成 `cover_final.jpg` 文件

**自定义图层名称：**

```bash
python scripts/generate_copy.py \
    --ps-template "template.psd" \
    --ps-icon-layer "游戏图标" \
    --ps-cover-layer "封面背景"
```

### 方法二：单独调用 PS 脚本

如果已经下载好了 icon 和封面图，可以单独调用：

```bash
python scripts/ps_auto_cover.py \
    template.psd \
    icon.png \
    cover1.jpg \
    output.jpg \
    icon \
    cover
```

**参数说明：**
1. `template.psd` - 模板 PSD 文件路径
2. `icon.png` - icon 图片路径
3. `cover1.jpg` - 封面图路径
4. `output.jpg` - 输出 JPG 路径
5. `icon` - icon 图层名称（可选，默认 "icon"）
6. `cover` - 封面图层名称（可选，默认 "cover"）

### 方法三：在 run.bat 中配置（推荐用于日常使用）

修改 `run.bat`，添加 PS 模板参数：

```batch
@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found!
    pause
    exit /b 1
)

REM 设置 PS 模板路径（修改为你的模板路径）
set PS_TEMPLATE=D:\wealth\code\template.psd

"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\generate_copy.py" --source taptap --ps-template "%PS_TEMPLATE%"
pause
```

## 工作流程

1. **下载资源** → 脚本下载 icon 和封面图到游戏文件夹
2. **选择封面图** → 脚本列出所有封面图，你选择一张
3. **调用 PS** → 自动调用 Photoshop：
   - 打开模板 PSD
   - 将 icon 替换到指定图层
   - 将封面图缩放居中后替换到指定图层
   - 导出高质量 JPG（质量 12/12）
4. **完成** → 生成 `cover_final.jpg` 文件

## 注意事项

### 图层名称

- 确保 PSD 模板中的图层名称与参数中指定的名称一致
- 图层名称区分大小写
- 如果找不到图层，脚本会显示警告但不会中断流程

### 图片处理

- **Icon**：会直接替换到图层中（保持原尺寸，建议 icon 图层尺寸匹配）
- **封面图**：会自动缩放并居中到封面图层的边界框内

### 输出质量

- JPG 质量设置为 12（最高质量）
- 如果模板很大，生成的文件可能会比较大
- 可以通过修改 JSX 脚本中的 `jpegOptions.quality` 调整质量（1-12）

### 故障排查

**问题：找不到 Photoshop**
- 解决：手动指定 Photoshop 路径，或检查是否已安装

**问题：找不到图层**
- 解决：检查图层名称是否正确，确保 PSD 文件中的图层名称与参数一致

**问题：图片没有替换**
- 解决：检查图层是否被锁定，确保图层可以编辑

**问题：PS 执行超时**
- 解决：检查模板文件是否过大，或手动在 PS 中处理

## 文件结构

```
D:\wealth\code\
├── scripts/
│   ├── generate_copy.py      # 主脚本（已集成 PS 调用）
│   ├── ps_auto_cover.py      # PS 脚本调用器
│   └── ps_auto_cover.jsx     # PS ExtendScript 脚本
├── template.psd              # 你的 PS 模板（需要自己创建）
└── output/
    └── 游戏名/
        ├── icon.png
        ├── cover1.jpg
        ├── cover2.jpg
        └── cover_final.jpg   # PS 处理后的最终封面
```

## 示例：创建模板 PSD

1. 打开 Photoshop
2. 创建新文档（推荐尺寸：1080x1920 或你的视频尺寸）
3. 创建两个图层：
   - 图层1：重命名为 `icon`，用于放置游戏图标
   - 图层2：重命名为 `cover`，用于放置封面图
4. 调整图层位置和大小
5. 保存为 PSD 文件

**提示：**
- icon 图层可以设置为圆角矩形或其他形状的蒙版
- cover 图层可以添加一些效果（模糊、渐变等）
- 可以添加文字图层等其他元素，它们不会被脚本修改

## 进阶：修改 JSX 脚本

如果需要自定义 PS 处理逻辑，可以编辑 `scripts/ps_auto_cover.jsx`：

- 修改 JPG 质量：找到 `jpegOptions.quality = 12;`
- 修改图片处理方式：在替换图层的部分添加滤镜、调整等
- 添加其他图层处理：在导出前添加文字、效果等

**注意：** 修改 JSX 脚本需要了解 ExtendScript 语法。
