# 🎵 Bloco 9.C — Mesclar BGM com o Teaser (−5 dB + fade-out só no BGM) — WINDOWS
# - Acessa pasta do Google Drive com assets de áudio
# - Baixa todos os arquivos de áudio disponíveis
# - Verifica duração do teaser (LLM ou normal)
# - Escolhe a faixa mais adequada (maior ou igual mais próxima)
# - Mescla com fade-out garantido para sincronizar com o vídeo
# - Log detalhado em outputs/9c_bgm_merge.log
# 
# DEPENDÊNCIAS: Este bloco depende das funções dos Blocos 2, 3, 4, 5, 7, 8 e 9:
# - Bloco 2: authenticate_drive, download_file_from_drive (Google Drive API)
# - Bloco 3: run_cmd, safe_remove, get_duration, ffprobe_streams, _FF_BASE, _FF_NOPROMPT
# - Bloco 4: (funções de áudio)
# - Bloco 5: (funções de transcrição)
# - Bloco 7: merge_all_sources_turbo (funções de processamento)
# - Bloco 8: (funções de filtro por resolução)
# - Bloco 9: build_teaser (funções de teaser)
# 
# Execute os Blocos 2, 3, 4, 5, 7, 8 e 9 antes de usar este bloco!

import os, sys, json, time, shutil, subprocess
from pathlib import Path
from typing import List, Tuple, Optional

# Google Drive imports
try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaIoBaseDownload
    GOOGLE_DRIVE_AVAILABLE = True
except ImportError:
    GOOGLE_DRIVE_AVAILABLE = False

# ==== CONFIGS BÁSICAS ====
# Google Drive folder ID para os assets de áudio
DRIVE_FOLDER_ID    = "1Q18LGXn1g7ANjcS5UGdwGzISjNsOCw2g"
OUTPUTS_DIR        = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
WORKSPACE_DIR      = Path(globals().get("WORKSPACE_ROOT", Path.cwd() / "workspace"))
ASSETS_DIR         = WORKSPACE_DIR / "assets"  # Pasta temporária para downloads
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

# Configurações de áudio

AUDIO_SR           = 48000
AUDIO_CH           = 2
AUDIO_BR           = "192k"

BGM_DB             = -5.0        # ⬅️ atenuação do BGM (dB) ~ Filmora
FADE_OUT_SECS      = 6.0         # ⬅️ fade-out só no BGM nos últimos N segundos
MUSIC_OFFSET_SEC   = 0.0         # início do BGM

OUT_NAME           = "teaser_final_with_bgm.mp4"

# Extensões de áudio suportadas
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}

# ==== HELPERS ====
def _human(nbytes: int) -> str:
    u = ["B","KB","MB","GB","TB"]
    x = float(nbytes)
    for s in u:
        if x < 1024: return f"{x:.1f} {s}"
        x /= 1024
    return f"{x:.1f} PB"

def safe_remove(p):
    try:
        Path(p).unlink(missing_ok=True)
    except Exception:
        pass

def run_cmd(args:list):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return p.returncode, p.stdout, p.stderr

def ffprobe_json(path:str):
    code, out, err = run_cmd([
        "ffprobe","-v","error","-print_format","json","-show_format","-show_streams",path
    ])
    if code!=0: return {}
    try: return json.loads(out)
    except: return {}

def get_duration(path:str) -> float:
    info = ffprobe_json(path) or {}
    try:
        return float(info.get("format",{}).get("duration",0.0))
    except: return 0.0

def has_audio(path:str) -> bool:
    info = ffprobe_json(path) or {}
    for st in info.get("streams",[]):
        if st.get("codec_type")=="audio":
            return True
    return False

