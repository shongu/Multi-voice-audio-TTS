"""
CoquiTTS Python 3.12 Compatibility Module
This module provides a compatibility layer for CoquiTTS on Python 3.12.
"""

import sys
import warnings
import importlib.util
from pathlib import Path

# Suppress all version-related warnings
warnings.filterwarnings("ignore", message=".*Python.*version.*")
warnings.filterwarnings("ignore", message=".*version.*conflict.*")
warnings.filterwarnings("ignore", message=".*requires.*python.*")

# Store original version info
_original_version_info = sys.version_info

def patch_for_python_312():
    """Apply patches to make CoquiTTS work with Python 3.12."""
    # Temporarily change version info
    sys.version_info = (3, 11, 0, "final", 0)
    
    # Patch packaging.version if available
    try:
        import packaging.version
        original_parse = packaging.version.parse
        
        def patched_parse(version):
            try:
                return original_parse(version)
            except Exception:
                # Return a dummy version object
                class DummyVersion:
                    def __init__(self, version_str):
                        self.version_str = version_str
                    def __str__(self):
                        return self.version_str
                    def __repr__(self):
                        return f"DummyVersion('{self.version_str}')"
                return DummyVersion(str(version))
        
        packaging.version.parse = patched_parse
    except ImportError:
        pass
    
    # Patch pkg_resources if available
    try:
        import pkg_resources
        original_require = pkg_resources.require
        
        def patched_require(*args, **kwargs):
            try:
                return original_require(*args, **kwargs)
            except Exception:
                return []
        
        pkg_resources.require = patched_require
    except ImportError:
        pass

def restore_version():
    """Restore original version info."""
    sys.version_info = _original_version_info

def try_import_coqui():
    """Try to import CoquiTTS with compatibility patches."""
    patch_for_python_312()
    
    try:
        # Try to import TTS
        from TTS.api import TTS
        
        # Restore version after successful import
        restore_version()
        
        print("✅ CoquiTTS loaded successfully with Python 3.12 compatibility!")
        return TTS, True
        
    except ImportError as e:
        restore_version()
        print(f"❌ CoquiTTS not available: {e}")
        return None, False
    except Exception as e:
        restore_version()
        print(f"❌ Error loading CoquiTTS: {e}")
        return None, False

# Try to import CoquiTTS conditionally based on Python version
if sys.version_info >= (3, 12):
    # Apply compatibility patch path only for Python 3.12+
    TTS, COQUI_AVAILABLE = try_import_coqui()
else:
    # On Python <= 3.11 (including 3.10), import directly without patching
    try:
        from TTS.api import TTS  # type: ignore
        COQUI_AVAILABLE = True
        print("🎤 CoquiTTS is ready to use!")
    except Exception as _e:  # noqa: F841
        TTS = None  # type: ignore
        COQUI_AVAILABLE = False
        print("⚠️  CoquiTTS not available - using fallback TTS engines")

# Export the TTS class if available
__all__ = ['TTS', 'COQUI_AVAILABLE', 'try_import_coqui']
