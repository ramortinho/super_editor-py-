# 🔧 Bloco 0 — Checagem rápida de ambiente + *limpeza total* (inclui fontes) — WINDOWS
# 
# Este bloco é o primeiro a ser executado e configura o ambiente básico:
# - Verifica sistema operacional, Python, CPUs e GPU
# - Testa FFmpeg e encoders disponíveis
# - Verifica espaço em disco
# - Cria e limpa o workspace de trabalho
# - Define variáveis globais para os blocos seguintes

import os, platform, subprocess, json, shutil, sys, time
from pathlib import Path
from shutil import disk_usage

# ========= utils shell =========
def sh(cmd:list[str]) -> tuple[int,str,str]:
    """Executa comando no shell, compatível com Windows e Linux"""
    try:
        # No Windows, usa shell=True para comandos como 'where'
        if platform.system() == "Windows":
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True)
        else:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except Exception as e:
        return 1, "", str(e)

def human(n: float) -> str:
    for unit in ["B","KB","MB","GB","TB","PB"]:
        if n < 1024: return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} EB"

print("Python:", sys.version)
print("OS:", platform.platform())
print("CPUs (lógicos):", os.cpu_count())

# ========= GPU/FFmpeg =========
# No Windows, usa 'where' em vez de 'which'
if platform.system() == "Windows":
    code, out, err = sh(["where", "nvidia-smi"])
else:
    code, out, err = sh(["which", "nvidia-smi"])

HAS_NVIDIA_SMI = (code == 0)
print("GPU disponível (nvidia-smi)?", HAS_NVIDIA_SMI)
if HAS_NVIDIA_SMI:
    _, out, _ = sh(["nvidia-smi"])
    if out:
        print(out.splitlines()[0])

code, out, err = sh(["ffmpeg","-version"])
if code == 0:
    print(out.splitlines()[0])
else:
    print("⚠️ FFmpeg não encontrado (será instalado no Bloco 1).")

has_nvenc, has_libx264 = False, False
code, enc_out, _ = sh(["ffmpeg","-hide_banner","-encoders"])
if code == 0:
    enc_lines = enc_out.lower()
    has_nvenc   = ("h264_nvenc" in enc_lines) or ("hevc_nvenc" in enc_lines)
    has_libx264 = ("libx264" in enc_lines)
print("Encoders: NVENC:", has_nvenc, "| libx264:", has_libx264)

# ========= Drive & Discos =========
# Adaptado para Windows - não há /content/drive
drive_mounted = False  # No Windows local, não há drive montado
print("Drive montado em /content/drive?", drive_mounted)

def disk_line(p):
    """Mostra informações de uso de disco de forma compatível com Windows."""
    try:
        total, used, free = disk_usage(p)
        print(f"Disco {p}: total={human(total)} usado={human(used)} livre={human(free)}")
    except Exception as e:
        print(f"Erro ao verificar disco {p}: {e}")
        # Fallback: tenta verificar apenas o diretório atual
        try:
            current_free = shutil.disk_usage(Path.cwd()).free
            print(f"Espaço livre no diretório atual: {human(current_free)}")
        except:
            print("Não foi possível verificar espaço em disco")

# No Windows, verifica o disco atual
current_drive = os.getcwd().split(':')[0] + ':/'
disk_line(current_drive)

mode = "CPU (fast-path com stream-copy)" if not HAS_NVIDIA_SMI else "GPU disponível"
print("Modo sugerido:", mode)
NVENC_USABLE = HAS_NVIDIA_SMI and has_nvenc
print("NVENC utilizável (GPU+encoder)?", NVENC_USABLE)

# ========= Workspace =========
# Adaptado para Windows - usa diretório atual em vez de /content
WORKSPACE_ROOT = Path.cwd() / "workspace"
SOURCES_DIR    = WORKSPACE_ROOT / "sources"   # staging dos vídeos
OUTPUTS_DIR    = WORKSPACE_ROOT / "outputs"   # temporários + saídas
VIDEO_EXTS     = {".mp4", ".mov", ".m4v", ".mkv"}

# Flags de limpeza
NUKE_WORKSPACE = True   # ⬅️ apaga TUDO (inclui /sources) e recria vazio
EXTRA_SWEEP    = True   # apaga caches/artefatos colaterais fora do workspace (seguro)