def _authenticate_drive():
    """Autentica com Google Drive API."""
    try:
        if not GOOGLE_DRIVE_AVAILABLE:
            raise ImportError("Google Drive API não disponível")
            
        SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
        creds = None
        
        # Token file
        token_file = Path.cwd() / "token.pickle"
        
        if token_file.exists():
            with open(token_file, 'rb') as token:
                import pickle
                creds = pickle.load(token)
        
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    'credentials.json', SCOPES)
                creds = flow.run_local_server(port=0)
            
            # Save credentials
            with open(token_file, 'wb') as token:
                import pickle
                pickle.dump(creds, token)
        
        service = build('drive', 'v3', credentials=creds)
        return service
        
    except Exception as e:
        print(f"❌ Erro na autenticação do Google Drive: {e}")
        return None

def _download_assets_from_drive(folder_id: str, local_dir: Path) -> List[Path]:
    """Baixa todos os arquivos de áudio da pasta do Google Drive."""
    print(f"🔐 Conectando ao Google Drive...")
    service = _authenticate_drive()
    if not service:
        raise RuntimeError("Falha na autenticação do Google Drive")
    
    print(f"📁 Listando arquivos da pasta {folder_id}...")
    try:
        results = service.files().list(
            q=f"'{folder_id}' in parents and trashed=false",
            fields="files(id,name,mimeType,size)"
        ).execute()
        
        files = results.get('files', [])
        audio_files = []
        
        for file in files:
            name = file.get('name', '')
            file_id = file.get('id', '')
            mime_type = file.get('mimeType', '')
            size = int(file.get('size', 0))
            
            # Verifica se é arquivo de áudio
            if any(name.lower().endswith(ext) for ext in AUDIO_EXTS):
                audio_files.append({
                    'id': file_id,
                    'name': name,
                    'size': size,
                    'mimeType': mime_type
                })
        
        if not audio_files:
            raise RuntimeError("Nenhum arquivo de áudio encontrado na pasta")
        
        print(f"🎵 Encontrados {len(audio_files)} arquivos de áudio:")
        for af in audio_files:
            print(f"   - {af['name']} ({_human(af['size'])})")
        
        # Baixa os arquivos
        downloaded_files = []
        for i, af in enumerate(audio_files, 1):
            local_path = local_dir / af['name']
            print(f"📥 Baixando {i}/{len(audio_files)}: {af['name']}...")
            
            try:
                request = service.files().get_media(fileId=af['id'])
                with open(local_path, 'wb') as fh:
                    downloader = MediaIoBaseDownload(fh, request)
                    done = False
                    while done is False:
                        status, done = downloader.next_chunk()
                        if status:
                            print(f"   Progresso: {int(status.progress() * 100)}%")
                
                if local_path.exists() and local_path.stat().st_size > 0:
                    downloaded_files.append(local_path)
                    print(f"   ✅ Baixado: {_human(local_path.stat().st_size)}")
                else:
                    print(f"   ❌ Falha no download")
                    
            except Exception as e:
                print(f"   ❌ Erro ao baixar {af['name']}: {e}")
        
        return downloaded_files
        
    except Exception as e:
        print(f"❌ Erro ao acessar pasta do Google Drive: {e}")
        return []

def _colab_upload(prompt="Faça upload do arquivo…") -> Path|None:
    print("💡 Upload não disponível no Windows local.")
    print("📁 Coloque o arquivo manualmente na pasta apropriada e rode de novo.")
    print(f"   - Teaser: {OUTPUTS_DIR}")
    print(f"   - BGM: {ASSETS_DIR}")
    return None

def _search_first(root: Path, exts=(".wav",".mp3",".m4a",".aac",".flac",".ogg")) -> Path|None:
    if not root or not root.exists(): return None
    for ext in exts:
        for p in sorted(root.rglob(f"*{ext}")):
            if p.is_file() and p.stat().st_size>0:
                return p
    return None

def _search_teaser_candidates() -> Path|None:
    names = [
        "teaser_final_llm.mp4","teaser_final.mp4",
        "final_turbo_loudnorm.mp4","final_turbo.mp4"
    ]
    # 1) OUTPUTS_DIR
    for nm in names:
        p = OUTPUTS_DIR / nm
        if p.is_file() and p.stat().st_size>0: return p
    # 2) _output
    out_alt = WORKSPACE_DIR / "_output"
    if out_alt.exists():
        for nm in names:
            p = out_alt / nm
            if p.is_file() and p.stat().st_size>0: return p
        cand = sorted(out_alt.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True)
        if cand: return cand[0]
    # 3) mais novo em OUTPUTS_DIR
    cand = sorted(OUTPUTS_DIR.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True)
    return cand[0] if cand else None

