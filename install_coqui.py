#!/usr/bin/env python3
"""
Script to install CoquiTTS with Python 3.12 compatibility.
"""

import subprocess
import sys
import os

def run_command(cmd):
    """Run a command and return the result."""
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return result.returncode == 0, result.stdout, result.stderr
    except Exception as e:
        return False, "", str(e)

def install_coqui_tts():
    """Install CoquiTTS with Python 3.12 compatibility."""
    print("🚀 Installing CoquiTTS with Python 3.12 compatibility...")
    
    # Step 1: Install PyTorch first
    print("\n📦 Installing PyTorch...")
    success, stdout, stderr = run_command("python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu")
    if success:
        print("✅ PyTorch installed successfully")
    else:
        print(f"❌ PyTorch installation failed: {stderr}")
        return False
    
    # Step 2: Install other dependencies
    print("\n📦 Installing other dependencies...")
    deps = [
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
        "flask>=2.0.0",
        "flask-cors>=3.0.0",
        "pydantic>=1.8.0",
        "uvicorn>=0.17.0",
        "fastapi>=0.68.0",
        "starlette>=0.14.0",
        "pydub>=0.25.0",
        "einops>=0.4.0",
        "transformers>=4.21.0",
        "accelerate>=0.12.0",
        "datasets>=2.0.0",
        "jiwer>=2.3.0",
        "wandb>=0.12.0",
        "omegaconf>=2.1.0",
        "hydra-core>=1.1.0",
        "numba>=0.56.0",
        "llvmlite>=0.39.0",
        "pyworld>=0.3.0",
        "praat-parselmouth>=0.4.0",
        "py3nvml>=0.2.7",
        "pynini>=2.1.0",
        "g2p-en>=2.1.0",
        "gruut[de,es,fr]>=2.2.0",
        "mecab-python3>=1.0.0",
        "unidic-lite>=1.0.0",
        "jamo>=0.4.0",
        "cn2an>=0.5.0",
        "openjtalk>=0.3.0",
        "pypinyin>=0.44.0",
        "jieba>=0.42.0",
        "g2pM>=0.1.0",
        "montreal-forced-alignment>=1.1.0",
        "malaya-speech>=1.1.0",
        "tensorflow>=2.8.0",
        "tensorflow-tts>=1.0.0",
        "espnet>=202204",
        "espnet-model-zoo>=0.1.0",
        "parallel-wavegan>=0.5.0",
        "melgan>=0.1.0",
        "hifigan>=0.1.0",
        "waveglow>=0.1.0",
        "glow-tts>=0.1.0",
        "speedy-speech>=0.1.0",
        "tacotron2>=0.1.0",
        "fastspeech2>=0.1.0",
        "fastpitch>=0.1.0",
        "vits>=0.1.0",
        "your-tts>=0.1.0",
        "xtts>=0.1.0",
        "bark>=0.1.0",
        "vall-e>=0.1.0",
        "speecht5>=0.1.0",
        "mms>=0.1.0",
        "seamless-m4t>=0.1.0",
        "whisper>=1.0.0",
        "faster-whisper>=0.1.0",
        "openai-whisper>=1.0.0",
        "whisper-timestamped>=1.0.0",
        "stable-ts>=1.0.0",
        "whisperx>=3.0.0",
        "pyannote.audio>=3.0.0",
        "pyannote.core>=5.0.0",
        "pyannote.database>=5.0.0",
        "pyannote.metrics>=3.0.0",
        "pyannote.pipeline>=3.0.0",
        "speechbrain>=0.5.0",
        "torch-audiomentations>=0.11.0",
        "asteroid>=0.6.0",
        "asteroid-filterbanks>=0.4.0",
        "asteroid-models>=0.4.0",
        "asteroid-dsp>=0.1.0",
        "asteroid-losses>=0.1.0",
        "asteroid-metrics>=0.1.0",
        "asteroid-utils>=0.1.0",
        "asteroid-data>=0.1.0",
        "asteroid-trainer>=0.1.0",
        "asteroid-inference>=0.1.0",
        "asteroid-eval>=0.1.0",
        "asteroid-benchmark>=0.1.0",
        "asteroid-toolkit>=0.1.0",
        "asteroid-models>=0.4.0",
        "asteroid-dsp>=0.1.0",
        "asteroid-losses>=0.1.0",
        "asteroid-metrics>=0.1.0",
        "asteroid-utils>=0.1.0",
        "asteroid-data>=0.1.0",
        "asteroid-trainer>=0.1.0",
        "asteroid-inference>=0.1.0",
        "asteroid-eval>=0.1.0",
        "asteroid-benchmark>=0.1.0",
        "asteroid-toolkit>=0.1.0"
    ]
    
    for dep in deps:
        print(f"Installing {dep}...")
        success, stdout, stderr = run_command(f"python -m pip install {dep}")
        if not success:
            print(f"⚠️  Warning: Failed to install {dep}: {stderr}")
    
    # Step 3: Try to install TTS with --no-deps
    print("\n📦 Installing TTS (main package)...")
    success, stdout, stderr = run_command("python -m pip install TTS --no-deps --force-reinstall")
    if success:
        print("✅ TTS installed successfully")
        return True
    else:
        print(f"❌ TTS installation failed: {stderr}")
        
        # Step 4: Try alternative installation methods
        print("\n🔄 Trying alternative installation methods...")
        
        # Try installing from GitHub
        print("Trying GitHub installation...")
        success, stdout, stderr = run_command("python -m pip install git+https://github.com/coqui-ai/TTS.git --no-deps")
        if success:
            print("✅ TTS installed from GitHub successfully")
            return True
        
        # Try installing with --force-reinstall and --no-cache-dir
        print("Trying with --force-reinstall and --no-cache-dir...")
        success, stdout, stderr = run_command("python -m pip install TTS --force-reinstall --no-cache-dir --no-deps")
        if success:
            print("✅ TTS installed successfully")
            return True
        
        print("❌ All installation methods failed")
        return False

