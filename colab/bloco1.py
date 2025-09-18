# 📦 Bloco 1 — Dependências (otimizado p/ Windows Local, com logs e pequenos fixes) — WINDOWS
# 
# Este bloco instala e configura todas as dependências necessárias:
# - Configura variáveis de ambiente para performance
# - Verifica e instala FFmpeg/ffprobe
# - Instala pacotes Python (faster-whisper, librosa, etc.)
# - Verifica instalações e versões
# - Configura caches locais para acelerar processamento

# ── 1) Variáveis de ambiente p/ estabilidade e performance no CPU (2 vCPUs)
import os, importlib, subprocess, sys, pathlib, platform
from importlib.metadata import version as _pkg_version, PackageNotFoundError

os.environ["OMP_NUM_THREADS"] = "2"             # OpenMP (ctranslate2/BLAS)
os.environ["OPENBLAS_NUM_THREADS"] = "2"        # BLAS
os.environ["MKL_NUM_THREADS"] = "2"             # MKL (se presente)
os.environ["NUMEXPR_NUM_THREADS"] = "2"
os.environ["TOKENIZERS_PARALLELISM"] = "false"  # silencia paralelismo dos tokenizers

# Caminhos adaptados para Windows local
cache_dir = pathlib.Path.cwd() / ".cache"
hf_cache = cache_dir / "hf"
numba_cache = cache_dir / "numba_cache"

os.environ["HF_HOME"] = str(hf_cache)           # cache local
os.environ["NUMBA_CACHE_DIR"] = str(numba_cache)  # acelera primeira chamada do librosa

# garante que os diretórios de cache existam
hf_cache.mkdir(parents=True, exist_ok=True)
numba_cache.mkdir(parents=True, exist_ok=True)

print("⚙️  Threads:")
print("  OMP_NUM_THREADS=", os.environ["OMP_NUM_THREADS"])
print("  OPENBLAS_NUM_THREADS=", os.environ["OPENBLAS_NUM_THREADS"])
print("  MKL_NUM_THREADS=", os.environ["MKL_NUM_THREADS"])
print("  NUMEXPR_NUM_THREADS=", os.environ["NUMEXPR_NUM_THREADS"])
print("📁 Caches:")
print("  HF_HOME=", os.environ["HF_HOME"])
print("  NUMBA_CACHE_DIR=", os.environ["NUMBA_CACHE_DIR"])

# ── 2) Verificação do FFmpeg (Windows)
print("\n🔍 Verificando FFmpeg...")

