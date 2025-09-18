#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🧱 Super Editor - Utilitários Gerais
====================================

Funções utilitárias gerais para processamento de vídeo e áudio.
"""

import os
import re
import time
import json
import subprocess
from pathlib import Path
from functools import lru_cache

# Flags padrão (FFMPEG) — silencioso e não interativo
_FF_BASE = ["-hide_banner", "-loglevel", "error"]
_FF_NOPROMPT = ["-nostdin"]

# Flags p/ FFPROBE (⚠️ não usar -nostdin no ffprobe!)
_FFPROBE_BASE = ["-hide_banner", "-loglevel", "error"]

def run_cmd(cmd, check=False, capture=True, timeout=None):
    """
    Executa um comando.
    - capture=True  -> retorna (code, stdout, stderr)
    - capture=False -> retorna (code, "", ""), deixando a saída ir para o console (útil p/ FFmpeg com -stats)
    - timeout=None  -> sem limite (recomendado para encodes longos)
    """
    try:
        if capture:
            r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, timeout=timeout, shell=False)
            return r.returncode, r.stdout, r.stderr
        else:
            r = subprocess.run(cmd, check=check, text=True, timeout=timeout, shell=False)
            return r.returncode, "", ""
    except subprocess.TimeoutExpired:
        return 124, "", "TIMEOUT"
    except Exception as e:
        return 1, "", str(e)

def format_seconds(total_seconds: float) -> str:
    """Formata segundos em HH:MM:SS"""
    total_seconds = max(0, int(total_seconds))
    h = total_seconds // 3600
    m = (total_seconds % 3600) // 60
    s = total_seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"

def human_size(nbytes: int) -> str:
    """Converte bytes para formato legível"""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if nbytes < 1024:
            return f"{nbytes:.1f} {unit}"
        nbytes /= 1024
    return f"{nbytes:.1f} PB"

def safe_remove(path: str) -> bool:
    """Remove arquivo de forma segura (não falha se não existir)."""
    try:
        if os.path.exists(path):
            os.remove(path)
        return True
    except Exception:
        return False

@lru_cache(maxsize=128)
def get_video_duration(video_path: str) -> float:
    """Obtém duração do vídeo em segundos (com cache)."""
    try:
        cmd = ["ffprobe"] + _FFPROBE_BASE + [
            "-v", "quiet", "-show_entries", "format=duration",
            "-of", "csv=p=0", video_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=30)
        if code == 0 and out.strip():
            return float(out.strip())
    except Exception:
        pass
    return 0.0

def ffprobe_streams(file_path: str) -> dict:
    """Obtém informações dos streams do arquivo."""
    try:
        cmd = ["ffprobe"] + _FFPROBE_BASE + [
            "-v", "quiet", "-print_format", "json",
            "-show_streams", file_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=30)
        if code == 0:
            data = json.loads(out)
            streams = data.get("streams", [])
            
            result = {"video": None, "audio": None}
            for stream in streams:
                if stream.get("codec_type") == "video" and result["video"] is None:
                    result["video"] = stream
                elif stream.get("codec_type") == "audio" and result["audio"] is None:
                    result["audio"] = stream
            
            return result
    except Exception:
        pass
    return {"video": None, "audio": None}

def extract_audio_segment(input_path: str, output_path: str, start: float = 0.0, 
                         dur: float = None, sr: int = 16000) -> bool:
    """Extrai segmento de áudio do vídeo."""
    try:
        cmd = ["ffmpeg"] + _FF_BASE + _FF_NOPROMPT + ["-y"]
        
        if start > 0:
            cmd += ["-ss", f"{start:.3f}"]
        
        cmd += ["-i", input_path]
        
        if dur:
            cmd += ["-t", f"{dur:.3f}"]
        
        cmd += [
            "-vn", "-ac", "1", "-ar", str(sr),
            "-c:a", "pcm_s16le", output_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=60)
        return code == 0
    except Exception:
        return False

def list_video_files(directory: Path) -> list:
    """Lista arquivos de vídeo no diretório."""
    VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".wmv", ".flv", ".webm"}
    
    video_files = []
    
    if not directory.exists():
        return video_files
    
    for file_path in directory.iterdir():
        if file_path.is_file() and file_path.suffix.lower() in VIDEO_EXTS:
            try:
                duration = get_video_duration(str(file_path))
                size = file_path.stat().st_size
                
                # Obtém resolução
                streams = ffprobe_streams(str(file_path))
                video_stream = streams.get("video", {})
                width = video_stream.get("width", 0)
                height = video_stream.get("height", 0)
                resolution = f"{width}x{height}" if width and height else "Unknown"
                
                video_files.append({
                    "name": file_path.name,
                    "path": str(file_path),
                    "duration": duration,
                    "size": size,
                    "resolution": resolution
                })
            except Exception as e:
                print(f"⚠️ Erro ao analisar {file_path.name}: {e}")
                continue
    
    # Ordena por nome
    video_files.sort(key=lambda x: x["name"])
    return video_files
