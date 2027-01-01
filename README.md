# cf-ip-converter

Cloudflare IP format converter

[**订阅分类目录与直链**](output/README.md) · [RouteRank 源码与运行说明](RouteRank/README.md) · [下载仓库 ZIP](https://github.com/2574886742swl-byte/cf-ip-converter/archive/refs/heads/main.zip)

## Windows 控制台 3.0

解压仓库 ZIP，进入 RouteRank 文件夹，双击 **RouteRank.pyw** 即可在浏览器中管理本机任务。需要 Python 3.10+。详见[控制台说明](RouteRank/README.md)。

每日增量，满 7 天自动全量。按需要选择 [历史合格池](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/all.txt)、[本轮合格](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/latest.txt) 或 [初筛通过](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/quick.txt)。初筛通过不保证复测合格。

## EdgeTunnel 常用订阅

在「自定义优选」中每行填一个地址。日常和备用按 IP 去重，已有这两条就不用重复添加。

~~~text
https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/daily.txt
https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/reserve.txt
~~~

## 想换一组线路？

| 需求 | 入口 |
|---|---|
| 响应、稳定、短下载或只用 443 端口 | [按使用需求](output/README.md#按使用需求) |
| 亚洲精选、全球均衡 | [按覆盖范围](output/README.md#按覆盖范围) |
| 混合推荐、前十、前三十、全部合格 | [综合榜与完整列表](output/README.md#综合榜与完整列表) |
| 香港、日本、新加坡等 | [分地区直链](output/README.md#按接入地区) |

文件内容为每行一条 `IP:端口#备注`。只复制直链，勿将 GitHub 文件预览页面当作订阅地址。接入机房不代表代理出口，复测成功率不保证客户端连接成功。
