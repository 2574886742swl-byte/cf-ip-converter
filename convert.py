
import re
import ipaddress
import urllib.request
from pathlib import Path

SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "200111226011qw-debug/cf-ip-screener/"
    "refs/heads/main/result/clean-ips.txt"
)

OUTPUT_FILE = Path("clean-ips-compatible.txt")

def main():
    request = urllib.request.Request(
        SOURCE_URL,
        headers={"User-Agent": "CF-IP-Converter"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read().decode("utf-8-sig")

    results = []
    seen = set()

    for line in content.splitlines():
        match = re.match(
            r"^\s*(\d{1,3}(?:\.\d{1,3}){3}):(\d+)",
            line
        )

        if not match:
            continue

        ip, port = match.groups()

        try:
            ipaddress.IPv4Address(ip)
            port = int(port)
            if not 1 <= port <= 65535:
                continue
        except ValueError:
            continue

        entry = f"{ip}:{port}#CF筛选"

        if entry not in seen:
            results.append(entry)
            seen.add(entry)

    if not results:
        raise RuntimeError("没有提取到有效 IP，停止更新。")

    OUTPUT_FILE.write_text(
        "\n".join(results) + "\n",
        encoding="utf-8"
    )

    print(f"转换成功：{len(results)} 个 IP")
    print(f"输出文件：{OUTPUT_FILE}")

if __name__ == "__main__":
    main()