def check_ffmpeg():
    """Verifica se FFmpeg está instalado e funcionando."""
    try:
        # Tenta executar ffmpeg
        result = subprocess.run(["ffmpeg", "-hide_banner", "-version"], 
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        if result.returncode == 0:
            version_line = result.stdout.splitlines()[0]
            print("🎬 FFmpeg:", version_line)
            return True
        else:
            print("⚠️ FFmpeg encontrado mas retornou erro")
            return False
    except FileNotFoundError:
        print("⚠️ FFmpeg não encontrado no PATH")
        return False
    except subprocess.TimeoutExpired:
        print("⚠️ FFmpeg demorou muito para responder")
        return False
    except Exception as e:
        print(f"⚠️ Erro ao verificar FFmpeg: {e}")
        return False

def check_ffprobe():
    """Verifica se ffprobe está instalado e funcionando."""
    try:
        result = subprocess.run(["ffprobe", "-hide_banner", "-version"], 
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        if result.returncode == 0:
            version_line = result.stdout.splitlines()[0]
            print("🔎 ffprobe:", version_line)
            return True
        else:
            print("⚠️ ffprobe encontrado mas retornou erro")
            return False
    except FileNotFoundError:
        print("⚠️ ffprobe não encontrado no PATH")
        return False
    except subprocess.TimeoutExpired:
        print("⚠️ ffprobe demorou muito para responder")
        return False
    except Exception as e:
        print(f"⚠️ Erro ao verificar ffprobe: {e}")
        return False

# Verifica FFmpeg e ffprobe
ffmpeg_ok = check_ffmpeg()
ffprobe_ok = check_ffprobe()

if not ffmpeg_ok or not ffprobe_ok:
    print("\n💡 Para instalar FFmpeg no Windows:")
    print("   1. Chocolatey: choco install ffmpeg")
    print("   2. Baixar de: https://ffmpeg.org/download.html")
    print("   3. Adicionar ao PATH: C:\\ffmpeg\\bin")
    print("   4. Reiniciar o terminal após instalação")

# ── 3) Pacotes Python (versões pinadas para Py3.13 + compatibilidade)
print("\n📦 Instalando pacotes Python...")
print("  - faster-whisper 1.0.3 (com ctranslate2 < 5)")
print("  - librosa 0.10.2.post1")
print("  - soundfile 0.12.1")
print("  - rapidfuzz 3.9.6, rich 13.7.1")
print("  + jedi (silencia aviso do IPython)")

def install_package(package, timeout=300):
    """Instala um pacote Python com timeout e tratamento de erros."""
    try:
        print(f"  Instalando {package}...")
        result = subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", package], 
                              check=True, capture_output=True, text=True, timeout=timeout)
        print(f"  ✅ {package} instalado")
        return True
    except subprocess.CalledProcessError as e:
        print(f"  ❌ Erro ao instalar {package}: {e.stderr if e.stderr else str(e)}")
        return False
    except subprocess.TimeoutExpired:
        print(f"  ⏰ Timeout ao instalar {package} (>{timeout}s)")
        return False
    except Exception as e:
        print(f"  ❌ Erro inesperado ao instalar {package}: {e}")
        return False

# Atualiza pip primeiro
print("  Atualizando pip, setuptools e wheel...")
install_package("pip setuptools wheel")

# Instala os pacotes necessários
packages = [
    "ctranslate2<5",
    "librosa==0.10.2.post1", 
    "soundfile==0.12.1",
    "rapidfuzz==3.9.6", 
    "rich==13.7.1", 
    "jedi>=0.18"
]

# Instala pacotes básicos
for package in packages:
    install_package(package)

# faster-whisper pode ter problemas com Python 3.13, tenta versões alternativas
faster_whisper_versions = [
    "faster-whisper==1.0.3",
    "faster-whisper>=1.0.0",
    "faster-whisper"
]

faster_whisper_installed = False
for version in faster_whisper_versions:
    if install_package(version, timeout=600):  # 10 minutos para faster-whisper
        faster_whisper_installed = True
        break

if not faster_whisper_installed:
    print("  ⚠️ faster-whisper não pôde ser instalado. Tentando instalar whisper como alternativa...")
    if install_package("openai-whisper", timeout=600):
        print("  ✅ openai-whisper instalado como alternativa")
    else:
        print("  ❌ openai-whisper também falhou. Você pode instalar manualmente depois.")

# ── 4) Imports e verificação das versões instaladas (útil para debug)
print("\n🔍 Verificando instalações...")

def _ver_runtime(modname: str) -> str:
    # tenta pegar via importlib.metadata; se falhar, tenta __version__
    try:
        return _pkg_version(modname)
    except PackageNotFoundError:
        pass
    try:
        m = importlib.import_module(modname)
        return getattr(m, "__version__", "?")
    except Exception:
        return "not found"

def safe_import(module_name, import_statement=None, fallback=None):
    """Importa módulo de forma segura com fallback."""
    try:
        if import_statement:
            exec(import_statement)
        else:
            __import__(module_name)
        print(f"✅ {module_name} importado")
        return True
    except ImportError as e:
        print(f"❌ Erro ao importar {module_name}: {e}")
        if fallback:
            try:
                exec(fallback)
                print(f"✅ {module_name} (fallback) importado")
                return True
            except:
                pass
        return False
    except Exception as e:
        print(f"❌ Erro inesperado ao importar {module_name}: {e}")
        return False

# Tenta importar os módulos
imports_ok = {}

imports_ok['numpy'] = safe_import('numpy', 'import numpy as np')
imports_ok['librosa'] = safe_import('librosa', 'import librosa')
imports_ok['soundfile'] = safe_import('soundfile', 'import soundfile as sf')
imports_ok['rapidfuzz'] = safe_import('rapidfuzz', 'from rapidfuzz import fuzz')
imports_ok['rich'] = safe_import('rich', 'from rich import print as rprint')

# Fallback para rich se não estiver disponível
if not imports_ok['rich']:
    rprint = print
    print("⚠️ Usando print padrão (rich não disponível)")

# Tenta importar faster-whisper ou alternativas
faster_whisper_available = False
try:
    from faster_whisper import WhisperModel
    print("✅ faster-whisper importado")
    faster_whisper_available = True
except ImportError:
    try:
        import whisper
        print("✅ openai-whisper importado (alternativa ao faster-whisper)")
        faster_whisper_available = True
    except ImportError:
        print("⚠️ Nem faster-whisper nem openai-whisper disponíveis")
        print("   Para instalação manual: pip install faster-whisper")

# Verifica versões
vers = {
    "numpy": _ver_runtime("numpy"),
    "faster_whisper": _ver_runtime("faster_whisper") if faster_whisper_available else "not available",
    "ctranslate2": _ver_runtime("ctranslate2"),
    "librosa": _ver_runtime("librosa"),
    "soundfile": _ver_runtime("soundfile"),
    "rapidfuzz": _ver_runtime("rapidfuzz"),
    "rich": _ver_runtime("rich"),
    "jedi": _ver_runtime("jedi"),
}

print("\n📋 Versões instaladas:")
for pkg, ver in vers.items():
    if pkg == "faster_whisper" and not faster_whisper_available:
        status = "⚠️"
        ver = "não disponível (tente instalação manual)"
    else:
        status = "✅" if ver != "not found" else "❌"
    print(f"  {status} {pkg}: {ver}")

# Status geral
working_packages = len([v for v in vers.values() if v != 'not found' and v != 'not available'])
total_packages = len(vers)
print(f"\n🎯 Status geral: {working_packages}/{total_packages} pacotes funcionando")

# Informações do sistema
print(f"\n💻 Sistema:")
print(f"   OS: {platform.system()} {platform.release()}")
print(f"   Python: {sys.version.split()[0]}")
print(f"   Arquitetura: {platform.machine()}")
print(f"   CPUs: {os.cpu_count()}")

# Status dos componentes críticos
print(f"\n🔧 Componentes críticos:")
print(f"   FFmpeg: {'✅' if ffmpeg_ok else '❌'}")
print(f"   ffprobe: {'✅' if ffprobe_ok else '❌'}")
print(f"   faster-whisper: {'✅' if faster_whisper_available else '❌'}")
print(f"   numpy: {'✅' if imports_ok.get('numpy', False) else '❌'}")
print(f"   librosa: {'✅' if imports_ok.get('librosa', False) else '❌'}")

if not faster_whisper_available:
    print("\n💡 Para instalar faster-whisper manualmente:")
    print("   pip install faster-whisper")
    print("   ou")
    print("   pip install openai-whisper")

if not ffmpeg_ok or not ffprobe_ok:
    print("\n⚠️ FFmpeg é necessário para processamento de vídeo!")
    print("   Instale FFmpeg antes de continuar com os próximos blocos.")

print("\n✅ Bloco 1 concluído!")
