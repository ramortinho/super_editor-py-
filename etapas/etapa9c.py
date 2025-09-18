#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎵 Etapa 9C - Mesclar BGM com Teaser
====================================

Mescla música de fundo (BGM) com o teaser final.
- Acessa pasta do Google Drive com assets de áudio
- Baixa arquivos de áudio disponíveis
- Escolhe a faixa mais adequada para a duração do teaser
- Mescla com fade-out garantido para sincronizar com o vídeo
- Preserva áudio original do teaser se existir
"""

import os
import json
import time
import subprocess
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from core.base import BaseEtapa
from utils.general import run_cmd, safe_remove, get_video_duration

# Flags FFmpeg
FF_BASE = ["-hide_banner", "-loglevel", "error"]
FF_NOPROMPT = ["-nostdin"]

def get_duration(path: str) -> float:
    """Obtém duração de arquivo de mídia."""
    return get_video_duration(path)

def has_audio(path: str) -> bool:
    """Verifica se arquivo tem stream de áudio."""
    try:
        cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", path]
        code, out, err = run_cmd(cmd, timeout=30)
        if code == 0:
            import json
            data = json.loads(out)
            return any(stream.get("codec_type") == "audio" for stream in data.get("streams", []))
    except Exception:
        pass
    return False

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

@dataclass
class BGMConfig:
    """Configurações para mesclagem de BGM."""
    drive_folder_id: str = "1Q18LGXn1g7ANjcS5UGdwGzISjNsOCw2g"
    bgm_db: float = -5.0  # Atenuação do BGM (dB)
    fade_out_secs: float = 6.0  # Fade-out do BGM nos últimos N segundos
    music_offset_sec: float = 0.0  # Início do BGM
    audio_sr: int = 48000
    audio_ch: int = 2
    audio_br: str = "192k"
    output_name: str = "teaser_final_with_bgm.mp4"

class BGMStatus(Enum):
    """Status da mesclagem de BGM."""
    PENDING = "pending"
    DOWNLOADING = "downloading"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class BGMResult:
    """Resultado da mesclagem de BGM."""
    status: BGMStatus
    output_path: str
    bgm_file: str
    teaser_duration: float
    bgm_duration: float
    processing_time: float
    file_size: int
    error_message: str = ""

class BGMGenerator:
    """Gerador de BGM para teaser."""
    
    def __init__(self, workspace_root: Path, config: BGMConfig = None):
        self.workspace_root = workspace_root
        self.outputs_dir = workspace_root / "outputs"
        self.assets_dir = workspace_root / "assets"
        self.config = config or BGMConfig()
        
        # Cria diretórios
        self.outputs_dir.mkdir(exist_ok=True)
        self.assets_dir.mkdir(exist_ok=True)
        
        # Extensões de áudio suportadas
        self.audio_exts = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
    
    def merge_bgm_with_teaser(self, teaser_path: str) -> BGMResult:
        """Mescla BGM com o teaser."""
        start_time = time.time()
        
        try:
            print("🎵 Iniciando mesclagem de BGM...")
            
            # 1. Verifica se o teaser existe
            if not Path(teaser_path).exists():
                return BGMResult(
                    status=BGMStatus.FAILED,
                    output_path="",
                    bgm_file="",
                    teaser_duration=0.0,
                    bgm_duration=0.0,
                    processing_time=0.0,
                    file_size=0,
                    error_message="Teaser não encontrado"
                )
            
            # 2. Obtém duração do teaser
            teaser_duration = get_duration(teaser_path)
            if teaser_duration <= 0:
                return BGMResult(
                    status=BGMStatus.FAILED,
                    output_path="",
                    bgm_file="",
                    teaser_duration=0.0,
                    bgm_duration=0.0,
                    processing_time=0.0,
                    file_size=0,
                    error_message="Não foi possível obter duração do teaser"
                )
            
            print(f"⏱️ Duração do teaser: {self._format_duration(teaser_duration)}")
            
            # 3. Baixa ou usa assets locais
            audio_files = self._get_audio_assets()
            if not audio_files:
                return BGMResult(
                    status=BGMStatus.FAILED,
                    output_path="",
                    bgm_file="",
                    teaser_duration=teaser_duration,
                    bgm_duration=0.0,
                    processing_time=0.0,
                    file_size=0,
                    error_message="Nenhum arquivo de áudio encontrado"
                )
            
            # 4. Escolhe a melhor faixa de BGM
            best_bgm = self._choose_best_bgm(audio_files, teaser_duration)
            if not best_bgm:
                return BGMResult(
                    status=BGMStatus.FAILED,
                    output_path="",
                    bgm_file="",
                    teaser_duration=teaser_duration,
                    bgm_duration=0.0,
                    processing_time=0.0,
                    file_size=0,
                    error_message="Nenhuma faixa de BGM adequada encontrada"
                )
            
            print(f"🎵 BGM selecionado: {best_bgm.name}")
            
            # 5. Mescla BGM com teaser
            output_path = str(self.outputs_dir / self.config.output_name)
            success = self._merge_audio_tracks(teaser_path, str(best_bgm), output_path, teaser_duration)
            
            processing_time = time.time() - start_time
            
            if success and Path(output_path).exists():
                file_size = Path(output_path).stat().st_size
                bgm_duration = get_duration(str(best_bgm))
                
                return BGMResult(
                    status=BGMStatus.COMPLETED,
                    output_path=output_path,
                    bgm_file=str(best_bgm),
                    teaser_duration=teaser_duration,
                    bgm_duration=bgm_duration,
                    processing_time=processing_time,
                    file_size=file_size
                )
            else:
                return BGMResult(
                    status=BGMStatus.FAILED,
                    output_path="",
                    bgm_file=str(best_bgm),
                    teaser_duration=teaser_duration,
                    bgm_duration=0.0,
                    processing_time=processing_time,
                    file_size=0,
                    error_message="Falha na mesclagem de áudio"
                )
                
        except Exception as e:
            processing_time = time.time() - start_time
            return BGMResult(
                status=BGMStatus.FAILED,
                output_path="",
                bgm_file="",
                teaser_duration=0.0,
                bgm_duration=0.0,
                processing_time=processing_time,
                file_size=0,
                error_message=str(e)
            )
    
    def _get_audio_assets(self) -> List[Path]:
        """Obtém arquivos de áudio (locais ou do Google Drive)."""
        # Verifica assets locais primeiro
        local_files = []
        for ext in self.audio_exts:
            local_files.extend(self.assets_dir.glob(f"*{ext}"))
        
        if local_files:
            print(f"📁 Usando {len(local_files)} arquivos de áudio locais")
            return local_files
        
        # Baixa do Google Drive se não há arquivos locais
        print("📥 Baixando assets de áudio do Google Drive...")
        return self._download_assets_from_drive()
    
    def _download_assets_from_drive(self) -> List[Path]:
        """Baixa arquivos de áudio do Google Drive."""
        if not GOOGLE_DRIVE_AVAILABLE:
            print("❌ Google Drive API não disponível")
            return []
        
        try:
            service = self._authenticate_drive()
            if not service:
                print("❌ Falha na autenticação do Google Drive")
                return []
            
            print(f"📁 Listando arquivos da pasta {self.config.drive_folder_id}...")
            results = service.files().list(
                q=f"'{self.config.drive_folder_id}' in parents and trashed=false",
                fields="files(id,name,mimeType,size)"
            ).execute()
            
            files = results.get('files', [])
            audio_files = []
            
            for file in files:
                name = file.get('name', '')
                if any(name.lower().endswith(ext) for ext in self.audio_exts):
                    audio_files.append({
                        'id': file.get('id', ''),
                        'name': name,
                        'size': int(file.get('size', 0))
                    })
            
            if not audio_files:
                print("❌ Nenhum arquivo de áudio encontrado na pasta")
                return []
            
            print(f"🎵 Encontrados {len(audio_files)} arquivos de áudio:")
            for af in audio_files:
                print(f"   - {af['name']} ({self._format_size(af['size'])})")
            
            # Baixa os arquivos
            downloaded_files = []
            for i, af in enumerate(audio_files, 1):
                local_path = self.assets_dir / af['name']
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
                        print(f"   ✅ Baixado: {self._format_size(local_path.stat().st_size)}")
                    else:
                        print(f"   ❌ Falha no download")
                        
                except Exception as e:
                    print(f"   ❌ Erro ao baixar {af['name']}: {e}")
            
            return downloaded_files
            
        except Exception as e:
            print(f"❌ Erro ao acessar Google Drive: {e}")
            return []
    
    def _authenticate_drive(self):
        """Autentica com Google Drive API."""
        try:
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
    
    def _choose_best_bgm(self, audio_files: List[Path], target_duration: float) -> Optional[Path]:
        """Escolhe a melhor faixa de BGM para a duração do teaser."""
        if not audio_files:
            return None
        
        # Obtém durações
        audio_with_duration = []
        for audio_file in audio_files:
            duration = get_duration(str(audio_file))
            if duration > 0:
                audio_with_duration.append((audio_file, duration))
        
        if not audio_with_duration:
            return None
        
        print(f"🎵 Analisando {len(audio_with_duration)} faixas de áudio:")
        for file_path, duration in audio_with_duration:
            print(f"   - {file_path.name}: {self._format_duration(duration)}")
        
        # Ordena por duração (maior primeiro)
        audio_with_duration.sort(key=lambda x: x[1], reverse=True)
        
        # Encontra a faixa mais adequada
        best_file = None
        best_duration = 0.0
        
        for file_path, duration in audio_with_duration:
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
            print(f"🎯 Faixa selecionada: {best_file.name} ({self._format_duration(best_duration)})")
            if best_duration < target_duration:
                print(f"   ⚠️ Duração menor que o teaser - será feito loop")
            else:
                print(f"   ✅ Duração adequada para o teaser")
        
        return best_file
    
    def _merge_audio_tracks(self, teaser_path: str, bgm_path: str, output_path: str, teaser_duration: float) -> bool:
        """Mescla BGM com teaser usando FFmpeg."""
        try:
            safe_remove(output_path)
            
            # Verifica se o teaser tem áudio
            has_vocals = has_audio(teaser_path)
            print(f"🔊 Teaser tem áudio: {'sim' if has_vocals else 'não'}")
            
            # Obtém duração do BGM
            bgm_duration = get_duration(bgm_path)
            if not bgm_duration:
                print("❌ Não foi possível obter duração do BGM")
                return False
            
            # Configura loop se necessário
            stream_loop = []
            if bgm_duration < teaser_duration:
                stream_loop = ["-stream_loop", "-1"]
                print(f"🔁 Loopando BGM (duração música {self._format_duration(bgm_duration)} < teaser {self._format_duration(teaser_duration)})")
            
            # Volume base do BGM (-5 dB)
            bgm_vol = 10**(self.config.bgm_db/20.0)
            
            # Fade-out garantido no BGM
            fade_d = min(self.config.fade_out_secs, teaser_duration)
            fade_st = max(0.0, teaser_duration - fade_d)
            print(f"🎚️ Fade-out do BGM: {self._format_duration(fade_st)} → {self._format_duration(teaser_duration)} (duração: {self._format_duration(fade_d)})")
            
            # Filtro: BGM em −5 dB + fade-out garantido; amix com o áudio original do teaser
            parts = []
            parts.append(
                f"[1:a]atrim=start={max(0.0, self.config.music_offset_sec):.6f}:duration={teaser_duration:.6f},"
                f"asetpts=PTS-STARTPTS,aresample={self.config.audio_sr},aformat=channel_layouts=stereo,"
                f"volume={bgm_vol:.6f},afade=t=out:st={fade_st:.6f}:d={fade_d:.6f}[bgm]"
            )
            
            if has_vocals:
                parts.append(
                    f"[0:a]atrim=start=0:duration={teaser_duration:.6f},"
                    f"asetpts=PTS-STARTPTS,aresample={self.config.audio_sr},aformat=channel_layouts=stereo[voc]"
                )
                parts.append(f"[bgm][voc]amix=inputs=2:normalize=0:duration=first[outa]")
                final_audio_label = "[outa]"
            else:
                final_audio_label = "[bgm]"
            
            filter_complex = ";".join(parts)
            
            cmd = [
                "ffmpeg", "-y",
                "-i", teaser_path,
                *stream_loop, "-i", bgm_path,
                "-filter_complex", filter_complex,
                "-map", "0:v:0", "-map", final_audio_label,
                "-shortest",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", self.config.audio_br,
                "-movflags", "+faststart",
                output_path
            ]
            
            print("🚧 Mesclando BGM com teaser...")
            print(f"   📊 Configurações:")
            print(f"      - BGM: {Path(bgm_path).name}")
            print(f"      - Volume BGM: {self.config.bgm_db} dB")
            print(f"      - Fade-out: {self._format_duration(fade_st)} → {self._format_duration(teaser_duration)}")
            print(f"      - Loop: {'Sim' if stream_loop else 'Não'}")
            print(f"      - Áudio original: {'Preservado' if has_vocals else 'Não há'}")
            
            code, out, err = run_cmd(cmd, timeout=600)
            
            if code == 0:
                print("✅ Mesclagem de BGM concluída com sucesso!")
                return True
            else:
                print(f"❌ Erro na mesclagem: {err[:200] if err else 'Erro desconhecido'}")
                return False
                
        except Exception as e:
            print(f"❌ Erro na mesclagem de áudio: {e}")
            return False
    
    def _format_duration(self, seconds: float) -> str:
        """Formata duração em MM:SS."""
        seconds = max(0.0, float(seconds))
        minutes = int(seconds // 60)
        seconds = int(round(seconds % 60))
        return f"{minutes:02d}:{seconds:02d}"
    
    def _format_size(self, bytes_size: int) -> str:
        """Formata tamanho em unidades humanas."""
        units = ["B", "KB", "MB", "GB", "TB"]
        size = float(bytes_size)
        for unit in units:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} PB"

class Etapa9C(BaseEtapa):
    """Etapa 9C: Mesclar BGM com Teaser."""
    
    def __init__(self):
        super().__init__(
            etapa_id=9.1,
            nome="Mesclar BGM com Teaser",
            descricao="Mescla música de fundo com o teaser final"
        )
        self.config = BGMConfig()
    
    def execute(self) -> bool:
        """Executa a etapa 9C."""
        print("🎵 Mesclando BGM com teaser...")
        print()
        
        # Verifica dependências
        if not self._check_dependencies():
            return False
        
        # Obtém configurações
        status = self.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        
        # Procura o teaser final
        teaser_path = workspace_root / "outputs" / "teaser_final.mp4"
        if not teaser_path.exists():
            self.print_error("Teaser final não encontrado. Execute primeiro a etapa 9.")
            return False
        
        print(f"🎬 Teaser encontrado: {teaser_path.name}")
        
        # Cria gerador de BGM
        generator = BGMGenerator(workspace_root, self.config)
        
        # Mescla BGM com teaser
        result = generator.merge_bgm_with_teaser(str(teaser_path))
        
        # Salva status
        self._save_bgm_status(status, result)
        
        if result.status == BGMStatus.COMPLETED:
            self.print_success(f"BGM mesclado com sucesso: {Path(result.output_path).name}")
            self.print_success(f"Arquivo: {result.output_path}")
            self.print_success(f"Tamanho: {generator._format_size(result.file_size)}")
            self.print_success(f"Tempo de processamento: {result.processing_time:.1f}s")
            return True
        else:
            self.print_error(f"Falha na mesclagem de BGM: {result.error_message}")
            return False
    
    def _check_dependencies(self) -> bool:
        """Verifica dependências."""
        required_keys = ["videos", "processing"]
        if not self.check_dependencies(required_keys):
            return False
        
        status = self.load_status()
        processing_status = status.get("processing", {})
        
        if not processing_status.get("teaser_available", False):
            self.print_error("Teaser não disponível. Execute primeiro a etapa 9.")
            return False
        
        return True
    
    def _save_bgm_status(self, status: Dict, result: BGMResult) -> None:
        """Salva status da mesclagem de BGM."""
        bgm_status = {
            "bgm_available": result.status == BGMStatus.COMPLETED,
            "bgm_implemented": True,
            "bgm_result": {
                "output_path": result.output_path,
                "bgm_file": result.bgm_file,
                "teaser_duration": result.teaser_duration,
                "bgm_duration": result.bgm_duration,
                "processing_time": result.processing_time,
                "file_size": result.file_size,
                "status": result.status.value,
                "error": result.error_message
            }
        }
        
        status["bgm"] = bgm_status
        self.save_status(status)
