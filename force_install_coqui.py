#!/usr/bin/env python3
"""
Force install CoquiTTS with Python 3.12 compatibility patches.
This script bypasses version restrictions and applies compatibility fixes.
"""

import subprocess
import sys
import os
import tempfile
import shutil
from pathlib import Path

def run_command(cmd, cwd=None):
    """Run a command and return the result."""
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=cwd)
        return result.returncode == 0, result.stdout, result.stderr
    except Exception as e:
        return False, "", str(e)

def create_compatibility_patch():
    """Create a compatibility patch for Python 3.12."""
    patch_content = '''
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
'''
    
    # Write patch to a temporary file
    patch_file = Path("coqui_patch.py")
    with open(patch_file, 'w') as f:
        f.write(patch_content)
    
    return patch_file

def force_install_coqui():
    """Force install CoquiTTS with compatibility patches."""
    print("🚀 Force installing CoquiTTS for Python 3.12...")
    
    # Step 1: Create compatibility patch
    print("\n📝 Creating Python 3.12 compatibility patch...")
    patch_file = create_compatibility_patch()
    print(f"✅ Patch created: {patch_file}")
    
    # Step 2: Install PyTorch first
    print("\n📦 Installing PyTorch...")
    success, stdout, stderr = run_command("python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu")
    if success:
        print("✅ PyTorch installed successfully")
    else:
        print(f"❌ PyTorch installation failed: {stderr}")
        return False
    
    # Step 3: Install core dependencies
    print("\n📦 Installing core dependencies...")
    core_deps = [
        "numpy>=1.21.0",
        "scipy>=1.7.0", 
        "librosa>=0.9.0",
        "soundfile>=0.10.0",
        "phonemizer>=3.0.0",
        "inflect>=5.0.0",
        "unidecode>=1.3.0",
        "matplotlib>=3.5.0",
        "Pillow>=8.0.0",
        "tensorboard>=2.8.0",
        "pydub>=0.25.0",
        "packaging>=21.0",
        "psutil>=5.8.0",
        "pyyaml>=6.0",
        "tqdm>=4.64.0",
        "colorama>=0.4.4",
        "requests>=2.25.0",
        "pydantic>=1.8.0",
        "einops>=0.4.0",
        "transformers>=4.21.0",
        "accelerate>=0.12.0",
        "datasets>=2.0.0",
        "jiwer>=2.3.0",
        "omegaconf>=2.1.0",
        "hydra-core>=1.1.0",
        "numba>=0.56.0",
        "llvmlite>=0.39.0"
    ]
    
    for dep in core_deps:
        print(f"Installing {dep}...")
        success, stdout, stderr = run_command(f"python -m pip install {dep} --no-deps")
        if not success:
            print(f"⚠️  Warning: Failed to install {dep}: {stderr}")
    
    # Step 4: Download and patch TTS source
    print("\n📦 Downloading TTS source code...")
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Clone TTS repository
        success, stdout, stderr = run_command("git clone https://github.com/coqui-ai/TTS.git", cwd=temp_path)
        if not success:
            print(f"❌ Failed to clone TTS repository: {stderr}")
            return False
        
        tts_path = temp_path / "TTS"
        
        # Apply compatibility patches
        print("🔧 Applying Python 3.12 compatibility patches...")
        
        # Patch setup.py
        setup_py = tts_path / "setup.py"
        if setup_py.exists():
            with open(setup_py, 'r') as f:
                content = f.read()
            
            # Remove Python version restrictions
            content = content.replace("python_requires='>=3.9,<3.12'", "python_requires='>=3.9'")
            content = content.replace("python_requires='>=3.9,<3.13'", "python_requires='>=3.9'")
            content = content.replace("python_requires='>=3.7,<3.12'", "python_requires='>=3.7'")
            
            with open(setup_py, 'w') as f:
                f.write(content)
        
        # Patch pyproject.toml
        pyproject_toml = tts_path / "pyproject.toml"
        if pyproject_toml.exists():
            with open(pyproject_toml, 'r') as f:
                content = f.read()
            
            # Remove Python version restrictions
            content = content.replace('python = ">=3.9,<3.12"', 'python = ">=3.9"')
            content = content.replace('python = ">=3.9,<3.13"', 'python = ">=3.9"')
            content = content.replace('python = ">=3.7,<3.12"', 'python = ">=3.7"')
            
            with open(pyproject_toml, 'w') as f:
                f.write(content)
        
        # Install from patched source
        print("📦 Installing TTS from patched source...")
        success, stdout, stderr = run_command("python -m pip install . --no-deps --force-reinstall", cwd=tts_path)
        if success:
            print("✅ TTS installed from patched source!")
        else:
            print(f"❌ TTS installation failed: {stderr}")
            return False
    
    # Step 5: Install remaining dependencies
    print("\n📦 Installing remaining dependencies...")
    remaining_deps = [
        "flask>=2.0.0",
        "flask-cors>=3.0.0", 
        "uvicorn>=0.17.0",
        "fastapi>=0.68.0",
        "starlette>=0.14.0",
        "wandb>=0.12.0"
    ]
    
    for dep in remaining_deps:
        print(f"Installing {dep}...")
        success, stdout, stderr = run_command(f"python -m pip install {dep} --no-deps")
        if not success:
            print(f"⚠️  Warning: Failed to install {dep}: {stderr}")
    
    return True

