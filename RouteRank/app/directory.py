"""Generate the public Markdown catalog from the exact files in a publication."""
from portal import places

BASE='https://raw.githubusercontent.com/2574886742swl-byte/cf-ip-converter/main/output/'
SECTIONS={
 '日常与备用':{'daily':'日常综合 · 最多 50 条，每地区最多 15 条','reserve':'备用 · 最多 50 条，排除 daily 和 mix 中的 IP'},
 '按使用需求':{'latency':'低延迟 · 复测响应时间较短','stable':'稳定 · 复测波动与历史成功率','speed':'短下载 · 正文吞吐量较高','port443':'只用 443 端口'},
 '按覆盖范围':{'asia':'亚洲精选 · 每地区最多 15 条','world':'全球均衡 · 每地区最多 5 条'},
 '综合榜与完整列表':{'mix':'混合推荐 · 前十加地区代表','top10':'综合前十 · 分散网段','top30':'综合前 30 · 按分数排序','latest':'本轮复测合格','all':'历史合格池 · 默认保留 14 天','quick':'初筛通过 · 尚未全部复测'},
 '按接入地区':dict(list(dict.fromkeys(places.values()))+[('OTHER','其他')])
}
def render(data):
    parts=['# 优选源目录','在 EdgeTunnel 的「自定义优选」中每行粘贴一个完整地址。下方可直接复制，或点击表格中的文件名查看纯文本。','## 常用组合','两行合用可扩充候选。只要日常线路就复制第一行。']
    keys=[k for k in ('daily','reserve') if k+'.txt' in data]
    if keys:
        parts.append('~~~text\n'+'\n'.join(BASE+k+'.txt' for k in keys)+'\n~~~')
    else: parts.append('本批暂无日常与备用源，可选下方综合榜。')
    parts.append('日常、备用、按使用需求和覆盖范围分类要求本轮复测全部成功。初筛列表只要求本轮初筛成功，不保证复测通过。地区榜和历史池可能包含之前批次，按最后合格时间衰减。地区为初筛接入机房，无法据此判断代理出口。不同榜单可能重叠。')
    for heading,items in SECTIONS.items():
        table=['| 分类 | 条数 | 直链 |','|---|---:|---|']
        for key,label in items.items():
            name=key+'.txt'
            if name in data:
                table.append(f'| {label} | {len(data[name].splitlines())} | [{name}]({BASE}{name}) |')
        if len(table)>2: parts.extend(['## '+heading,'\n'.join(table)])
    parts.append('空分类不发布。使用仓库内的新版发布脚本时，目录随列表更新。若仍使用旧版，请以 TXT 文件的实际内容为准。')
    return ('\n\n'.join(parts)+'\n').encode()
