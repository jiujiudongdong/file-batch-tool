# file-batch-tool

> 一个零 GUI、零魔法、全 Python 标准库 + Pillow + pypdf 的命令行批量文件处理小工具。

## 一句话简介

用一条命令批量改文件名、按规则归档、压缩转格式图片、合并拆分 PDF——全程 dry-run 可预览、不覆盖、失败不中断。

## 技术栈

- **Python 3.10+**
- `Pillow==11.1.0` — 图片读写 / 压缩 / 格式转换
- `pypdf==5.1.0` — PDF 合并 / 拆分
- 所有路径用 `pathlib.Path`，零硬编码绝对路径

## 目录结构

```
file-batch-tool/
├── main.py                    # CLI 入口，argparse 子命令
├── core/
│   ├── __init__.py            # Stats / iter_files（共享统计与遍历）
│   ├── rename.py              # 批量重命名（seq / date / regex）
│   ├── organize.py            # 按扩展名或修改日期归档
│   ├── image_ops.py           # 图片批量压缩 / 格式转换
│   └── pdf_ops.py             # PDF 合并 / 按页码拆分
├── tests/                     # pytest 自动化测试
├── requirements.txt           # 运行时依赖（锁定版本）
├── requirements-dev.txt       # 开发依赖 = requirements.txt + pytest
├── .gitignore
├── LICENSE                    # MIT
└── README.md
```

## 安装

```powershell
# 1. 创建虚拟环境（推荐）
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 安装运行时依赖
pip install -r requirements.txt

# 或者——包含 pytest 的全套开发环境
pip install -r requirements-dev.txt
```

## 命令一览

四个子命令：`rename` / `organize` / `image` / `pdf`，每个都支持 `--dry-run`。

| 子命令 | 功能 |
|---|---|
| `rename` | 批量重命名：序号前缀 / 日期前缀 / 正则替换 |
| `organize` | 按扩展名或文件修改日期归档到子目录 |
| `image` | 批量压缩 / 批量格式转换 |
| `pdf` | 多文件合并 / 单文件按页码范围拆分 |

## 用法示例

### 1. 批量重命名

```powershell
# 序号前缀（3 位补零）
python main.py rename --source D:\photos --pattern seq --width 3
# IMG_001.jpg -> 001_IMG_001.jpg

# 日期前缀（取自文件 mtime）
python main.py rename --source D:\photos --pattern date --date-format "%Y-%m-%d"
# photo.png -> 2025-12-14_photo.png

# 正则替换：把 IMG_ 改成 照片_
python main.py rename --source D:\photos --pattern regex --regex "IMG_" --replace "照片_"

# 干跑预览，不改动任何文件
python main.py rename --source D:\photos --pattern seq --dry-run
```

### 2. 按规则归档

```powershell
# 按扩展名归档：生成 jpg/、pdf/、no_ext/ 子目录
python main.py organize --source D:\downloads --by ext

# 按修改日期（年/月）归档
python main.py organize --source D:\downloads --by date --granularity month

# 指定归档根目录（默认是 --source 自身）
python main.py organize --source D:\incoming --target D:\archive --by ext --dry-run
```

### 3. 图片处理

```powershell
# 压缩：最长边缩到 800 像素，JPEG 质量 80
python main.py image --source D:\raw --action compress --max-size 800 --quality 80

# 格式转换：PNG -> JPG（RGBA 自动铺白底）
python main.py image --source D:\raw --action convert --to jpg

# 干跑模式
python main.py image --source D:\raw --action compress --max-size 1024 --dry-run
```

### 4. PDF 处理

```powershell
# 合并：按输入顺序合并
python main.py pdf --action merge --inputs a.pdf b.pdf c.pdf --output merged.pdf

# 拆分：拆出第 1-3 页和第 5 页
python main.py pdf --action split --input big.pdf --pages "1-3,5"
# 默认输出到 <input 所在目录>/split/，可通过 --output-dir 改
```

## `--dry-run` 干跑模式

**所有子命令都支持 `--dry-run`**，只打印将要执行的操作，不动磁盘上任何文件、不创建任何子目录：

```powershell
python main.py rename --source D:\batch --pattern seq --dry-run
```

示例输出（完整日志带中文时间戳和级别）：

```
2025-12-14 10:03:21 [信息] 开始执行子命令：rename
2025-12-14 10:03:21 [信息] [干跑] 重命名：a.png -> 001_a.png
2025-12-14 10:03:21 [信息] [干跑] 重命名：b.jpg -> 002_b.jpg
2025-12-14 10:03:21 [信息] 干跑结果：成功 2 个｜失败 0 个｜跳过 0 个
2025-12-14 10:03:21 [信息] 子命令执行结束，退出码 0
```

## 执行统计

每次命令结束都打印统计和失败明细：

```
2025-12-14 10:04:00 [信息] 执行结果：成功 8 个｜失败 2 个｜跳过 1 个
2025-12-14 10:04:00 [警告] 失败明细（共 2 条）：
2025-12-14 10:04:00 [警告]   - C:\photos\broken.jpg：cannot identify image file
2025-12-14 10:04:00 [警告]   - C:\photos\locked.png：[WinError 5] 拒绝访问
```

单个文件失败**不会中断整个批次**，捕获异常后记录到失败列表，所有文件处理完统一打印。

## 运行测试

```powershell
pip install -r requirements-dev.txt
pytest -q
```

当前套件覆盖 27 个测试用例（全绿）：

- **rename**: seq / date / regex / backreference / dry-run 不变性 / 非法正则记失败 / 正则生成空文件名被拦截 / `..` 被拦截 / 目标已存在跳过 / 批次内重名跳过 / 目录不存在
- **organize**: 按扩展名归档 / 按月归档 / dry-run 不移动 / 目标已存在跳过
- **image**: 等比缩放 / dry-run 不写盘 / RGBA→JPG 变 RGB / PNG→WEBP / 损坏图片记失败
- **pdf**: 2+3=5 页合并 / 少于 2 输入失败 / 坏 PDF 跳过继续 / `1-3,5` 拆分 / 页码越界失败 / dry-run 不写盘

## 设计约束与取舍

| 约束 | 实现 |
|---|---|
| 命令行用 argparse + 子命令 | `main.py` 里 `build_parser()` 统一构建 |
| 路径用 `pathlib.Path` | 零 `os.path` 调用，零硬编码绝对路径 |
| 异常不中断批次 | 每个业务循环都有 try/except，`Stats` 统一聚合 |
| dry-run 共用校验逻辑 | `rename._validate_new_name` 在 dry-run 和真实执行前都调用 |
| 禁止覆盖已存在文件 | `rename.organize` 都检查 `target.exists()` 和批次内 `planned` 集合 |
| 日志全中文 + 时间戳 | `CnFormatter` 把 INFO→信息、WARNING→警告 |
| 依赖按需加载 | `image` / `pdf` 子命令内部才 import，缺库时中文提示 |

## 许可

MIT License — 见 [LICENSE](LICENSE)。
