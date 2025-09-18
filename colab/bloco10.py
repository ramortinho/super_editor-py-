# 🧾 Bloco 10 — Salvar master/teasers (inclui LLM) no Google Drive (DIR OUTPUT) — WINDOWS
# 
# DEPENDÊNCIAS: Este bloco depende das funções dos Blocos 2, 3, 4, 5, 7, 8, 9, 9B e 9C:
# - Bloco 2: authenticate_drive, download_file_from_drive (Google Drive API)
# - Bloco 3: run_cmd, safe_remove, get_duration, ffprobe_streams, _FF_BASE, _FF_NOPROMPT
# - Bloco 4: (funções de áudio)
# - Bloco 5: (funções de transcrição)
# - Bloco 7: merge_all_sources_turbo (funções de processamento)
# - Bloco 8: (funções de filtro por resolução)
# - Bloco 9: build_teaser (funções de teaser)
# - Bloco 9B: build_teaser_llm (funções de teaser LLM)
# - Bloco 9C: merge_bgm_with_teaser (funções de BGM)
# 
# Execute os Blocos 2, 3, 4, 5, 7, 8, 9, 9B e 9C antes de usar este bloco!

import os, shutil, time
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# — helpers
def _file_ok(p: Path) -> bool:
    try:
        return p.is_file() and p.stat().st_size > 0
    except Exception:
        return False

def _human(nbytes: int) -> str:
    u = ["B","KB","MB","GB","TB"]
    x = float(nbytes)
    for s in u:
        if x < 1024: return f"{x:.1f} {s}"
        x /= 1024
    return f"{x:.1f} PB"

def _ensure_drive():
    """Configura a API do Google Drive usando as credenciais do Bloco 2."""
    try:
        # Usa as funções do Bloco 2 se disponíveis
        if 'authenticate_drive' in globals():
            service = authenticate_drive()
            print("✅ Google Drive API configurada com sucesso!")
            return service
        else:
            print("❌ Função authenticate_drive não encontrada. Execute o Bloco 2 primeiro.")
            return None
    except Exception as e:
        print(f"❌ Erro ao configurar Google Drive: {e}")
        return None

def _upload_to_drive(service, src: Path, folder_id: str) -> str:
    """Faz upload de um arquivo para o Google Drive."""
    try:
        # Verifica se arquivo já existe na pasta
        query = f"name='{src.name}' and parents in '{folder_id}' and trashed=false"
        results = service.files().list(q=query, fields="files(id, name)").execute()
        files = results.get('files', [])
        
        if files:
            # Arquivo já existe, adiciona timestamp
            stamp = time.strftime("%Y%m%d_%H%M%S")
            name_parts = src.stem, stamp, src.suffix
            new_name = f"{name_parts[0]}_{name_parts[1]}{name_parts[2]}"
            print(f"[warn] arquivo já existe no Drive — salvando como: {new_name}")
        else:
            new_name = src.name
        
        # Upload do arquivo
        file_metadata = {
            'name': new_name,
            'parents': [folder_id]
        }
        
        media = MediaFileUpload(str(src), resumable=True)
        file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id'
        ).execute()
        
        print(f"✅ Upload concluído: {new_name} (ID: {file.get('id')})")
        return file.get('id')
        
    except Exception as e:
        print(f"❌ Erro no upload de {src.name}: {e}")
        return None

# — resolve diretórios
service = _ensure_drive()
if not service:
    raise RuntimeError("Não foi possível configurar o Google Drive. Execute o Bloco 2 primeiro.")

# Respeita diretórios globais definidos antes - WINDOWS
LOCAL_OUT = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))

# Usa a pasta de outputs do Drive configurada no Bloco 2
DRIVE_OUTPUTS_ID = globals().get("DRIVE_OUTPUTS_ID", None)
if not DRIVE_OUTPUTS_ID:
    print("❌ DRIVE_OUTPUTS_ID não encontrado. Execute o Bloco 2 primeiro.")
    raise RuntimeError("Pasta de outputs do Drive não configurada.")

print(f"📦 LOCAL_OUT  = {LOCAL_OUT}")
print(f"📁 DRIVE_OUTPUTS_ID = {DRIVE_OUTPUTS_ID}")

# — candidatos (arquivos finais/artefatos úteis)
# clássicos
fixed_names = [
    "final_turbo.mp4",
    "final_turbo_loudnorm.mp4",
    "teaser_final.mp4",
    # LLM (9.B)
    "teaser_final_llm.mp4",
    "teaser_llm_plan.json",
    "teaser_llm_prompt.txt",
    "teaser_llm_raw.txt",
    # LLM (9.c)
    "teaser_final_with_bgm.mp4",
]

# também procurar padrões extras do LLM se existirem
glob_patterns = [
    "teaser_final_llm.*",      # caso mude a extensão
    "teaser_llm_*.*",          # quaisquer artefatos/relatórios do LLM
]

# — localizar existentes
found = []
for nm in fixed_names:
    p = LOCAL_OUT / nm
    if _file_ok(p):
        print(f"✓ encontrado: {nm}  ({_human(p.stat().st_size)})")
        found.append(p)
    else:
        print(f"⏭️ não encontrado: {nm} — pulando")

# glob complementares
for pat in glob_patterns:
    for p in LOCAL_OUT.glob(pat):
        # evita duplicar itens já adicionados
        if _file_ok(p) and p not in found:
            print(f"✓ encontrado (glob): {p.name}  ({_human(p.stat().st_size)})")
            found.append(p)

if not found:
    raise RuntimeError(
        "Nenhum arquivo final encontrado para copiar. "
        "Rode os blocos 7/9 ou 9.B antes (master/teaser/teaser LLM)."
    )

# — upload para o Drive (sem sobrescrever)
uploaded = []
for p in found:
    file_id = _upload_to_drive(service, p, DRIVE_OUTPUTS_ID)
    if file_id:
        uploaded.append(file_id)
        print(f"➡️  enviado: {p.name}  →  Google Drive  ({_human(p.stat().st_size)})")
    else:
        print(f"❌ falha no upload: {p.name}")

# — listagem do destino
print("\n📂 Arquivos na pasta do Google Drive:")
try:
    results = service.files().list(
        q=f"parents in '{DRIVE_OUTPUTS_ID}' and trashed=false",
        fields="files(id, name, size, modifiedTime)"
    ).execute()
    
    files = results.get('files', [])
    if files:
        for f in sorted(files, key=lambda x: x['name']):
            size = int(f.get('size', 0))
            print(f"  - {f['name']:<32} {_human(size):>10}")
    else:
        print("  (pasta vazia)")
        
except Exception as e:
    print(f"[warn] não foi possível listar o diretório do Drive: {e}")

print(f"\n✅ Concluído. {len(uploaded)} arquivo(s) enviado(s) para o Google Drive.")
print(f"📁 Pasta de destino: {DRIVE_OUTPUTS_ID}")
print("🔗 Acesse: https://drive.google.com/drive/folders/" + DRIVE_OUTPUTS_ID)
