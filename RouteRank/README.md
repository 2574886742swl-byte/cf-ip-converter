# RouteRank 3.2 · Windows 本机控制台

解压仓库 ZIP，进入 RouteRank，安装 Python 3.10+（无需第三方 Python 库），双击 **RouteRank.pyw**；若没有 .pyw 关联，在此目录执行 py -3 dashboard.py。

[完整使用说明及 3.1/3.2 更新说明](docs/README.md) · [公开订阅目录](../output/README.md)

## 日常操作

- “只检查采集源”：仅刷新公开目录及来源缓存，不测速、不发布。
- **run.bat**：一次本地采集、增量测速、排名和导出；**auto.bat**：每日增量、距上次全量满7天触发全量，完成后等待24小时，需要电脑和后台持续运行。
- **sync.bat / sync-auto.bat**：本地流程成功后同时更新公开订阅，需 Git for Windows 与仓库写权限；请先验证本地流程。
- **export.bat**：只从最新有效完整历史批次重建本地导出；**publish.bat**：单独发布已有本地导出包。

## 目录结构

- app/：程序核心及控制台界面。
- tests/：离线回归、实际启动核验；根目录的少量 .py 和 .bat 是兼容入口。
- docs/：完整说明及公开来源审核表格。
- settings.json：公开默认设置；sources.json、catalog.json、source-catalog-reviewed.json：公开来源注册和审核数据；github-links.txt：现有公开订阅链接。
- runs/、data/、source-cache/ 与本地排名/导出、审计、缓存等由本地运行生成，不属于公开源码；不要上传这些数据、个人模板或凭据。

## 升级说明

先停止旧控制台任务并退出，备份原目录。保留原有 runs、data、source-cache、settings.json 与个人配置、历史和已有导出结果。推荐将新源码解压到新目录再迁移所需数据，避免旧版测试文件混入根目录。无需将任何私人节点链接上传到 GitHub。

## 开发者验证

从 RouteRank 根目录执行 py -3 -B -m unittest -v，全部回归使用模拟测量、回环 HTTP 和临时本地 Git 仓库，不推送远端。py -3 -B smoke_release.py 验证真实启动和回环接口；加 --check 会实际访问公开订阅源，只有在已有历史数据的独立副本中才加 --export 核验真实导出。以上验证不发布线上订阅。
