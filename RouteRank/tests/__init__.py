"""Offline tests; keep the historical root unittest command."""
import sys
from pathlib import Path
_test=Path(__file__).resolve().parent
sys.path[:0]=[str(_test.parent/'app'),str(_test)]
