"""Site adapters, stored under their literal domain names."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

# A domain contains dots, so expose its package under a valid Python identifier.
_name = __name__ + ".justeat_it"
_spec = spec_from_file_location(_name, Path(__file__).parent / "justeat.it" / "__init__.py")
if _spec is None or _spec.loader is None:
    raise ImportError("Cannot load the justeat.it adapter")
justeat_it = module_from_spec(_spec)
sys.modules[_name] = justeat_it
_spec.loader.exec_module(justeat_it)
