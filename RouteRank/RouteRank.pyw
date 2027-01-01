try:
    from dashboard import start
    start()
except Exception as exc:
    import ctypes
    ctypes.windll.user32.MessageBoxW(0,str(exc),'RouteRank',16)
