# ☁️ Bloco 2 — Montar Drive e apontar pastas (com staging opcional p/ SSD local) — WINDOWS
# 
# Este bloco configura o acesso ao Google Drive e pastas de trabalho:
# - Configura Google Drive API para ambiente local
# - Encontra pastas de fontes e saídas no Drive
# - Baixa vídeos do Drive para processamento local
# - Configura diretórios de trabalho (sources/outputs)
# - Fornece funções de sincronização Drive ↔ Local
# - Suporte a fallback para pastas locais

import os, shutil, time, platform
from pathlib import Path
from typing import List, Tuple, Optional

# ──────────────────────────────────────────────────────────────────────────────
# 0) Workspace padrão (compatível com o Bloco 0; cria se não existir)
WORKSPACE_ROOT = Path(globals().get("WORKSPACE_ROOT", Path.cwd() / "workspace"))
WORK_SOURCES   = Path(globals().get("WORK_SOURCES",   WORKSPACE_ROOT / "sources"))
WORK_OUTPUTS   = Path(globals().get("WORK_OUTPUTS",   WORKSPACE_ROOT / "outputs"))
VIDEO_EXTS     = set(globals().get("VIDEO_EXTS", {".mp4", ".mov", ".m4v", ".mkv"}))

WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
WORK_SOURCES.mkdir(parents=True, exist_ok=True)
WORK_OUTPUTS.mkdir(parents=True, exist_ok=True)

def _human(n: float) -> str:
    for u in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if n < 1024: return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} EB"

def _is_video(p: Path) -> bool:
    return p.is_file() and (not p.name.startswith("._")) and p.suffix.lower() in VIDEO_EXTS

# ──────────────────────────────────────────────────────────────────────────────
# 1) Configuração do Google Drive API (ambiente local)
print("🔧 Configurando Google Drive API para ambiente local...")

# Instala dependências necessárias
import subprocess
import sys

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

# Instala pacotes necessários para Google Drive API
print("📦 Instalando dependências do Google Drive API...")
packages = ["google-auth", "google-auth-oauthlib", "google-auth-httplib2", "google-api-python-client"]
installed_count = 0
for pkg in packages:
    if install_package(pkg):
        installed_count += 1

print(f"✅ {installed_count}/{len(packages)} pacotes do Google Drive instalados")

# Configuração do Google Drive
drive_available = False
drive_service = None

try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    import pickle
    
    # Escopo necessário para acessar arquivos do Drive
    SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
    
    # Arquivo de credenciais (será criado na primeira execução)
    CREDENTIALS_FILE = 'credentials.json'
    TOKEN_FILE = 'token.pickle'
    
    def authenticate_drive():
        """Autentica com o Google Drive"""
        creds = None
        
        # Carrega token existente
        if os.path.exists(TOKEN_FILE):
            try:
                with open(TOKEN_FILE, 'rb') as token:
                    creds = pickle.load(token)
                print("🔑 Token de autenticação carregado")
            except Exception as e:
                print(f"⚠️ Erro ao carregar token: {e}")
                creds = None
        
        # Se não há credenciais válidas, faz login
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    print("🔄 Renovando token de autenticação...")
                    creds.refresh(Request())
                    print("✅ Token renovado com sucesso")
                except Exception as e:
                    print(f"⚠️ Erro ao renovar token: {e}")
                    creds = None
            else:
                if not os.path.exists(CREDENTIALS_FILE):
                    print("❌ Arquivo credentials.json não encontrado!")
                    print("📋 Para configurar o Google Drive:")
                    print("   1. Acesse: https://console.developers.google.com/")
                    print("   2. Crie um projeto e ative a Google Drive API")
                    print("   3. Crie credenciais OAuth 2.0 (aplicativo desktop)")
                    print("   4. Baixe o arquivo JSON e renomeie para 'credentials.json'")
                    print("   5. Coloque na pasta do projeto")
                    print("   6. Execute este bloco novamente")
                    return None
                
                try:
                    print("🌐 Iniciando autenticação OAuth...")
                    flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
                    creds = flow.run_local_server(port=0)
                    print("✅ Autenticação concluída")
                except Exception as e:
                    print(f"❌ Erro na autenticação: {e}")
                    return None
            
            # Salva as credenciais para próxima execução
            try:
                with open(TOKEN_FILE, 'wb') as token:
                    pickle.dump(creds, token)
                print("💾 Credenciais salvas para próxima execução")
            except Exception as e:
                print(f"⚠️ Erro ao salvar credenciais: {e}")
        
        try:
            service = build('drive', 'v3', credentials=creds)
            # Testa a conexão
            service.files().list(pageSize=1).execute()
            return service
        except Exception as e:
            print(f"❌ Erro ao conectar com Google Drive: {e}")
            return None
    
    # Tenta autenticar
    print("🔐 Autenticando com Google Drive...")
    drive_service = authenticate_drive()
    
    if drive_service:
        drive_available = True
        print("✅ Google Drive API configurada com sucesso!")
    else:
        print("⚠️ Falha na autenticação do Google Drive")
        
