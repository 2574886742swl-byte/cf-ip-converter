"""Synthetic-only ZIP fixture. No network requests or personal measurements."""
import zipfile
from portal import places
def make_zip(path):
    label=places["HKG"][1]
    rows=[f"1.0.0.{i}:443#RouteRank | {label} | HKG | 20ms | 100%" for i in range(1,13)]
    feeds={"all":rows,"mix":rows[:10],"top10":rows[:10],"top30":rows,"HK":rows[:10],"daily":rows[:10],"reserve":rows[10:],"port443":rows}
    with zipfile.ZipFile(path,"w") as z:
        for name,items in feeds.items(): z.writestr(name+".txt","\n".join(items)+"\n")
    return path
