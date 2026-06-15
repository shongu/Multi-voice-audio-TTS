
# Python 3.12 compatibility patch for CoquiTTS
import sys
import warnings

# Suppress version warnings
warnings.filterwarnings("ignore", message=".*Python.*version.*")

# Monkey patch version checks
original_version_info = sys.version_info
sys.version_info = (3, 11, 0, "final", 0)

# Restore after import
def restore_version():
    sys.version_info = original_version_info

# Apply patch to common version checking modules
try:
    import packaging.version
    original_parse = packaging.version.parse
    
    def patched_parse(version):
        result = original_parse(version)
        # Force compatibility for problematic versions
        if hasattr(result, 'major') and result.major >= 0:
            return result
        return result
    
    packaging.version.parse = patched_parse
except ImportError:
    pass

try:
    import pkg_resources
    original_require = pkg_resources.require
    
    def patched_require(*args, **kwargs):
        try:
            return original_require(*args, **kwargs)
        except pkg_resources.VersionConflict:
            # Ignore version conflicts
            return []
    
    pkg_resources.require = patched_require
except ImportError:
    pass