except Exception as e:
    print(f"❌ Erro ao configurar Google Drive API: {e}")
    print("   Usando pastas locais como fallback...")
    drive_available = False

# ──────────────────────────────────────────────────────────────────────────────
# 2) CONFIGURAÇÃO DO PROJETO (AJUSTE AQUI CONFORME SUA ESTRUTURA NO DRIVE)
if drive_available:
    # Configuração para Google Drive API
    print("📁 Configurando pastas do Google Drive...")
    
    # Caminho no Drive (ajuste conforme sua estrutura)
    DRIVE_FOLDER_PATH = "01 - Alpha Centauri/04 - Diretoria de Projetos/05 - Vídeos/03 - Fontes"
    SRC_FOLDER_NAME = "20250720_3"            # ← ajuste o nome da subpasta de fontes no Drive
    OUT_FOLDER_NAME = "20250720_3_outputs"    # ← ajuste o nome da subpasta de saídas no Drive
    
    # ID direto da pasta (se souber o ID, pode usar diretamente)
    SRC_FOLDER_ID = "11KJXiBx8ogtpmFovcOval3qX3jCKpyk-"  # ← ID da pasta 20250720_3
    
    def find_folder_by_path(service, folder_path):
        """Encontra uma pasta no Drive pelo caminho"""
        try:
            folders = folder_path.split('/')
            current_id = 'root'
            
            for i, folder_name in enumerate(folders):
                print(f"  🔍 Buscando '{folder_name}' em {current_id}...")
                results = service.files().list(
                    q=f"name='{folder_name}' and parents in '{current_id}' and mimeType='application/vnd.google-apps.folder'",
                    fields="files(id, name)"
                ).execute()
                
                items = results.get('files', [])
                if not items:
                    print(f"  ❌ Pasta '{folder_name}' não encontrada")
                    return None
                
                if len(items) > 1:
                    print(f"  ⚠️ Múltiplas pastas com nome '{folder_name}', usando a primeira")
                
                current_id = items[0]['id']
                print(f"  ✅ Encontrada: {folder_name} (ID: {current_id})")
            
            return current_id
        except Exception as e:
            print(f"  ❌ Erro ao buscar pasta por caminho: {e}")
            return None
    
    def find_folder_by_name(service, folder_name, parent_id='root', max_depth=3, current_depth=0):
        """Encontra uma pasta pelo nome (busca recursiva)"""
        try:
            # Primeiro, busca nas subpastas diretas
            results = service.files().list(
                q=f"name='{folder_name}' and parents in '{parent_id}' and mimeType='application/vnd.google-apps.folder'",
                fields="files(id, name)"
            ).execute()
            
            items = results.get('files', [])
            if items:
                print(f"  ✅ Encontrada pasta '{folder_name}' (ID: {items[0]['id']})")
                return items[0]['id']
            
            # Se não encontrou e ainda pode buscar mais fundo
            if current_depth < max_depth:
                print(f"  🔍 Buscando '{folder_name}' recursivamente (nível {current_depth + 1})...")
                
                # Busca todas as subpastas da pasta atual
                sub_results = service.files().list(
                    q=f"parents in '{parent_id}' and mimeType='application/vnd.google-apps.folder'",
                    fields="files(id, name)"
                ).execute()
                
                sub_items = sub_results.get('files', [])
                for sub_folder in sub_items:
                    found = find_folder_by_name(service, folder_name, sub_folder['id'], max_depth, current_depth + 1)
                    if found:
                        return found
            
            if current_depth == 0:  # Só mostra erro no nível raiz
                print(f"  ❌ Pasta '{folder_name}' não encontrada em {parent_id}")
            return None
            
        except Exception as e:
            print(f"  ⚠️ Erro ao buscar pasta '{folder_name}': {e}")
            return None
    
    # Encontra as pastas no Drive
    try:
        base_folder_id = find_folder_by_path(drive_service, DRIVE_FOLDER_PATH)
        if base_folder_id:
            print(f"📁 Pasta base encontrada: {DRIVE_FOLDER_PATH} (ID: {base_folder_id})")
            
            # Lista todas as subpastas para debug
            try:
                results = drive_service.files().list(
                    q=f"parents in '{base_folder_id}' and mimeType='application/vnd.google-apps.folder'",
                    fields="files(id, name)"
                ).execute()
                subfolders = results.get('files', [])
                print(f"📂 Subpastas encontradas: {[f['name'] for f in subfolders]}")
            except Exception as e:
                print(f"⚠️ Erro ao listar subpastas: {e}")
            
            # Tenta usar ID direto primeiro (se disponível)
            src_folder_id = None
            out_folder_id = None
            
            # Verifica se tem ID direto definido
            if 'SRC_FOLDER_ID' in locals() and SRC_FOLDER_ID:
                print(f"🔍 Tentando usar ID direto: {SRC_FOLDER_ID}")
                try:
                    # Verifica se o ID é válido
                    folder_info = drive_service.files().get(fileId=SRC_FOLDER_ID, fields="id, name").execute()
                    if folder_info:
                        src_folder_id = SRC_FOLDER_ID
                        print(f"✅ Usando ID direto para pasta de fontes: {folder_info.get('name', 'Unknown')}")
                except:
                    print("⚠️ ID direto inválido, buscando por nome...")
            
            # Se não encontrou por ID direto, busca por nome
            if not src_folder_id:
                src_folder_id = find_folder_by_name(drive_service, SRC_FOLDER_NAME, base_folder_id)
            out_folder_id = find_folder_by_name(drive_service, OUT_FOLDER_NAME, base_folder_id)
            
            print(f"📁 Pasta de fontes: {SRC_FOLDER_NAME} (ID: {src_folder_id})")
            print(f"📁 Pasta de saídas: {OUT_FOLDER_NAME} (ID: {out_folder_id})")
            
            if not src_folder_id:
                print(f"⚠️ Pasta '{SRC_FOLDER_NAME}' não encontrada!")
                print("💡 Verifique se o nome da pasta está correto no código")
                print("💡 As pastas disponíveis são:", [f['name'] for f in subfolders])
        else:
            print(f"⚠️ Pasta '{DRIVE_FOLDER_PATH}' não encontrada no Drive")
            drive_available = False
    except Exception as e:
        print(f"⚠️ Erro ao acessar pastas do Drive: {e}")
        drive_available = False

