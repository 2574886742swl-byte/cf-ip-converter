# Windows 大陆网络测速器

要求：Windows 10/11、Python 3.11 或更高版本。仅使用 Python 标准库，不需要 pip 安装第三方包。

## 快速使用

1. 将仓库项目下载到 Windows 电脑并解压。
2. 先准备候选 IP 数据：把 `data/collected-ips.json` 放在项目的 data 目录。该文件由 GitHub Actions 的采集流程生成；也可以用同目录的 `collected-ips.txt` 作为输入。
3. 双击 `run-tester.bat`。
4. 等待测速结束，结果会写入 `data/speed-results.json` 和 `data/top10.txt`。

如果当前没有 `data/collected-ips.json`，可先在 GitHub Actions 运行采集工作流，或将已有的 IP:端口列表保存为 `data/collected-ips.txt`。

## 配置

编辑 `tester-config.json`：
- `rounds`: 每个 IP 测试轮数，默认 3。
- `workers`: 并发数，默认 30。电脑或网络负载较高时可调低。
- `timeout_seconds`: 单次连接超时，默认 6 秒。
- `tls_host`: TLS SNI 和 HTTP Host，默认 `speed.cloudflare.com`。
- `download_bytes`: 每轮下载量，默认 500000 字节。

## 测试和评分

每轮尝试 TCP 连接、TLS 握手和 Cloudflare 下载测试。评分权重：连接成功率 35%、延迟 25%、稳定性（延迟波动）25%、下载速度 15%。失败的探测会保留错误原因，不会被当作零延迟成功。

结果只代表运行测速的电脑、当前运营商和当前网络路由；电信、联通、移动的排名可能不同。建议在目标实际使用的网络环境运行，且首次可将并发调低到 10–20。

此程序不会自动上传任何测速结果，也不需要 GitHub Token。
