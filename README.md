# Cloudflare IPv4 优选采集与本地测速

本分支用于构建完整候选池，并在用户本地网络上进行三阶段筛选和排名。

## 工作流程

1. `sources.json`：维护 BestCF 与独立项目的全球、地区、运营商和补充来源。
2. `collect.py`：并行采集 IPv4:端口列表，剔除生成页面标记行，合并重复端点并保留来源元数据。
3. `tester.py`：本地 TCP/TLS 全量初筛、小流量来源均衡抽样、少量多轮下载复测。
4. 输出综合榜、速度榜、稳定性榜、地区标签榜和 IP:端口列表。

## 使用

Windows 10/11 + Python 3.11+：
- 双击 `run-collector.bat`
- 然后双击 `run-tester.bat`

完整来源见 [SOURCES.md](SOURCES.md)，使用说明见 [WINDOWS-TESTER.md](WINDOWS-TESTER.md)。

## 范围说明

- 默认候选池仅含 IPv4；IPv6、随机 API 和 WARP/MASQUE 地址池独立管理。
- 地区/运营商标签是来源提供的元数据，不作为最终网络质量结论。
- 排名只反映本机当前网络和运营商线路；GitHub Actions 只做公开来源采集，不代表大陆网络测速。
- `subscription.txt` 是 IP:端口文本列表，不是 VLESS/VMess 完整配置。