if not drive_available:
    # Fallback para pastas locais
    print("📁 Configurando pastas locais...")
    LOCAL_BASE = Path.cwd() / "videos"
    SRC_FOLDER_NAME = "fontes"
    OUT_FOLDER_NAME = "outputs"
    
    DRIVE_SOURCES = LOCAL_BASE / SRC_FOLDER_NAME
    DRIVE_OUTPUTS = LOCAL_BASE / OUT_FOLDER_NAME
    DRIVE_SOURCES.mkdir(parents=True, exist_ok=True)
    DRIVE_OUTPUTS.mkdir(parents=True, exist_ok=True)
    print(f"📁 LOCAL_SOURCES: {DRIVE_SOURCES}")
    print(f"📁 LOCAL_OUTPUTS: {DRIVE_OUTPUTS}")
    print("💡 Dica: Coloque seus vídeos na pasta 'videos/fontes' para processamento local")
else:
    # Define DRIVE_OUTPUTS quando Google Drive está disponível
    if 'out_folder_id' in locals() and out_folder_id:
        # Se encontrou pasta de saídas no Drive, usa ela
        DRIVE_OUTPUTS = f"Google Drive: {OUT_FOLDER_NAME}"
    else:
        # Fallback para pasta local mesmo com Drive disponível
        DRIVE_OUTPUTS = Path.cwd() / "videos" / "outputs"
        DRIVE_OUTPUTS.mkdir(parents=True, exist_ok=True)

