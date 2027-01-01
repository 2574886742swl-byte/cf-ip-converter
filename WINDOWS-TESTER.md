# Windows 本地 Cloudflare IPv4 三阶段测速器

要求：Windows 10/11、Python 3.11 或更高版本。仅使用 Python 标准库，不需要安装 pip 第三方包。

## 快速使用

1. 下载并解压项目 ZIP。
2. 双击 **run-collector.bat**，生成 data/collected-ips.json 和 data/collected-ips.txt。
3. 双击 **run-tester.bat**，等待三阶段测试结束。
4. 查看 data 目录中的输出文件：
   - **speed-results.json**：完整分阶段测试明细。
   - **top10.txt**：综合排名前十。
   - **top-speed.txt**：纯下载速度排名前十。
   - **top-stable.txt**：成功率和速度波动表现较好的前十。
   - **subscription.txt**：前二十名的 IP:端口#备注 文本列表，可供支持该格式的 EDT 面板/订阅变量使用；它不是 VLESS/VMess 等完整代理配置。

## 三阶段测试逻辑

1. **快速初筛**：所有候选仅测试 TCP 连接和 TLS 握手，不下载测速文件。
2. **下载初筛**：按 TLS 握手耗时选取最多 120 个候选，每个下载 128 KB。
3. **稳定性复测**：按下载速度和延迟选取最多 25 个候选，下载 512 KB，测试 3 轮。

按默认参数，下载数据量上限约为 54 MB（不含协议开销）；实际数量通常更少。下载速度只计算 HTTP 响应正文读取阶段，不把 TCP/TLS 握手时间计入吞吐量。HTTP 响应由标准库 http.client 解析，支持 Content-Length 和 chunked 编码。

## 配置

编辑 tester-config.json：

- stage1_workers / stage1_timeout_seconds：全量 TCP/TLS 初筛并发和超时。
- stage2_candidates：进入下载初筛的最大候选数量。
- stage2_download_bytes：每个下载初筛候选的请求字节数。
- stage3_candidates：进入多轮复测的最大候选数量。
- stage3_rounds：复测轮数。
- stage3_download_bytes：每轮复测请求字节数。
- tls_host：TLS SNI 和 HTTP Host，默认 speed.cloudflare.com。

## 评分

综合评分权重：成功率 30%、TLS 延迟 20%、速度稳定性 15%、下载速度 35%。此外单独输出纯下载速度榜和稳定性榜。没有通过第三阶段复测的 IP 不会进入最终排名。

结果只代表运行测速的电脑、当前运营商和当前网络路由；不同地区及电信、联通、移动的排名可能不同。建议在实际使用网络环境下运行。

程序不会自动上传测速结果，也不需要 GitHub Token。