# Cloudflare IPv4 来源清单

本文件对应 `sources.json`。来源目录以 [BestCF.pages.dev 当前 BestIP 页面](https://bestcf.pages.dev/) 为主，并补充同一项目 GitHub README 仍列出的旧版/额外源。页面与 README 不完全同步，因此对旧 README 中明显陈旧、格式错误或暂时无法读取的源单独标注并暂停。

## 当前登记情况

- 登记来源：81 条
- 默认启用：58 条
- 暂停/独立用途：23 条
- 默认覆盖：全球列表、地区列表、三网/运营商来源、聚合列表、家宽候选及独立补充 IPv4 源。
- 相同 IPv4:端口在采集结果中合并，但会保留所有来源 ID 和来源标签。

**重要：** 来源页面上的地区、运营商和更新频率是上游提供的标签，不等于独立核验的 IP 地理位置，也不能替代在电信/联通/移动实际线路上测速。

## 核心高频来源（9 条）

| 来源 | 地区/线路标签 | 标注更新频率 | 地址 |
|---|---|---|---|
| WeTest 三网 IPv4（每半小时） | ALL / MIXED | 30m | [打开](https://bestcf.pages.dev/wetest/ipv4.txt) |
| UOUIN 三网带测速（每半小时） | ALL / MIXED | 30m | [打开](https://bestcf.pages.dev/uouin/all.txt) |
| Mia IPv4（每半小时） | ALL / ALL | 30m | [打开](https://bestcf.pages.dev/xinyitang3/ipv4.txt) |
| LZJ 全量（早中晚，含 IPv6；本项目提取 IPv4） | ALL / ALL | 3x_daily | [打开](https://bestcf.pages.dev/lzj/all.txt) |
| CFYes IPv4（三网，每半小时） | ALL / MIXED | 30m | [打开](https://bestcf.pages.dev/cfyes/ipv4.txt) |
| vvHan IPv4（三网，每半小时） | ALL / MIXED | 30m | [打开](https://bestcf.pages.dev/vvhan/ipv4.txt) |
| ZhiXuan IPv4（每小时） | ALL / ALL | 1h | [打开](https://bestcf.pages.dev/zhixuanwang/ipv4-onlyip.txt) |
| MingYu IPv4（每小时） | ALL / ALL | 1h | [打开](https://raw.githubusercontent.com/ymyuuu/IPDB/refs/heads/main/BestCF/bestcfv4.txt) |
| Yuanxiawan cfipv4db（每半小时） | ALL / ALL | 30m | [打开](https://raw.githubusercontent.com/yuanxiawan/cfipv4db/refs/heads/main/cfip.txt) |

## 地区分类来源（22 条）

| 来源 | 地区/线路标签 | 标注更新频率 | 地址 |
|---|---|---|---|
| Burylove 亚洲列表（每6小时） | ASIA / ALL | 6h | [打开](https://raw.githubusercontent.com/burylove-baby/cf-ips/refs/heads/main/asia.txt) |
| 天诚1 多地区全量 | ALL / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng/all.txt) |
| 天诚1 多地区迷你版 | ALL / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng/mini.txt) |
| 天诚1 香港 HK | HK / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng/hk.txt) |
| 天诚1 新加坡 SG | SG / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng/sg.txt) |
| 天诚1 日本 JP | JP / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng/jp.txt) |
| 天诚1 韩国 KR | KR / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng/kr.txt) |
| 天诚1 美国 US | US / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng/us.txt) |
| 天诚1 台湾 TW | TW / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng/tw.txt) |
| 天诚2 多地区全量 | ALL / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/all.txt) |
| 天诚2 多地区迷你版 | ALL / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/mini.txt) |
| 天诚2 香港 HK | HK / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/hk.txt) |
| 天诚2 德国 DE | DE / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/de.txt) |
| 天诚2 日本 JP | JP / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/jp.txt) |
| 天诚2 韩国 KR | KR / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/kr.txt) |
| 天诚2 新加坡 SG | SG / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/sg.txt) |
| 天诚2 美国 US | US / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/us.txt) |
| 天诚2 台湾 TW | TW / ALL | 3x_daily | [打开](https://bestcf.pages.dev/tiancheng2/tw.txt) |
| Gslege 带测速列表 | ALL / ALL | 3x_daily | [打开](https://bestcf.pages.dev/gslege/Cfxyz.txt) |
| Gslege 新加坡 SG | SG / ALL | 3x_daily | [打开](https://bestcf.pages.dev/gslege/SG.txt) |
| Gslege 德国 DE | DE / ALL | 3x_daily | [打开](https://bestcf.pages.dev/gslege/DE.txt) |
| Gslege 美国 US | US / ALL | 3x_daily | [打开](https://bestcf.pages.dev/gslege/US.txt) |

## 运营商专用来源（6 条）

| 来源 | 地区/线路标签 | 标注更新频率 | 地址 |
|---|---|---|---|
| 天诚4 / WeTest Cloudflare v4（每2小时） | ALL / MIXED | 2h | [打开](https://raw.githubusercontent.com/gshtwy/CF-DNS-Clone/refs/heads/main/wetest-cloudflare-v4.txt) |
| MJZ 联通（每45分钟） | ALL / CU | 45m | [打开](https://cf.junzhen.qzz.io/best_ips.txt) |
| MJZ 电信（每45分钟） | ALL / CT | 45m | [打开](https://cf.junzhen.qzz.io/best_ips_bj.txt) |
| SS 移动（下午更新） | ALL / CMCC | daily | [打开](https://raw.githubusercontent.com/svip-s/cloudflare_ip/refs/heads/main/best_ips.txt) |
| LZ 电信（每2小时） | ALL / CT | 2h | [打开](https://raw.githubusercontent.com/love-ztm/cfip/refs/heads/main/best_ips.txt) |
| LZ 联通（每2小时） | ALL / CU | 2h | [打开](https://raw.githubusercontent.com/love-ztm/cfip/refs/heads/main/ubest_ips.txt) |

## 聚合与预扫描来源（2 条）

| 来源 | 地区/线路标签 | 标注更新频率 | 地址 |
|---|---|---|---|
| LancelotRar 已扫描 TOP400（每3小时聚合） | ALL / ALL | 3h | [打开](https://raw.githubusercontent.com/LancelotRar/best-cf-ips/refs/heads/main/best-cf-ip-scanned-top400.txt) |
| Joname IPv4 聚合（每4小时） | ALL / ALL | 4h | [打开](https://raw.githubusercontent.com/joname1/BestCFip/refs/heads/main/ipv4.txt) |

## 独立补充来源（17 条）

| 来源 | 地区/线路标签 | 标注更新频率 | 地址 |
|---|---|---|---|
| Yuanxiawan ipscan-pages | ALL / ALL | 30m | [打开](https://raw.githubusercontent.com/yuanxiawan/ipscan-pages/refs/heads/main/output/ips.txt) |
| CMliu 全量（每半小时） | ALL / ALL | 30m | [打开](https://bestcf.pages.dev/cmliu/all.txt) |
| CM 3 addresses API（每日） | ALL / ALL | daily | [打开](https://raw.githubusercontent.com/cmliu/WorkerVless2sub/refs/heads/main/addressesapi.txt) |
| NiREvil IPv4（三网，每日下午） | ALL / MIXED | daily | [打开](https://bestcf.pages.dev/nirevil/ipv4.txt) |
| CF IP Screener（早晚更新） | ALL / ALL | 2x_daily | [打开](https://raw.githubusercontent.com/200111226011qw-debug/cf-ip-screener/refs/heads/main/result/clean-ips.txt) |
| Fnxa IPv4（每3小时） | ALL / ALL | 3h | [打开](https://raw.githubusercontent.com/fnxa0524/best-cf/refs/heads/main/best-cf-ipv4.txt) |
| Cdngogo（每小时） | ALL / ALL | 1h | [打开](https://raw.githubusercontent.com/cdngogo/CFIP/refs/heads/main/best_ips.txt) |
| Bigshark（每12小时） | ALL / ALL | 12h | [打开](https://raw.githubusercontent.com/bigshark1024/cfip/refs/heads/main/best_ips.txt) |
| Romaluo（每12小时） | ALL / ALL | 12h | [打开](https://raw.githubusercontent.com/Romaluo/cf-ip/refs/heads/main/IP.txt) |
| Xianyuyimu（每12小时） | ALL / ALL | 12h | [打开](https://raw.githubusercontent.com/xianyuyimu/cfip/refs/heads/main/results/ip.txt) |
| Ahang每日更新 | ALL / ALL | daily | [打开](https://raw.githubusercontent.com/ahang39/router/refs/heads/main/all.txt) |
| Einsitang 快速单IP（每小时） | ALL / ALL | 1h | [打开](https://raw.githubusercontent.com/einsitang/my-fast-cf-ip/refs/heads/master/fastips.txt) |
| Hubbylei 单IP（每小时） | ALL / ALL | 1h | [打开](https://raw.githubusercontent.com/hubbylei/bestcf/refs/heads/main/bestcf.txt) |
| JieChaoCC（每2小时） | ALL / ALL | 2h | [打开](https://raw.githubusercontent.com/JieChaoCC/cf-ip-auto/refs/heads/main/data/ipapi.txt) |
| IPDB BestCF API（项目文档标注约每小时） | ALL / ALL | 1h | [打开](https://ipdb.api.030101.xyz/?type=bestcf&country=true) |
| CM ip.164746 备用 API | ALL / ALL | unknown | [打开](https://addressesapi.090227.xyz/ip.164746.xyz) |
| IRCF IPv4（BestCF README 标注每4小时） | ALL / ALL | 4h | [打开](https://bestcf.tools12345.com/ircf/ipv4.txt) |

## 家宽/小众候选来源（2 条）

| 来源 | 地区/线路标签 | 标注更新频率 | 地址 |
|---|---|---|---|
| PAzzxb 已验证家宽入口（多地区） | MIXED / ALL | unknown | [打开](https://raw.githubusercontent.com/PAzzxb/cf-residential-ips/refs/heads/main/%E5%AE%B6%E5%AE%BD%E5%85%A5%E5%8F%A3_%E5%B7%B2%E9%AA%8C%E8%AF%8121.txt) |
| Wshdliu 美国家宽候选（每4小时） | US / ALL | 4h | [打开](https://raw.githubusercontent.com/wshdliu/cf-us-residential-edgetunnel/refs/heads/main/output/add.txt) |

## 暂停或单独管理的来源（23 条）

- **CM CloudFlareYes 备用 API** — BestCF lists this fallback API, but the latest live collector audit returned HTTP 500. Retain for later retry; disabled from routine collection until it responds successfully. [链接](https://addressesapi.090227.xyz/CloudFlareYes)
- **天诚5 AutoSubFBot（格式待验证）** — BestCF lists this as a source, but the payload was not readable during this audit; enable only after confirming plain-text IPv4:port format. [链接](https://api.soso.sryze.cc/AutoSubFBot.txt)
- **Meishero 电信（待恢复验证）** — BestCF lists this feed, but GitHub Contents API returned 404 during the Jan 1 2027 check; retry later. [链接](https://raw.githubusercontent.com/meishero/cf-bestip/refs/heads/main/best_ip_dianxin.txt)
- **Meishero 移动（待恢复验证）** — BestCF lists this feed, but GitHub Contents API returned 404 during the Jan 1 2027 check; retry later. [链接](https://raw.githubusercontent.com/meishero/cf-bestip/refs/heads/main/best_ip_yidong.txt)
- **CM 随机 API 三网（临时探索）** — BestCF explicitly labels this random rather than real-time optimized; keep outside routine ranking. [链接](https://090227.pages.dev/bestcf?isp=all&ips=20)
- **CM 随机 API 电信（临时探索）** — Random selection; optional discovery only. [链接](https://090227.pages.dev/bestcf?isp=ct&ips=50)
- **CM 随机 API 联通（临时探索）** — Random selection; optional discovery only. [链接](https://090227.pages.dev/bestcf?isp=cu&ips=50)
- **CM 随机 API 移动（临时探索）** — Random selection; optional discovery only. [链接](https://090227.pages.dev/bestcf?isp=cmcc&ips=50)
- **WARP 通用段随机迷你列表（独立用途）** — WARP/MASQUE address set is not mixed into the standard Cloudflare edge IPv4 ranking. [链接](https://bestcf.pages.dev/WARP/WARP-MINI.txt)
- **WARP MASQUE IPv4 443（独立用途）** — Separate WARP address pool; not enabled in the standard CF edge test. [链接](https://bestcf.pages.dev/WARP/WARP-MASQUE-IPs-443.txt)
- **WARP MASQUE IPv4 8443（独立用途）** — Separate WARP address pool; not enabled in the standard CF edge test. [链接](https://bestcf.pages.dev/WARP/WARP-MASQUE-IPs-8443.txt)
- **LuoLi 全量（旧 README 补充源）** — The fetched list header showed 10-15 02:33 on Jan 1 2027; paused until the feed timestamp is confirmed fresh. [链接](https://bestcf.tools12345.com/luoli/all.txt)
- **S5公益全量（旧 README 补充源）** — Fetched list header showed 12-09 20:07 on Jan 1 2027; paused because the snapshot appears stale. [链接](https://bestcf.tools12345.com/s5gy/all.txt)
- **S5公益迷你版（旧 README 补充源）** — Fetched list header showed 12-09 20:07 on Jan 1 2027; paused because the snapshot appears stale. [链接](https://bestcf.tools12345.com/s5gy/mini.txt)
- **S5公益香港 HK（旧 README 补充源）** — Fetched list header showed 12-09 20:07 on Jan 1 2027; paused because the snapshot appears stale. [链接](https://bestcf.tools12345.com/s5gy/hk.txt)
- **S5公益新加坡 SG（旧 README 补充源）** — Fetched list header showed 12-09 20:07 on Jan 1 2027; paused because the snapshot appears stale. [链接](https://bestcf.tools12345.com/s5gy/sg.txt)
- **S5公益日本 JP（旧 README 补充源）** — Fetched list header showed 12-09 20:07 on Jan 1 2027; paused because the snapshot appears stale. [链接](https://bestcf.tools12345.com/s5gy/jp.txt)
- **S5公益美国 US（旧 README 补充源）** — Fetched list header showed 12-09 20:07 on Jan 1 2027; paused because the snapshot appears stale. [链接](https://bestcf.tools12345.com/s5gy/us.txt)
- **CMliu2 全量（旧 README 补充源）** — The current response is an HTML error/document body rather than a valid IP:port feed. [链接](https://bestcf.tools12345.com/cmliu2/all.txt)
- **Lajiao 全量（旧 README 补充源）** — Fetched list header showed 09-13 12:03 on Jan 1 2027; paused because the snapshot appears stale. [链接](https://bestcf.tools12345.com/lajiao/all.txt)
- **MoistR 全量（旧 README 补充源）** — Fetched list header showed 08-18 00:34 on Jan 1 2027; paused because the snapshot appears stale. [链接](https://bestcf.tools12345.com/moistr/all.txt)
- **Senflare 单IP列表（旧 README 补充源）** — BestCF GitHub README lists this feed, but the current raw endpoint could not be fetched during this check. [链接](https://raw.githubusercontent.com/Senflare/Senflare-IP/refs/heads/main/IPlist-Pro.txt)
- **Senflare 带备注列表（旧 README 补充源）** — BestCF GitHub README lists this feed, but the current raw endpoint could not be fetched during this check. [链接](https://raw.githubusercontent.com/Senflare/Senflare-IP/refs/heads/main/Senflare-Pro.txt)

## 分类原则

- **默认启用：** 能解析为 IPv4 或 IPv4:端口的常规优选候选列表。全量版、迷你版、地区版可以同时保留；采集阶段去重，不会因重复而增加测速次数。
- **随机 API：** BestCF 明确标为随机而非实时优选，默认停用；需要探索时可临时启用。
- **WARP/MASQUE：** 属于独立地址池，默认不混入普通 Cloudflare Edge IPv4 排名。
- **待验证/陈旧/临时故障：** 内容格式无法确认、时间戳明显过旧、链接当前不可访问或 API 暂时返回服务错误时保留登记但不参与默认采集，后续可重试。
- **IPv6：** 当前采集和测速器是 IPv4 工作流。IPv6 应另建候选文件及具备 IPv6 网络的独立测试流程，不应混入 IPv4 排名。

BestCF 页面还列出了部分域名优选、在线面板和扫描工具；它们不是可直接解析的 IPv4:端口文本来源，因此没有作为普通 IP 源加入默认采集器。