def _find_best_bgm_for_duration(target_duration: float, assets_dir: Path) -> Optional[Path]:
    """Encontra a melhor faixa de BGM para a duração do teaser."""
    if not assets_dir.exists():
        return None
    
    # Lista todos os arquivos de áudio
    audio_files = []
    for ext in AUDIO_EXTS:
        for file_path in assets_dir.glob(f"*{ext}"):
            if file_path.is_file() and file_path.stat().st_size > 0:
                duration = get_duration(str(file_path))
                if duration > 0:
                    audio_files.append((file_path, duration))
    
    if not audio_files:
        return None
    
    print(f"🎵 Analisando {len(audio_files)} faixas de áudio:")
    for file_path, duration in audio_files:
        print(f"   - {file_path.name}: {_fmt_hms(duration)}")
    
    # Ordena por duração (maior primeiro)
    audio_files.sort(key=lambda x: x[1], reverse=True)
    
    # Encontra a faixa mais adequada
    best_file = None
    best_duration = 0.0
    
    for file_path, duration in audio_files:
        if duration >= target_duration:
            # Se tem duração suficiente, pega a menor que atende
            if best_file is None or duration < best_duration:
                best_file = file_path
                best_duration = duration
        elif best_file is None:
            # Se nenhuma atende, pega a maior disponível
            best_file = file_path
            best_duration = duration
    
    if best_file:
        print(f"🎯 Faixa selecionada: {best_file.name} ({_fmt_hms(best_duration)})")
        if best_duration < target_duration:
            print(f"   ⚠️ Duração menor que o teaser - será feito loop")
        else:
            print(f"   ✅ Duração adequada para o teaser")
    
    return best_file

def _search_bgm(asset_dir_name: str) -> Path|None:
    """Busca BGM local (fallback)."""
    roots = []
    d = WORKSPACE_DIR/asset_dir_name
    roots += [d, d/"_assets", d/"assets", WORKSPACE_DIR/"_assets", OUTPUTS_DIR/"_assets"]
    for r in roots:
        p = _search_first(r)
        if p: return p
    return None