# ──────────────────────────────────────────────────────────────────────────────
# 3) Opções de desempenho
STAGE_TO_LOCAL     = True     # True = copia fontes p/ SSD local p/ acelerar
KEEP_LOCAL_OUTPUTS = True     # True = escreve saídas primeiro no SSD local; depois sincroniza p/ Drive

# ──────────────────────────────────────────────────────────────────────────────
# 4) Staging p/ SSD local (recomendado p/ fast-path)
def _copy_if_newer(src: Path, dst: Path) -> bool:
    """
    Copia preservando metadados apenas se src for mais novo (ou se dst não existir).
    Retorna True se copiou; False se pulou.
    """
    if not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime or src.stat().st_size != dst.stat().st_size:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return True
    return False

def list_videos_local(dir_path: Path) -> List[Path]:
    """Lista vídeos em pasta local"""
    if not dir_path.exists():
        return []
    ps = [p for p in dir_path.iterdir() if _is_video(p)]
    ps.sort(key=lambda x: (x.stat().st_mtime, x.name))  # estável
    return ps

def list_videos_drive(service, folder_id) -> List[dict]:
    """Lista vídeos no Google Drive"""
    if not folder_id:
        return []
    
    try:
        results = service.files().list(
            q=f"parents in '{folder_id}' and (mimeType contains 'video/' or name contains '.mp4' or name contains '.mov' or name contains '.mkv' or name contains '.m4v')",
            fields="files(id, name, size, modifiedTime, mimeType)"
        ).execute()
        
        items = results.get('files', [])
        # Filtra apenas vídeos válidos
        video_files = []
        for item in items:
            if any(item['name'].lower().endswith(ext) for ext in ['.mp4', '.mov', '.mkv', '.m4v']):
                video_files.append(item)
        
        # Ordena por data de modificação
        video_files.sort(key=lambda x: x.get('modifiedTime', ''))
        return video_files
    except Exception as e:
        print(f"⚠️ Erro ao listar vídeos do Drive: {e}")
        return []

def download_file_from_drive(service, file_id, file_name, local_path, max_retries=3):
    """Baixa um arquivo do Google Drive com retry"""
    for attempt in range(max_retries):
        try:
            print(f"  📥 Baixando {file_name} (tentativa {attempt + 1}/{max_retries})...")
            request = service.files().get_media(fileId=file_id)
            
            # Cria diretório se não existir
            local_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(local_path, 'wb') as f:
                downloader = request.execute()
                f.write(downloader)
            
            # Verifica se o arquivo foi baixado corretamente
            if local_path.exists() and local_path.stat().st_size > 0:
                print(f"  ✅ {file_name} baixado com sucesso")
                return True
            else:
                print(f"  ⚠️ Arquivo {file_name} baixado mas está vazio")
                if local_path.exists():
                    local_path.unlink()  # Remove arquivo vazio
                return False
                
        except Exception as e:
            print(f"  ❌ Erro ao baixar {file_name} (tentativa {attempt + 1}): {e}")
            if attempt < max_retries - 1:
                print(f"  🔄 Tentando novamente em 2 segundos...")
                time.sleep(2)
            else:
                print(f"  ❌ Falha definitiva ao baixar {file_name}")
                return False
    
    return False

