#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎥 Super Editor - Utilitários de Vídeo
======================================

Funções utilitárias para processamento de vídeo.
"""

import os
import subprocess
from pathlib import Path
from functools import lru_cache
from typing import List, Dict, Tuple, Optional

# Flags padrão (FFMPEG) — silencioso e não interativo
FF_BASE = ["-hide_banner", "-loglevel", "error"]
FF_NOPROMPT = ["-nostdin"]

# Flags p/ FFPROBE (⚠️ não usar -nostdin no ffprobe!)
FFPROBE_BASE = ["-hide_banner", "-loglevel", "error"]

def run_cmd(cmd: List[str], check: bool = False, capture: bool = True, timeout: Optional[int] = None) -> Tuple[int, str, str]:
    """
    Executa um comando.
    - capture=True  -> retorna (code, stdout, stderr)
    - capture=False -> retorna (code, "", ""), deixando a saída ir para o console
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
        cmd = ["ffprobe"] + FFPROBE_BASE + [
            "-v", "quiet", "-show_entries", "format=duration",
            "-of", "csv=p=0", video_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=30)
        if code == 0 and out.strip():
            return float(out.strip())
    except Exception:
        pass
    return 0.0

def get_video_resolution(video_path: str) -> Tuple[int, int]:
    """Obtém resolução do vídeo (largura, altura)."""
    try:
        cmd = ["ffprobe"] + FFPROBE_BASE + [
            "-v", "quiet", "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "csv=p=0", video_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=30)
        if code == 0 and out.strip():
            parts = out.strip().split(',')
            if len(parts) >= 2:
                return int(parts[0]), int(parts[1])
    except Exception:
        pass
    return 0, 0

def get_video_info(video_path: str) -> Dict[str, any]:
    """Obtém informações completas do vídeo."""
    duration = get_video_duration(video_path)
    width, height = get_video_resolution(video_path)
    
    return {
        "duration": duration,
        "width": width,
        "height": height,
        "resolution": f"{width}x{height}" if width and height else "Unknown"
    }

def ffprobe_streams(file_path: str) -> Dict[str, Optional[Dict]]:
    """Obtém informações dos streams do arquivo."""
    try:
        cmd = ["ffprobe"] + FFPROBE_BASE + [
            "-v", "quiet", "-print_format", "json",
            "-show_streams", file_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=30)
        if code == 0:
            import json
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
                         dur: Optional[float] = None, sr: int = 16000) -> bool:
    """Extrai segmento de áudio do vídeo."""
    try:
        cmd = ["ffmpeg"] + FF_BASE + FF_NOPROMPT + ["-y"]
        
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

def cut_video_segment(input_path: str, output_path: str, start: float, 
                     duration: float, resolution: str = "1920x1080") -> bool:
    """Corta um segmento de vídeo."""
    try:
        cmd = ["ffmpeg"] + FF_BASE + FF_NOPROMPT + ["-y",
            "-i", input_path,
            "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
            "-an",  # Remove áudio
            "-map", "0:v:0",
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-r", "30",  # Força 30fps
            "-vf", f"scale={resolution}:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black",
            "-movflags", "+faststart",
            output_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=300)
        return code == 0
    except Exception:
        return False

def concat_videos(input_files: List[str], output_path: str) -> bool:
    """Concatena vídeos usando FFmpeg."""
    try:
        # Cria lista de arquivos para concat
        list_file = str(Path(output_path).parent / "_concat_list.txt")
        with open(list_file, 'w') as f:
            for file_path in input_files:
                f.write(f"file '{file_path}'\n")
        
        cmd = [
            "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
            "-f", "concat", "-safe", "0", "-i", list_file,
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            output_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=300)
        safe_remove(list_file)
        return code == 0
        
    except Exception:
        return False

def apply_crossfade(video_files: List[str], output_path: str, 
                   crossfade_duration: float = 0.5) -> bool:
    """Aplica crossfade entre vídeos."""
    try:
        if len(video_files) < 2:
            return concat_videos(video_files, output_path)
        
        cmd = ["ffmpeg"] + FF_BASE + FF_NOPROMPT + ["-y"]
        for file_path in video_files:
            cmd += ["-i", file_path]
        
        # Cria filtro de crossfade
        filters = []
        for i in range(len(video_files)):
            filters.append(f"[{i}:v]setpts=PTS-STARTPTS[v{i}]")
        
        # Aplica crossfade em cadeia
        for i in range(1, len(video_files)):
            if i == 1:
                filters.append(f"[v0][v1]xfade=transition=fade:duration={crossfade_duration:.3f}[vx1]")
            else:
                filters.append(f"[vx{i-1}][v{i}]xfade=transition=fade:duration={crossfade_duration:.3f}[vx{i}]")
        
        filter_complex = ";".join(filters)
        final_output = f"[vx{len(video_files)-1}]"
        
        cmd += [
            "-filter_complex", filter_complex,
            "-map", final_output,
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            output_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=600)
        return code == 0
        
    except Exception:
        return False
