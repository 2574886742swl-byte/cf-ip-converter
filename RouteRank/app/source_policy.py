"""An exact reviewed URL may be enabled. Novel links start in the review queue."""
import hashlib
import ipaddress
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
# Installed sources live under app/; standalone run copies remain flat.
if ROOT.name == 'app' and (ROOT.parent/'RouteRank.pyw').is_file():
    ROOT = ROOT.parent


def load_manifest():
    rows = json.loads((ROOT / "source-catalog-reviewed.json").read_text(encoding="utf-8-sig"))
    manifest = {row["url"]: row for row in rows}
    if len(manifest) != len(rows):
        raise ValueError("来源审核目录含重复 URL，请检查 source-catalog-reviewed.json")
    return manifest


def public_https_url(url):
    """Local syntax/range validation; no lookups or connection probes."""
    if not isinstance(url, str) or len(url) > 4096 or "\\" in url or any(c.isspace() or ord(c)<32 for c in url):
        return False
    try:
        p = urlsplit(url)
        host = (p.hostname or "").lower().rstrip(".")
        if p.scheme != "https" or not host or p.username is not None or p.password is not None or p.fragment:
            return False
        if p.port is not None and not 1 <= p.port <= 65535: return False
        try:
            a = ipaddress.ip_address(host)
        except ValueError:
            labels=host.split(".")
            return len(labels)>1 and labels[-1] not in ("local","localhost","internal","lan") and not all(c in "0123456789." for c in host) and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",f) for f in labels)
        return a.is_global and not a.is_multicast
    except (TypeError, ValueError):
        return False


def category(url, manifest):
    if not public_https_url(url):
        return "invalid", "不是可登记的公网 HTTPS 来源地址"
    if url in manifest:
        row = manifest[url]
        return row["category"], row["reason"]
    x=url.lower()
    for pattern,kind in ((r"/domain/|/vps789/|optidomain","domain"),(r"/warp/|warp-masque","warp"),(r"ipv6|cfv6","ipv6"),(r"entryip|proxyip|countrymerge","endpoint"),(r"residential","residential"),(r"random-region|090227[.]pages[.]dev/bestcf","random")):
        if re.search(pattern,x): return kind,"用途单列；未经过本地审核"
    return "review","新链接或无法证明属于普通 IPv4 优选；默认不采集"


def apply_policy(urls, registry, manifest=None):
    manifest = load_manifest() if manifest is None else manifest
    # Fail before mutating the registry rather than leave a duplicate
    # unscreened or silently pick one of two conflicting switches.
    known = {s["url"]:s for s in registry}
    ids = {s["id"] for s in registry}
    if len(known) != len(registry) or len(ids) != len(registry):
        raise ValueError("来源配置含重复 URL 或 id；请保留一条明确配置")
    report=[]
    for url in sorted(set(urls)|set(known)|set(manifest)):
        kind,reason=category(url,manifest)
        s=known.get(url)
        if s is None:
            m=manifest.get(url,{})
            ident="auto-"+hashlib.sha256(url.encode()).hexdigest()[:16]
            if ident in ids:
                raise ValueError("自动来源 id 与现有配置冲突；请检查配置")
            ids.add(ident)
            s=dict(id=ident,name=url,url=url,group=m.get("group") or "discovered",enabled=m.get("enabled") is True,default_port=443)
            for field in ("region","isp"):
                if m.get(field): s[field]=m[field]
            registry.append(s)
        allowed=kind=="ipv4" or (kind=="review" and s.get("approved_ipv4") is True)
        # A malformed string "false" must never enable a source.
        s["enabled"]=s.get("enabled") is True and allowed
        s["category"]=kind
        s["classification_reason"]=reason
        report.append(dict(id=s["id"],url=url,category=kind,enabled=s["enabled"],status="enabled" if s["enabled"] else "review" if kind=="review" else "disabled",reason=reason))
    return report