def stage_sources_to_local(src_folder_id, local_dir: Path) -> Tuple[List[dict], int, int, float]:
    """
    Baixa os arquivos de vídeo do Drive para o SSD local (somente se mais novos).
    Retorna (lista_de_arquivos, copiados, pulados, bytes_total).
    """
    if not drive_available or not src_folder_id:
        print("⚠️ Google Drive não disponível ou pasta não encontrada")
        return [], 0, 0, 0.0
    
    print(f"📦 Listando vídeos na pasta {src_folder_id}...")
    files = list_videos_drive(drive_service, src_folder_id)
    
    if not files:
        print("⚠️ Nenhum vídeo encontrado na pasta do Drive")
        return [], 0, 0, 0.0
    
    print(f"📋 Encontrados {len(files)} vídeo(s) no Drive")
    
    copied, skipped, failed = 0, 0, 0
    total_bytes = 0
    t0 = time.time()
    
    # Cria diretório local se não existir
    local_dir.mkdir(parents=True, exist_ok=True)
    
    for i, file_info in enumerate(files, 1):
        file_name = file_info['name']
        file_size = int(file_info.get('size', 0))
        total_bytes += file_size
        
        print(f"  [{i}/{len(files)}] Processando: {file_name}")
        
        local_file = local_dir / file_name
        
        # Verifica se precisa baixar (arquivo não existe ou é mais novo)
        should_download = True
        if local_file.exists():
            try:
                local_mtime = local_file.stat().st_mtime
                local_size = local_file.stat().st_size
                
                # Converte timestamp do Drive para formato local
                drive_mtime_str = file_info['modifiedTime'][:19]
                drive_mtime = time.mktime(time.strptime(drive_mtime_str, '%Y-%m-%dT%H:%M:%S'))
                
                if local_mtime >= drive_mtime and local_size == file_size:
                    should_download = False
                    print(f"    ✅ Já atualizado (local: {_human(local_size)})")
            except Exception as e:
                print(f"    ⚠️ Erro ao verificar arquivo local: {e}")
                should_download = True
        
        if should_download:
            if download_file_from_drive(drive_service, file_info['id'], file_name, local_file):
                copied += 1
            else:
                failed += 1
        else:
            skipped += 1
    
    dt = time.time() - t0
    print(f"⏩ Download concluído em {dt:.1f}s:")
    print(f"  📥 Baixados: {copied}")
    print(f"  ⏭️ Já atualizados: {skipped}")
    print(f"  ❌ Falharam: {failed}")
    print(f"  💾 Tamanho total: {_human(total_bytes)}")
    
    return files, copied, skipped, float(total_bytes)

def stage_sources_to_local_fallback(src_dir: Path, local_dir: Path) -> Tuple[List[Path], int, int, float]:
    """Fallback para pastas locais"""
    files = list_videos_local(src_dir)
    copied, skipped = 0, 0
    total_bytes = sum(p.stat().st_size for p in files)
    t0 = time.time()
    for p in files:
        dst = local_dir / p.name
        if _copy_if_newer(p, dst):
            copied += 1
        else:
            skipped += 1
    dt = time.time() - t0
    print(f"⏩ Staging concluído em {dt:.1f}s: copiados={copied}, já atualizados={skipped}")
    return files, copied, skipped, float(total_bytes)

# ──────────────────────────────────────────────────────────────────────────────
# 5) Escolher diretórios de trabalho (Drive vs Local) + limpeza leve do local
#    (Não apaga nada no Drive. Apenas remove lixo típico no local para reexecuções limpas)
def _light_local_cleanup():
    patterns = ("*.wav", "_concat_list*.txt", "cut_sheet.json",
                "_fast_*.mp4", "_audfix_*.mp4", "_b_trim*.mp4",
                "tmp_final_*.mp4", "*_norm.mp4", "_txt_*", "_copy*")
    # limpar na pasta de outputs local
    for pat in patterns:
        for fp in WORK_OUTPUTS.glob(pat):
            try:
                fp.unlink()
            except FileNotFoundError:
                pass
    # garantir que diretórios existam
    WORK_SOURCES.mkdir(parents=True, exist_ok=True)
    WORK_OUTPUTS.mkdir(parents=True, exist_ok=True)
    print(f"🧽 Limpeza leve feita em {WORK_OUTPUTS}")

_light_local_cleanup()

# ──────────────────────────────────────────────────────────────────────────────
# 6) Configuração dos diretórios de trabalho
print("\n🔧 Configurando diretórios de trabalho...")

