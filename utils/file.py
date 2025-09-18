#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
📁 Super Editor - Utilitários de Arquivo
========================================

Funções utilitárias para manipulação de arquivos e diretórios.
"""

import os
import shutil
from pathlib import Path
from typing import List, Dict, Optional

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
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        return True
    except Exception:
        return False

def ensure_dir(path: str) -> bool:
    """Cria diretório se não existir."""
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        return True
    except Exception:
        return False

def get_free_space_gb(path: str = None) -> float:
    """Retorna espaço livre em GB."""
    if path is None:
        path = str(Path.cwd())
    try:
        st = shutil.disk_usage(path)
        return st.free / (1024**3)
    except Exception:
        return 0.0

def log_space(msg: str = ""):
    """Log de espaço em disco."""
    free_gb = get_free_space_gb()
    print(f"[disk] livre≈{free_gb:.1f} GB {msg}")

def purge_by_prefixes(folder: str, prefixes: List[str]) -> int:
    """Remove arquivos com prefixos específicos. Retorna bytes liberados."""
    freed = 0
    try:
        for entry in os.scandir(folder):
            if not entry.is_file():
                continue
            if any(entry.name.startswith(prefix) for prefix in prefixes):
                try:
                    size = entry.stat().st_size
                    safe_remove(entry.path)
                    freed += size
                except Exception:
                    pass
    except Exception:
        pass
    
    if freed > 0:
        print(f"[clean] removidos ~{freed/1024/1024:.1f} MB em {folder}")
    
    return freed

def list_video_files(directory: Path) -> List[Dict[str, any]]:
    """Lista arquivos de vídeo no diretório."""
    from .video import get_video_info
    
    VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".wmv", ".flv", ".webm"}
    
    video_files = []
    
    if not directory.exists():
        return video_files
    
    for file_path in directory.iterdir():
        if file_path.is_file() and file_path.suffix.lower() in VIDEO_EXTS:
            try:
                info = get_video_info(str(file_path))
                size = file_path.stat().st_size
                
                video_files.append({
                    "name": file_path.name,
                    "path": str(file_path),
                    "duration": info["duration"],
                    "size": size,
                    "resolution": info["resolution"],
                    "width": info["width"],
                    "height": info["height"]
                })
            except Exception as e:
                print(f"⚠️ Erro ao analisar {file_path.name}: {e}")
                continue
    
    # Ordena por nome
    video_files.sort(key=lambda x: x["name"])
    return video_files

def find_files_by_pattern(directory: Path, pattern: str) -> List[Path]:
    """Encontra arquivos por padrão."""
    try:
        return list(directory.glob(pattern))
    except Exception:
        return []

def copy_file_safe(src: str, dst: str) -> bool:
    """Copia arquivo de forma segura."""
    try:
        shutil.copy2(src, dst)
        return True
    except Exception:
        return False

def move_file_safe(src: str, dst: str) -> bool:
    """Move arquivo de forma segura."""
    try:
        shutil.move(src, dst)
        return True
    except Exception:
        return False
