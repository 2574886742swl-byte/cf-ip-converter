try:
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parent/'app'))
    from dashboard import start
    start()
except Exception as exc:
    import ctypes
    ctypes.windll.user32.MessageBoxW(0,str(exc),'RouteRank',16)