if STAGE_TO_LOCAL:
    print("📁 Modo: Staging para SSD local (recomendado)")
    
    if drive_available and 'src_folder_id' in locals():
        # Usa Google Drive
        print("☁️ Fonte: Google Drive")
        files = list_videos_drive(drive_service, src_folder_id)
        total_size = sum(int(f.get('size', 0)) for f in files)
        print(f"📦 Fontes no Drive: {len(files)} arquivo(s) — {_human(total_size)}")
        
        if len(files) == 0:
            print("⚠️ Nenhum vídeo na pasta de fontes do Drive.")
            print(f"   Coloque arquivos na pasta: {SRC_FOLDER_NAME}")
            print("   Formatos suportados:", ", ".join(VIDEO_EXTS))
            print("   E execute este bloco novamente.")
        else:
            print("📥 Iniciando download dos vídeos...")
            files, copied, skipped, total_bytes = stage_sources_to_local(src_folder_id, WORK_SOURCES)
        
        SOURCES_DIR = str(WORK_SOURCES)
    else:
        # Usa pastas locais
        print("💾 Fonte: Pasta local")
        src_files_local = list_videos_local(DRIVE_SOURCES)
        total_size = sum(p.stat().st_size for p in src_files_local)
        print(f"📦 Fontes na pasta local: {len(src_files_local)} arquivo(s) — {_human(total_size)}")
        
        if len(src_files_local) == 0:
            print("⚠️ Nenhum vídeo na pasta de fontes local.")
            print(f"   Coloque arquivos em: {DRIVE_SOURCES}")
            print("   Formatos suportados:", ", ".join(VIDEO_EXTS))
            print("   E execute este bloco novamente.")
        else:
            print("📁 Copiando vídeos para workspace...")
            files, copied, skipped, total_bytes = stage_sources_to_local_fallback(DRIVE_SOURCES, WORK_SOURCES)
        
        SOURCES_DIR = str(WORK_SOURCES)
else:
    print("📁 Modo: Acesso direto (sem staging)")
    
    if drive_available and 'src_folder_id' in locals():
        SOURCES_DIR = f"Google Drive: {SRC_FOLDER_NAME}"
        print("☁️ Fonte: Google Drive (acesso direto)")
    else:
        SOURCES_DIR = str(DRIVE_SOURCES)
        print("💾 Fonte: Pasta local")

if KEEP_LOCAL_OUTPUTS:
    OUTPUTS_DIR = str(WORK_OUTPUTS)
else:
    if drive_available and 'out_folder_id' in locals():
        OUTPUTS_DIR = f"Google Drive: {OUT_FOLDER_NAME}"
    else:
        OUTPUTS_DIR = str(DRIVE_OUTPUTS)

print(f"\n📋 Diretórios de trabalho configurados:")
print(f"  📁 SOURCES_DIR: {SOURCES_DIR}")
print(f"  📁 OUTPUTS_DIR: {OUTPUTS_DIR}")

# Verifica se os diretórios existem e têm conteúdo
if SOURCES_DIR.startswith("Google Drive:"):
    print(f"  ☁️ Modo: Google Drive (acesso direto)")
    if drive_available and 'src_folder_id' in locals():
        files = list_videos_drive(drive_service, src_folder_id)
        print(f"  📊 Vídeos disponíveis: {len(files)}")
    else:
        print(f"  ⚠️ Google Drive não disponível")
else:
    print(f"  💾 Modo: Pasta local")
    sources_path = Path(SOURCES_DIR)
    if sources_path.exists():
        files = list_videos_local(sources_path)
        print(f"  📊 Vídeos disponíveis: {len(files)}")
    else:
        print(f"  ⚠️ Pasta não existe: {sources_path}")

# Verifica espaço em disco
try:
    import shutil
    total, used, free = shutil.disk_usage(Path(OUTPUTS_DIR))
    print(f"  💾 Espaço livre: {_human(free)}")
except Exception as e:
    print(f"  ⚠️ Erro ao verificar espaço em disco: {e}")

