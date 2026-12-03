# Invoice QR Scanner

批量识别本地发票图片中的二维码，并在发票图片所在文件夹生成 CSV 结果文件。

当前项目已经收缩为单一功能：

```text
发票图片目录
  ↓
按文件名 A-Z 排序并重命名为 001-999 / 0001 起
  ↓
识别每张图片中的二维码
  ↓
解析发票字段
  ↓
生成 invoice_results.csv
```

## 当前功能

- 扫描一个本地发票图片目录
- 先按原文件名 A-Z 排序，再将图片重命名为 `001`、`002` ... `999`；第 1000 张起重命名为 `0001`、`0002` ...
- 识别图片里的二维码
- 解析常见增值税发票二维码字段
- 支持新版电子发票/数电票中“发票代码、校验码为空”的二维码格式
- 在图片目录生成 CSV 文件
- 识别失败、图片损坏、二维码格式未知时，CSV 保留重命名后的图片文件名，并在 `识别结果` 中输出原因
- 支持命令行传目录，也支持无参数交互输入目录

## 支持的图片格式

```text
.jpg
.jpeg
.png
.webp
.bmp
.tif
.tiff
```

当前只扫描指定目录下的图片文件，不递归扫描子目录。

## 使用方式

普通用户推荐：

- Windows：把发票图片放入 `01_invoice/`，双击 `start.bat`
- macOS：把发票图片放入 `01_invoice/`，双击 `start.command`

首次启动会自动创建本地 `.venv/` 并安装依赖。

命令行方式：

默认扫描项目内 `01_invoice/`：

```bash
python -m src scan
```

扫描指定目录：

```bash
python -m src scan /path/to/invoices
```

也可以省略 `scan`：

```bash
python -m src /path/to/invoices
```

指定输出文件名：

```bash
python -m src scan /path/to/invoices --output invoices.csv
```

如果 `--output` 是相对路径，会写入发票图片目录内。默认输出为：

```text
/path/to/invoices/invoice_results.csv
```

安装为 CLI 后可使用：

```bash
invoice-qr scan /path/to/invoices
invoice-qr-scanner scan /path/to/invoices
```

## CSV 字段

生成的 CSV 使用 `utf-8-sig` 编码，方便 Excel 直接打开。当前输出 5 列：

| 字段 | 说明 |
|---|---|
| `发票名称` | 重命名后的发票图片文件名 |
| `识别结果` | `识别成功`，或失败原因（例如 `识别失败，无二维码`） |
| `开票日期` | 格式化后的开票日期 |
| `发票号码` | 发票号码 |
| `开票金额` | 发票金额 |

## 发票二维码解析格式

优先支持常见格式：

```text
01,发票类型,发票代码,发票号码,金额,开票日期,校验码,...
```

也支持新版电子发票/数电票常见格式，例如：

```text
01,31,,26322000005399718286,38998.00,20260702,,3F32
```

其中发票代码和校验码为空；CSV 会输出重命名后的图片文件名、识别结果、开票日期、发票号码、开票金额。

如果二维码识别失败、图片损坏或二维码格式未知，CSV 仍会输出该图片文件名，并在 `识别结果` 中写明原因；没有识别到二维码时输出 `识别失败，无二维码`。

## 项目结构

```text
002-invoice-OCR/
├── 01_invoice/        # 默认发票图片目录
├── doc/               # 项目文档与变更记录
├── start.bat
├── start.command
├── setup.bat
├── setup.sh
├── 启动命令说明.txt
├── pyproject.toml
├── src/
│   ├── __main__.py      # CLI 入口
│   ├── pipeline.py      # 批量扫描、解析、CSV 导出
│   ├── qrcode_scan.py   # 二维码识别与增强扫描
│   ├── config.py
│   ├── models.py
│   └── utils.py
└── tests/
```

启动脚本说明：

- `start.bat` / `start.command`：日常启动入口，自动准备环境并扫描 `01_invoice/`
- `setup.bat` / `setup.sh`：环境初始化脚本，由 `start.*` 自动调用，通常不需要手动运行
- `启动命令说明.txt`：解释 4 个根目录启动命令的区别

更多项目说明见 [`doc/项目指南.md`](doc/项目指南.md)，项目变更记录见 [`doc/CHANGELOG.md`](doc/CHANGELOG.md)。

## 开发验证

```bash
.venv/bin/python -m unittest discover -s tests -v
```
