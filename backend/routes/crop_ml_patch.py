import os
import sys

# Ensure fieldo_ml_package (the inner package directory) is discoverable when running from backend/
_pkg_root = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'fieldo_ml_package'))
if _pkg_root not in sys.path:
    sys.path.insert(0, _pkg_root)

from fieldo_ml_package.routes.crop_ml_patch import _aquacrop_yield_ml, ml_bp

__all__ = ["_aquacrop_yield_ml", "ml_bp"]
