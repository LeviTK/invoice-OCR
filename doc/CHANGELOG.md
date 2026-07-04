# Changelog

## v0.1.0

- 将项目改造为发票二维码批量识别工具
- 扫描本地发票图片目录，识别二维码并生成 `invoice_results.csv`
- CSV 仅输出发票名称、开票日期、发票号码、开票金额
- 移除旧的图片重命名、条形码单号识别、OCR 兜底、远程安装脚本和旧 Release/GitHub Actions 构建链路
- 简化启动入口，仅保留 `start.bat` / `start.command` 作为日常启动命令
- 默认发票图片目录统一为 `01_invoice/`，项目文档移动到 `doc/`
