# 优选源目录

在 EdgeTunnel 的「自定义优选」中每行粘贴一个完整地址。下方可直接复制，或点击表格中的文件名查看纯文本。

## 常用组合

两行合用可扩充候选。只要日常线路就复制第一行。

~~~text
https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/daily.txt
https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/reserve.txt
~~~

日常、备用、按使用需求和覆盖范围分类要求本轮复测全部成功。其他榜单允许部分复测失败。地区为初筛接入机房，无法据此判断代理出口。不同榜单可能重叠。

## 日常与备用

| 分类 | 条数 | 直链 |
|---|---:|---|
| 日常综合 · 最多 50 条，每地区最多 15 条 | 50 | [daily.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/daily.txt) |
| 备用 · 最多 50 条，排除 daily 和 mix 中的 IP | 50 | [reserve.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/reserve.txt) |

## 按使用需求

| 分类 | 条数 | 直链 |
|---|---:|---|
| 低延迟 · 复测响应时间较短 | 30 | [latency.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/latency.txt) |
| 稳定 · 复测波动与历史成功率 | 30 | [stable.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/stable.txt) |
| 短下载 · 正文吞吐量较高 | 30 | [speed.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/speed.txt) |
| 只用 443 端口 | 50 | [port443.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/port443.txt) |

## 按覆盖范围

| 分类 | 条数 | 直链 |
|---|---:|---|
| 亚洲精选 · 每地区最多 15 条 | 40 | [asia.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/asia.txt) |
| 全球均衡 · 每地区最多 5 条 | 43 | [world.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/world.txt) |

## 综合榜与完整列表

| 分类 | 条数 | 直链 |
|---|---:|---|
| 混合推荐 · 前十加地区代表 | 30 | [mix.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/mix.txt) |
| 综合前十 · 分散网段 | 10 | [top10.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/top10.txt) |
| 综合前 30 · 按分数排序 | 30 | [top30.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/top30.txt) |
| 本轮全部合格条目 | 1098 | [all.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/all.txt) |

## 按接入地区

| 分类 | 条数 | 直链 |
|---|---:|---|
| 香港 | 10 | [HK.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/HK.txt) |
| 台湾 | 4 | [TW.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/TW.txt) |
| 日本 | 10 | [JP.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/JP.txt) |
| 新加坡 | 10 | [SG.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/SG.txt) |
| 韩国 | 10 | [KR.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/KR.txt) |
| 美国 | 10 | [US.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/US.txt) |
| 英国 | 10 | [GB.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/GB.txt) |
| 德国 | 10 | [DE.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/DE.txt) |
| 澳大利亚 | 3 | [AU.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/AU.txt) |
| 荷兰 | 2 | [NL.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/NL.txt) |
| 法国 | 1 | [FR.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/FR.txt) |
| 阿曼 | 1 | [OM.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/OM.txt) |
| 印度 | 2 | [IN.txt](https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/IN.txt) |

空分类不发布。使用仓库内的新版发布脚本时，目录随列表更新。若仍使用旧版，请以 TXT 文件的实际内容为准。
