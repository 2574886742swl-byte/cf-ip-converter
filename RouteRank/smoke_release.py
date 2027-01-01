"""Compatibility entry point; implementation is in tests/smoke_release.py."""
import sys
from pathlib import Path
_source=Path(__file__).resolve().parent/'tests'/'smoke_release.py'
sys.path.insert(0,str(_source.parent))
if __name__=='__main__':
    import runpy
    runpy.run_path(str(_source),run_name='__main__')
else:
    from importlib.util import module_from_spec,spec_from_file_location
    _spec=spec_from_file_location(__name__,_source)
    _module=module_from_spec(_spec)
    sys.modules[__name__]=_module
    _spec.loader.exec_module(_module)