def _safe_rm(p: Path):
    """Remove arquivo ou diretório de forma segura, compatível com Windows."""
    try:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            # No Windows, pode ser necessário desbloquear arquivo antes de remover
            if platform.system() == "Windows":
                try:
                    p.chmod(0o777)  # Torna arquivo gravável
                except:
                    pass
            p.unlink()
    except FileNotFoundError:
        pass
    except PermissionError:
        # No Windows, arquivo pode estar em uso
        try:
            if platform.system() == "Windows":
                os.system(f'rmdir /s /q "{p}"' if p.is_dir() else f'del /f /q "{p}"')
        except:
            pass
    except Exception:
        pass

def cleanup_workspace(nuke_all: bool = False):
    """
    Limpa completamente o workspace em workspace.
    - nuke_all=True → remove a pasta inteira (inclui /sources) e recria vazia.
    - nuke_all=False → limpa apenas /outputs e temporários na raiz, preservando /sources.
    """
    print("\n🧹 Limpando workspace…")
    before = disk_usage(WORKSPACE_ROOT.parent).free

    if nuke_all and WORKSPACE_ROOT.exists():
        print("  • Removendo WORKSPACE_ROOT inteiro…")
        shutil.rmtree(WORKSPACE_ROOT, ignore_errors=True)

    # (Re)cria estrutura vazia
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    # Se não fez nuke total, ainda assim varre temporários na raiz do workspace
    temp_patterns = (
        "*_tail*.wav", "*_head*.wav", "*.wav",
        "_concat_list*.txt", "cut_sheet.json",
        "_fast_*.mp4", "_audfix_*.mp4", "_b_trim*.mp4",
        "tmp_final_*.mp4", "*_norm.mp4", "*.json",
        "_teaser_*", "_plan_*", "_a_tail*", "_b_head*"
    )
    for pat in temp_patterns:
        for fp in WORKSPACE_ROOT.glob(pat):
            _safe_rm(fp)

    after = disk_usage(WORKSPACE_ROOT.parent).free
    print(f"  • Recriado: {WORKSPACE_ROOT}")
    print(f"  • SOURCES_DIR: {SOURCES_DIR} (vazio)" if nuke_all else f"  • SOURCES_DIR preservado: {SOURCES_DIR}")
    print(f"  • OUTPUTS_DIR limpo: {OUTPUTS_DIR}")
    print(f"  • Espaço liberado: {human(max(0, after - before))}")

def extra_sweep():
    """
    Varredura segura fora do workspace (apenas no diretório atual):
    remove arquivos grandes comuns (mp4/m4a/wav) deixados fora do diretório.
    """
    print("\n🧽 Varredura extra no diretório atual (segura)…")
    removed, freed = 0, 0
    current_dir = Path.cwd()
    
    for root, dirs, files in os.walk(current_dir):
        # pula o próprio workspace
        if root.startswith(str(WORKSPACE_ROOT)):
            continue
        for name in files:
            p = Path(root) / name
            suffix = p.suffix.lower()
            if suffix in (".mp4", ".m4a", ".wav", ".mp3", ".aac", ".flac"):
                try:
                    size = p.stat().st_size
                    p.unlink()
                    removed += 1; freed += size
                except Exception:
                    pass
    print(f"  • Arquivos fora do workspace removidos: {removed} | liberação ≈ {human(freed)}")

# Executa limpeza
cleanup_workspace(nuke_all=NUKE_WORKSPACE)
if EXTRA_SWEEP:
    extra_sweep()

# Garante variáveis globais (alguns blocos as importam de globals())
globals().update({
    "WORKSPACE_ROOT": WORKSPACE_ROOT,
    "SOURCES_DIR": SOURCES_DIR,
    "OUTPUTS_DIR": OUTPUTS_DIR,
    "VIDEO_EXTS": VIDEO_EXTS,
    "HAS_NVIDIA_SMI": HAS_NVIDIA_SMI,
    "NVENC_USABLE": NVENC_USABLE,
    "has_nvenc": has_nvenc,
    "has_libx264": has_libx264,
})

# Verifica se o workspace foi criado corretamente
if not WORKSPACE_ROOT.exists():
    print("❌ Erro: Workspace não foi criado corretamente!")
    sys.exit(1)

if not SOURCES_DIR.exists() or not OUTPUTS_DIR.exists():
    print("❌ Erro: Diretórios sources/outputs não foram criados!")
    sys.exit(1)

print("\n✅ Bloco 0 concluído.")
print(f"📁 Workspace criado em: {WORKSPACE_ROOT}")
print(f"📁 Sources: {SOURCES_DIR}")
print(f"📁 Outputs: {OUTPUTS_DIR}")
disk_line(current_drive)