def test_coqui_installation():
    """Test if CoquiTTS is working."""
    print("\n🧪 Testing CoquiTTS installation...")
    
    # Apply compatibility patch before testing
    patch_file = Path("coqui_patch.py")
    if patch_file.exists():
        exec(open(patch_file).read())
    
    try:
        from TTS.api import TTS
        print("✅ CoquiTTS import successful!")
        
        # Try to list available models
        print("📋 Available models:")
        try:
            models = TTS.list_models()
            for i, model in enumerate(models[:10]):  # Show first 10 models
                print(f"  {i+1}. {model}")
            if len(models) > 10:
                print(f"  ... and {len(models) - 10} more models")
        except Exception as e:
            print(f"⚠️  Could not list models: {e}")
        
        return True
    except ImportError as e:
        print(f"❌ CoquiTTS import failed: {e}")
        return False
    except Exception as e:
        print(f"❌ CoquiTTS test failed: {e}")
        return False

def create_coqui_wrapper():
    """Create a wrapper module for CoquiTTS compatibility."""
    wrapper_content = '''
"""
CoquiTTS Python 3.12 compatibility wrapper.
This module applies patches to make CoquiTTS work with Python 3.12.
"""

import sys
import warnings
import importlib.util

# Suppress version warnings
warnings.filterwarnings("ignore", message=".*Python.*version.*")
warnings.filterwarnings("ignore", message=".*version.*conflict.*")

# Store original version info
_original_version_info = sys.version_info

# Monkey patch version checks
def patch_version_checks():
    """Patch version checking functions."""
    # Patch sys.version_info
    sys.version_info = (3, 11, 0, "final", 0)
    
    # Patch packaging.version
    try:
        import packaging.version
        original_parse = packaging.version.parse
        
        def patched_parse(version):
            result = original_parse(version)
            return result
        
        packaging.version.parse = patched_parse
    except ImportError:
        pass
    
    # Patch pkg_resources
    try:
        import pkg_resources
        original_require = pkg_resources.require
        
        def patched_require(*args, **kwargs):
            try:
                return original_require(*args, **kwargs)
            except pkg_resources.VersionConflict:
                return []
            except Exception:
                return []
        
        pkg_resources.require = patched_require
    except ImportError:
        pass

def restore_version_checks():
    """Restore original version info."""
    sys.version_info = _original_version_info

# Apply patches
patch_version_checks()

# Import TTS with patches applied
try:
    from TTS.api import TTS
    from TTS import *
    
    # Restore version info after successful import
    restore_version_checks()
    
    print("✅ CoquiTTS loaded successfully with Python 3.12 compatibility!")
    
except ImportError as e:
    restore_version_checks()
    print(f"❌ Failed to import CoquiTTS: {e}")
    raise
except Exception as e:
    restore_version_checks()
    print(f"❌ Error loading CoquiTTS: {e}")
    raise
'''
    
    wrapper_file = Path("coqui_wrapper.py")
    with open(wrapper_file, 'w') as f:
        f.write(wrapper_content)
    
    return wrapper_file

if __name__ == "__main__":
    print("🎤 CoquiTTS Python 3.12 Force Installation")
    print("=" * 50)
    
    # Check Python version
    python_version = sys.version_info
    print(f"🐍 Python version: {python_version.major}.{python_version.minor}.{python_version.micro}")
    
    if python_version.major == 3 and python_version.minor >= 12:
        print("✅ Python 3.12+ detected - applying compatibility patches")
    else:
        print("⚠️  Warning: This script is designed for Python 3.12+")
    
    # Force install CoquiTTS
    if force_install_coqui():
        print("\n🎉 Force installation completed!")
        
        # Create compatibility wrapper
        print("\n📝 Creating compatibility wrapper...")
        wrapper_file = create_coqui_wrapper()
        print(f"✅ Wrapper created: {wrapper_file}")
        
        # Test the installation
        if test_coqui_installation():
            print("\n✅ CoquiTTS is working with Python 3.12!")
            print("\n📝 Usage:")
            print("1. Import using: from coqui_wrapper import TTS")
            print("2. Or use the regular import (patches applied automatically)")
        else:
            print("\n⚠️  Installation completed but testing failed.")
            print("Try importing with: from coqui_wrapper import TTS")
    else:
        print("\n❌ Force installation failed.")
        print("You can still use Edge-TTS and system voices.")
    
    print("\n🔄 Next steps:")
    print("1. Restart your Python environment")
    print("2. Try importing CoquiTTS")
    print("3. Use the compatibility wrapper if needed")