def _fmt_hms(sec: float) -> str:
    sec = max(0.0,float(sec)); m=int(sec//60); s=int(round(sec%60))
    return f"{m:02d}:{s:02d}"

def run_ffmpeg_with_progress(cmd_args:list, total_duration:float, step_label:str, log_path:Path):
    # grava stderr completo pra log e mostra progresso resumido
    with open(log_path, "w", encoding="utf-8") as logf:
        args = list(cmd_args) + ["-progress","pipe:2","-nostats","-hide_banner"]
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        last = time.time(); out_time = 0.0; speed=None

        def _parse_out_time(line:str):
            if line.startswith("out_time_ms="):
                try: return float(line.split("=",1)[1])/1e6
                except: return 0.0
            if line.startswith("out_time="):
                try:
                    _, v = line.split("=",1)
                    hh,mm,ss = v.strip().split(":")
                    return int(hh)*3600 + int(mm)*60 + float(ss)
                except: return 0.0
            return None

        while True:
            ln = p.stderr.readline()
            if ln:
                logf.write(ln)
                logf.flush()
                ln2 = ln.strip()
                val = _parse_out_time(ln2)
                if val is not None: out_time = max(out_time, val)
                elif ln2.startswith("speed="): speed = ln2.split("=",1)[1].strip()
                now=time.time()
                if now-last>=1.0:
                    done = min(1.0, out_time/max(0.001,total_duration))
                    sp  = float(speed[:-1]) if speed and speed.endswith("x") else 1.0
                    eta = (total_duration-out_time)/max(0.01, sp)
                    print(f"[{step_label}] {done*100:5.1f}% | out_time={out_time:6.2f}s | ETA≈{_fmt_hms(eta)} | speed={speed or '-'}")
                    last=now
            else:
                if p.poll() is not None: break
                time.sleep(0.05)
        _, _ = p.communicate()
        return p.returncode

# ==== MERGE FUN ====
def merge_bgm_with_teaser(asset_dir_name: str = "assets",
                          out_dir: Path = OUTPUTS_DIR,
                          out_name: str = OUT_NAME):
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "9c_bgm_merge.log"

    # 1) Busca o teaser
    teaser = _search_teaser_candidates()
    if not teaser:
        print("❌ Teaser não encontrado em outputs/_output.")
        up = _colab_upload("Envie o TEASER (.mp4) para mesclar o BGM:")
        if not up:
            raise RuntimeError("Teaser ausente. Suba um .mp4 e rode novamente.")
        teaser = up
    print(f"🎬 Teaser: {teaser}  ({_human(teaser.stat().st_size)})")

    # 2) Verifica duração do teaser
    vdur = get_duration(str(teaser)) or 0.0
    if vdur <= 0.1:
        raise RuntimeError("Não consegui ler a duração do teaser.")
    print(f"⏱️ Duração do teaser: {_fmt_hms(vdur)}")

    # 3) Verifica assets locais primeiro, baixa do Google Drive se necessário
    assets_dir = WORKSPACE_DIR / asset_dir_name
    assets_dir.mkdir(parents=True, exist_ok=True)
    
    # Verifica se já existem arquivos de áudio locais
    local_audio_files = [f for f in assets_dir.iterdir() 
                        if f.is_file() and any(f.name.lower().endswith(ext) for ext in AUDIO_EXTS)]
    
    if local_audio_files:
        print(f"📁 Usando assets locais em: {assets_dir}")
        print(f"✅ Encontrados {len(local_audio_files)} arquivos de áudio locais:")
        for af in local_audio_files:
            print(f"   - {af.name}")
    else:
        print(f"📥 Baixando assets de áudio do Google Drive...")
        downloaded_files = _download_assets_from_drive(DRIVE_FOLDER_ID, assets_dir)
        if not downloaded_files:
            raise RuntimeError("Falha ao baixar assets de áudio do Google Drive")
        print(f"✅ {len(downloaded_files)} arquivos baixados com sucesso")

    # 4) Escolhe a melhor faixa de BGM
    bgm = _find_best_bgm_for_duration(vdur, assets_dir)
    if not bgm:
        print(f"❌ Nenhuma faixa de áudio encontrada em '{assets_dir}'")
        up = _colab_upload("Envie o ÁUDIO (wav/mp3/m4a/aac/flac/ogg):")
        if not up:
            raise RuntimeError("Áudio ausente. Suba um arquivo de áudio e rode novamente.")
        bgm = up
    print(f"🎵 BGM selecionado: {bgm}  ({_human(bgm.stat().st_size)})")

    # 5) Verifica se o teaser tem áudio
    has_vocals = has_audio(str(teaser))
    print("🔊 Teaser tem áudio:", "sim" if has_vocals else "não")

    out_path = out_dir/out_name
    safe_remove(out_path)

    # 6) Configura loop BGM se precisar
    mdur = get_duration(str(bgm)) or 0.0
    stream_loop = []
    if mdur < vdur - 0.25:
        stream_loop = ["-stream_loop","-1"]
        print(f"🔁 Loopando BGM (duração música {_fmt_hms(mdur)} < teaser {_fmt_hms(vdur)})")

    # 7) Volume base do BGM (-5 dB)
    bgm_vol = 10**(BGM_DB/20.0)

    # 8) Fade-out garantido no BGM (ajusta se vídeo for muito curto)
    fade_d = min(FADE_OUT_SECS, vdur)
    fade_st = max(0.0, vdur - fade_d)
    print(f"🎚️ Fade-out do BGM: {_fmt_hms(fade_st)} → {_fmt_hms(vdur)} (duração: {_fmt_hms(fade_d)})")

    # 9) Filtro: BGM em −5 dB + fade-out garantido; amix com o áudio original do teaser
    parts = []
    parts.append(
        f"[1:a]atrim=start={max(0.0,MUSIC_OFFSET_SEC):.6f}:duration={vdur:.6f},"
        f"asetpts=PTS-STARTPTS,aresample={AUDIO_SR},aformat=channel_layouts=stereo,"
        f"volume={bgm_vol:.6f},afade=t=out:st={fade_st:.6f}:d={fade_d:.6f}[bgm]"
    )
    if has_vocals:
        parts.append(
            f"[0:a]atrim=start=0:duration={vdur:.6f},"
            f"asetpts=PTS-STARTPTS,aresample={AUDIO_SR},aformat=channel_layouts=stereo[voc]"
        )
        parts.append(f"[bgm][voc]amix=inputs=2:normalize=0:duration=first[outa]")
        final_audio_label = "[outa]"
    else:
        final_audio_label = "[bgm]"
    filter_complex = ";".join(parts)

    cmd = [
        "ffmpeg","-y",
        "-i", str(teaser),
        *stream_loop, "-i", str(bgm),
        "-filter_complex", filter_complex,
        "-map","0:v:0","-map", final_audio_label,
        "-shortest",
        "-c:v","copy",
        "-c:a","aac","-b:a",AUDIO_BR,
        "-movflags","+faststart",
        str(out_path)
    ]
    
    print("🚧 Mesclando BGM com teaser...")
    print(f"   📊 Configurações:")
    print(f"      - BGM: {bgm.name}")
    print(f"      - Volume BGM: {BGM_DB} dB")
    print(f"      - Fade-out: {_fmt_hms(fade_st)} → {_fmt_hms(vdur)}")
    print(f"      - Loop: {'Sim' if stream_loop else 'Não'}")
    print(f"      - Áudio original: {'Preservado' if has_vocals else 'Não há'}")
    
    rc = run_ffmpeg_with_progress(cmd, total_duration=vdur, step_label="mux bgm (−5 dB + fade)", log_path=log_path)
    if rc != 0:
        raise RuntimeError(f"FFmpeg falhou na mesclagem do BGM. Consulte o log: {log_path}")

    print(f"✅ Pronto: {out_path}  ({_human(out_path.stat().st_size)})")
    print(f"📝 Log detalhado: {log_path}")
    print(f"🎬 Teaser com BGM finalizado com sucesso!")
    return out_path

def _choose_best_audio_track(audio_files: List[Path], target_duration: float) -> Optional[Path]:
    """Escolhe a melhor faixa de áudio baseada na duração do teaser."""
    if not audio_files:
        return None
    
    # Ordena por duração (mais próxima da duração do teaser)
    audio_with_duration = []
    for audio_file in audio_files:
        try:
            duration = get_duration(str(audio_file))
            if duration:
                audio_with_duration.append((audio_file, duration))
        except Exception:
            continue
    
    if not audio_with_duration:
        return None
    
    # Escolhe a faixa com duração >= target_duration mais próxima
    suitable_tracks = [(f, d) for f, d in audio_with_duration if d >= target_duration]
    
    if suitable_tracks:
        # Ordena por duração (menor diferença)
        suitable_tracks.sort(key=lambda x: abs(x[1] - target_duration))
        return suitable_tracks[0][0]
    else:
        # Se nenhuma faixa é longa o suficiente, pega a mais longa
        audio_with_duration.sort(key=lambda x: x[1], reverse=True)
        return audio_with_duration[0][0]

def _merge_bgm_with_teaser(teaser_path: Path, bgm_path: Path, out_path: Path, vdur: float) -> Path:
    """Mescla BGM com teaser usando as configurações do bloco original."""
    # Configurações do bloco original
    BGM_DB = -5.0
    FADE_OUT_SECS = 3.0
    MUSIC_OFFSET_SEC = 0.0
    
    log_path = out_path.parent / "9c_bgm_merge.log"
    
    # Verifica se o teaser tem áudio
    try:
        # Tenta usar ffprobe para verificar streams
        import subprocess
        result = subprocess.run([
            "ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", str(teaser_path)
        ], capture_output=True, text=True)
        if result.returncode == 0:
            import json
            data = json.loads(result.stdout)
            has_vocals = any(stream.get("codec_type") == "audio" for stream in data.get("streams", []))
        else:
            has_vocals = False
    except Exception:
        has_vocals = False
    
    # Obtém duração do BGM
    mdur = get_duration(str(bgm_path))
    if not mdur:
        raise RuntimeError(f"Não foi possível obter duração do BGM: {bgm_path}")
    
    # Configura loop se necessário
    stream_loop = []
    if mdur < vdur:
        stream_loop = ["-stream_loop", "-1"]
        print(f"🔁 Loopando BGM (duração música {_fmt_hms(mdur)} < teaser {_fmt_hms(vdur)})")
    
    # Volume base do BGM (-5 dB)
    bgm_vol = 10**(BGM_DB/20.0)
    
    # Fade-out garantido no BGM
    fade_d = min(FADE_OUT_SECS, vdur)
    fade_st = max(0.0, vdur - fade_d)
    print(f"🎚️ Fade-out do BGM: {_fmt_hms(fade_st)} → {_fmt_hms(vdur)} (duração: {_fmt_hms(fade_d)})")
    
    # Filtro: BGM em −5 dB + fade-out garantido; amix com o áudio original do teaser
    parts = []
    parts.append(
        f"[1:a]atrim=start={max(0.0,MUSIC_OFFSET_SEC):.6f}:duration={vdur:.6f},"
        f"asetpts=PTS-STARTPTS,aresample={AUDIO_SR},aformat=channel_layouts=stereo,"
        f"volume={bgm_vol:.6f},afade=t=out:st={fade_st:.6f}:d={fade_d:.6f}[bgm]"
    )
    if has_vocals:
        parts.append(
            f"[0:a]atrim=start=0:duration={vdur:.6f},"
            f"asetpts=PTS-STARTPTS,aresample={AUDIO_SR},aformat=channel_layouts=stereo[voc]"
        )
        parts.append(f"[bgm][voc]amix=inputs=2:normalize=0:duration=first[outa]")
        final_audio_label = "[outa]"
    else:
        final_audio_label = "[bgm]"
    filter_complex = ";".join(parts)
    
    cmd = [
        "ffmpeg", "-y",
        "-i", str(teaser_path),
        *stream_loop, "-i", str(bgm_path),
        "-filter_complex", filter_complex,
        "-map", "0:v:0", "-map", final_audio_label,
        "-shortest",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", AUDIO_BR,
        "-movflags", "+faststart",
        str(out_path)
    ]
    
    print("🚧 Mesclando BGM com teaser...")
    print(f"   📊 Configurações:")
    print(f"      - BGM: {bgm_path.name}")
    print(f"      - Volume BGM: {BGM_DB} dB")
    print(f"      - Fade-out: {_fmt_hms(fade_st)} → {_fmt_hms(vdur)}")
    print(f"      - Loop: {'Sim' if stream_loop else 'Não'}")
    print(f"      - Áudio original: {'Preservado' if has_vocals else 'Não há'}")
    
    rc = run_ffmpeg_with_progress(cmd, total_duration=vdur, step_label="mux bgm (−5 dB + fade)", log_path=log_path)
    if rc != 0:
        raise RuntimeError(f"FFmpeg falhou na mesclagem do BGM. Consulte o log: {log_path}")
    
    print(f"✅ Pronto: {out_path}  ({_human(out_path.stat().st_size)})")
    print(f"📝 Log detalhado: {log_path}")
    print(f"🎬 Teaser com BGM finalizado com sucesso!")
    return out_path

def merge_bgm_with_teaser_from_drive(drive_folder_id: str, outputs_dir: Path, out_name: str) -> Path:
    """Versão que baixa assets do Google Drive e mescla com teaser(s)."""
    
    # Verifica quais teasers existem
    teaser_llm = OUTPUTS_DIR / "teaser_final_llm.mp4"
    teaser_normal = OUTPUTS_DIR / "teaser_final.mp4"
    
    teasers_to_process = []
    if teaser_llm.exists():
        teasers_to_process.append(("LLM", teaser_llm))
    if teaser_normal.exists():
        teasers_to_process.append(("Normal", teaser_normal))
    
    if not teasers_to_process:
        raise FileNotFoundError("Nenhum teaser encontrado. Execute o Bloco 9 primeiro.")
    
    print(f"🎬 Encontrados {len(teasers_to_process)} teaser(s) para processar:")
    for name, path in teasers_to_process:
        print(f"   - {name}: {path.name}")
    
    # Verifica se já existem assets locais
    audio_files = []
    if ASSETS_DIR.exists() and any(ASSETS_DIR.glob("*")):
        print(f"📁 Verificando assets locais em: {ASSETS_DIR}")
        local_audio_files = [f for f in ASSETS_DIR.iterdir() 
                           if f.is_file() and any(f.name.lower().endswith(ext) for ext in AUDIO_EXTS)]
        
        if local_audio_files:
            print(f"✅ Encontrados {len(local_audio_files)} arquivos de áudio locais:")
            for af in local_audio_files:
                print(f"   - {af.name}")
            audio_files = local_audio_files
        else:
            print("❌ Pasta de assets existe mas não contém arquivos de áudio")
    
    # Se não encontrou assets locais, baixa do Google Drive
    if not audio_files:
        print(f"📥 Baixando assets de áudio do Google Drive...")
        audio_files = _download_assets_from_drive(drive_folder_id, ASSETS_DIR)
        
        if not audio_files:
            raise RuntimeError("Nenhum arquivo de áudio baixado do Google Drive")
    else:
        print(f"🚀 Usando assets locais - pulando download!")
    
    # Processa cada teaser
    results = []
    for teaser_name, teaser_path in teasers_to_process:
        print(f"\n🎬 Processando teaser {teaser_name}...")
        
        # Obtém duração do teaser
        vdur = get_duration(str(teaser_path))
        if not vdur:
            print(f"⚠️ Não foi possível obter duração do {teaser_name}, pulando...")
            continue
        
        print(f"⏱️ Duração do {teaser_name}: {_fmt_hms(vdur)}")
        
        # Escolhe a melhor faixa para este teaser específico
        best_bgm = _choose_best_audio_track(audio_files, vdur)
        if not best_bgm:
            print(f"⚠️ Nenhuma faixa adequada para {teaser_name}, pulando...")
            continue
        
        print(f"🎵 Faixa escolhida para {teaser_name}: {best_bgm.name}")
        
        # Cria nome de saída específico
        if teaser_name == "LLM":
            out_path = outputs_dir / "teaser_llm_with_bgm.mp4"
        else:
            out_path = outputs_dir / "teaser_normal_with_bgm.mp4"
        
        # Mescla com o teaser
        try:
            result_path = _merge_bgm_with_teaser(teaser_path, best_bgm, out_path, vdur)
            results.append((teaser_name, result_path))
            print(f"✅ {teaser_name} processado: {result_path.name}")
        except Exception as e:
            print(f"❌ Erro ao processar {teaser_name}: {e}")
    
    if not results:
        raise RuntimeError("Nenhum teaser foi processado com sucesso")
    
    # Retorna o primeiro resultado (ou o LLM se disponível)
    llm_result = next((r for n, r in results if n == "LLM"), None)
    return llm_result if llm_result else results[0][1]

# === Execute ===
try:
    # Usa Google Drive diretamente em vez de pasta local
    out = merge_bgm_with_teaser_from_drive(DRIVE_FOLDER_ID, OUTPUTS_DIR, OUT_NAME)
    print("Saída:", out)
except Exception as e:
    print("❌ Erro:", e)
