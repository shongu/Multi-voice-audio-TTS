#!/usr/bin/env python3
"""
Direct CoquiTTS installation bypassing all version checks.
"""

import subprocess
import sys
import os
import tempfile
import zipfile
import urllib.request
from pathlib import Path

def download_file(url, filename):
    """Download a file from URL."""
    print(f"Downloading {filename}...")
    urllib.request.urlretrieve(url, filename)
    print(f"✅ Downloaded {filename}")

def install_coqui_direct():
    """Install CoquiTTS directly bypassing version checks."""
    print("🚀 Direct CoquiTTS installation for Python 3.12...")
    
    # Step 1: Install PyTorch
    print("\n📦 Installing PyTorch...")
    try:
        subprocess.run([
            sys.executable, "-m", "pip", "install", 
            "torch", "torchaudio", 
            "--index-url", "https://download.pytorch.org/whl/cpu"
        ], check=True)
        print("✅ PyTorch installed")
    except subprocess.CalledProcessError as e:
        print(f"❌ PyTorch installation failed: {e}")
        return False
    
    # Step 2: Install core dependencies
    print("\n📦 Installing core dependencies...")
    deps = [
        "numpy", "scipy", "librosa", "soundfile", "phonemizer", 
        "inflect", "unidecode", "matplotlib", "Pillow", "tensorboard",
        "pydub", "packaging", "psutil", "pyyaml", "tqdm", "colorama",
        "requests", "pydantic", "einops", "transformers", "accelerate",
        "datasets", "jiwer", "omegaconf", "hydra-core", "numba", "llvmlite"
    ]
    
    for dep in deps:
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", dep, "--no-deps"], 
                         check=True, capture_output=True)
            print(f"✅ {dep}")
        except subprocess.CalledProcessError:
            print(f"⚠️  {dep} (optional)")
    
    # Step 3: Try to install TTS with different methods
    print("\n📦 Installing TTS...")
    
    # Method 1: Try with --no-deps and --force-reinstall
    try:
        subprocess.run([
            sys.executable, "-m", "pip", "install", "TTS", 
            "--no-deps", "--force-reinstall", "--no-cache-dir"
        ], check=True, capture_output=True)
        print("✅ TTS installed with --no-deps")
        return True
    except subprocess.CalledProcessError:
        print("⚠️  Method 1 failed, trying method 2...")
    
    # Method 2: Try installing from GitHub
    try:
        subprocess.run([
            sys.executable, "-m", "pip", "install", 
            "git+https://github.com/coqui-ai/TTS.git", "--no-deps"
        ], check=True, capture_output=True)
        print("✅ TTS installed from GitHub")
        return True
    except subprocess.CalledProcessError:
        print("⚠️  Method 2 failed, trying method 3...")
    
    # Method 3: Try with specific version
    try:
        subprocess.run([
            sys.executable, "-m", "pip", "install", "TTS==0.22.0", "--no-deps"
        ], check=True, capture_output=True)
        print("✅ TTS 0.22.0 installed")
        return True
    except subprocess.CalledProcessError:
        print("⚠️  Method 3 failed, trying method 4...")
    
    # Method 4: Manual wheel installation
    print("Trying manual wheel installation...")
    try:
        # Download and install wheel directly
        wheel_url = "https://files.pythonhosted.org/packages/source/T/TTS/TTS-0.22.0.tar.gz"
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            wheel_file = temp_path / "TTS-0.22.0.tar.gz"
            
            # Download wheel
            urllib.request.urlretrieve(wheel_url, wheel_file)
            
            # Extract and install
            subprocess.run([
                sys.executable, "-m", "pip", "install", str(wheel_file), "--no-deps"
            ], check=True, capture_output=True)
            print("✅ TTS installed from wheel")
            return True
    except Exception as e:
        print(f"❌ All installation methods failed: {e}")
        return False

def test_coqui():
    """Test CoquiTTS installation."""
    print("\n🧪 Testing CoquiTTS...")
    try:
        # Apply compatibility patches
        import sys
        original_version = sys.version_info
        sys.version_info = (3, 11, 0, "final", 0)
        
        from TTS.api import TTS
        print("✅ CoquiTTS imported successfully!")
        
        # Restore version
        sys.version_info = original_version
        
        # List models
        try:
            models = TTS.list_models()
            print(f"📋 Found {len(models)} models")
            for i, model in enumerate(models[:5]):
                print(f"  {i+1}. {model}")
        except Exception as e:
            print(f"⚠️  Could not list models: {e}")
        
        return True
    except ImportError as e:
        print(f"❌ Import failed: {e}")
        return False
    except Exception as e:
        print(f"❌ Test failed: {e}")
        return False

if __name__ == "__main__":
    print("🎤 Direct CoquiTTS Installation")
    print("=" * 40)
    
    if install_coqui_direct():
        print("\n🎉 Installation completed!")
        if test_coqui():
            print("✅ CoquiTTS is working!")
        else:
            print("⚠️  Installation completed but testing failed")
    else:
        print("\n❌ Installation failed")
        print("You can still use Edge-TTS and system voices")