# ──────────────────────────────────────────────────────────────────────────────
# 7) Helpers de sincronização (SSD local → Drive)
def sync_outputs_to_drive(local_out: Path = WORK_OUTPUTS, drive_out = None):
    """
    Copia TUDO de local_out para drive_out, apenas se for novo/mais recente.
    Use ao final do processamento para persistir as saídas no Drive.
    """
    if drive_out is None:
        # Usa DRIVE_OUTPUTS se disponível, senão usa pasta local
        if 'DRIVE_OUTPUTS' in globals():
            drive_out = DRIVE_OUTPUTS
        else:
            drive_out = Path.cwd() / "videos" / "outputs"
    
    local_out = Path(local_out)
    
    # Se drive_out é string (Google Drive), não faz sync local
    if isinstance(drive_out, str) and drive_out.startswith("Google Drive:"):
        print(f"🔁 [sync] Saídas locais → Google Drive: {drive_out}")
        print("💡 Use a função de upload do Bloco 10 para enviar para o Google Drive")
        return
    
    # Se drive_out é Path, faz sync local
    drive_out = Path(drive_out)
    drive_out.mkdir(parents=True, exist_ok=True)
    files = [p for p in local_out.iterdir() if p.is_file()]
    copied, skipped = 0, 0
    t0 = time.time()
    for p in files:
        dst = drive_out / p.name
        if _copy_if_newer(p, dst):
            copied += 1
        else:
            skipped += 1
    dt = time.time() - t0
    print(f"🔁 [sync] outputs → Drive: copiados={copied}, já atualizados={skipped} em {drive_out} ({dt:.1f}s)")

# ──────────────────────────────────────────────────────────────────────────────
# 8) Listagem rápida p/ conferência
print(f"\n📋 Listagem de vídeos disponíveis:")

if SOURCES_DIR.startswith("Google Drive:"):
    # Lista arquivos do Drive
    if drive_available and 'src_folder_id' in locals():
        files = list_videos_drive(drive_service, src_folder_id)
        total_size = sum(int(f.get('size', 0)) for f in files)
        print(f"☁️ Google Drive: {len(files)} arquivo(s) — {_human(total_size)}")
        
        if len(files) > 0:
            print("📋 Primeiros arquivos encontrados:")
            for i, f in enumerate(files[:10], 1):  # mostra até 10
                size = int(f.get('size', 0))
                print(f"  {i:02d} - {f['name']}  ({_human(size)})")
            if len(files) > 10:
                print(f"  ... e mais {len(files) - 10} arquivo(s)")
        else:
            print("⚠️ Nenhum vídeo encontrado no Google Drive.")
            print(f"   Coloque seus vídeos na pasta: {SRC_FOLDER_NAME}")
            print("   Formatos suportados:", ", ".join(VIDEO_EXTS))
    else:
        print("❌ Google Drive não disponível")
else:
    # Lista arquivos locais
    sources_path = Path(SOURCES_DIR)
    if sources_path.exists():
        files = list_videos_local(sources_path)
        total_size = sum(p.stat().st_size for p in files)
        print(f"💾 Pasta local: {len(files)} arquivo(s) — {_human(total_size)}")
        
        if len(files) > 0:
            print("📋 Primeiros arquivos encontrados:")
            for i, p in enumerate(files[:10], 1):  # mostra até 10
                print(f"  {i:02d} - {p.name}  ({_human(p.stat().st_size)})")
            if len(files) > 10:
                print(f"  ... e mais {len(files) - 10} arquivo(s)")
        else:
            print("⚠️ Nenhum vídeo encontrado.")
            print(f"   Coloque seus vídeos em: {sources_path}")
            print("   Formatos suportados:", ", ".join(VIDEO_EXTS))
    else:
        print(f"❌ Pasta não existe: {sources_path}")

# Status final
print(f"\n🎯 Status da configuração:")
print(f"  🔧 Google Drive: {'✅' if drive_available else '❌'}")
print(f"  📁 Staging local: {'✅' if STAGE_TO_LOCAL else '❌'}")
print(f"  💾 Saídas locais: {'✅' if KEEP_LOCAL_OUTPUTS else '❌'}")
print(f"  🎬 Formatos suportados: {', '.join(VIDEO_EXTS)}")

print("\n✅ Bloco 2 concluído!")