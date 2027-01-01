RouteRank 3.2 — Windows 本机控制台

完整说明请阅读 docs/README.md，所有命令在 RouteRank 根目录执行。
双击 RouteRank.pyw 启动。run.bat 仅本地运行，auto.bat 每日增量/每周全量；sync.bat 与 sync-auto.bat 还会发布到已配置 GitHub 仓库。
离线回归：py -3 -B -m unittest -v
真实采集核验：py -3 -B smoke_release.py --check
源码不含本机运行记录、缓存、私有模板、凭据或本机导出包。