def test_installation():
    """Test if CoquiTTS is working."""
    print("\n🧪 Testing CoquiTTS installation...")
    try:
        from TTS.api import TTS
        print("✅ CoquiTTS import successful!")
        
        # Try to list available models
        print("📋 Available models:")
        models = TTS.list_models()
        for i, model in enumerate(models[:5]):  # Show first 5 models
            print(f"  {i+1}. {model}")
        if len(models) > 5:
            print(f"  ... and {len(models) - 5} more models")
        
        return True
    except ImportError as e:
        print(f"❌ CoquiTTS import failed: {e}")
        return False
    except Exception as e:
        print(f"❌ CoquiTTS test failed: {e}")
        return False

if __name__ == "__main__":
    print("🎤 CoquiTTS Python 3.12 Installation Script")
    print("=" * 50)
    
    # Check Python version
    python_version = sys.version_info
    print(f"🐍 Python version: {python_version.major}.{python_version.minor}.{python_version.micro}")
    
    if python_version.major == 3 and python_version.minor >= 12:
        print("✅ Python 3.12+ detected - proceeding with installation")
    else:
        print("⚠️  Warning: This script is designed for Python 3.12+")
    
    # Install CoquiTTS
    if install_coqui_tts():
        print("\n🎉 Installation completed successfully!")
        
        # Test the installation
        if test_installation():
            print("\n✅ CoquiTTS is ready to use!")
        else:
            print("\n⚠️  Installation completed but testing failed. You may need to restart your Python environment.")
    else:
        print("\n❌ Installation failed. You can still use the pyttsx3 fallback.")
    
    print("\n📝 Next steps:")
    print("1. Restart your Python environment")
    print("2. Run your TTS application")
    print("3. Try loading a CoquiTTS model")
    print("4. If CoquiTTS doesn't work, the app will fall back to pyttsx3")
