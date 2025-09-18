#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🧹 Super Editor - Utilitários de Limpeza
========================================

Funções para limpeza automática de arquivos temporários.
"""

import os
import glob
from pathlib import Path
from typing import List, Optional

def cleanup_temp_files(workspace_root: Path, patterns: List[str] = None) -> int:
    """
    Remove arquivos temporários do workspace.
    
    Args:
        workspace_root: Diretório raiz do workspace
        patterns: Lista de padrões de arquivos para remover
        
    Returns:
        Número de arquivos removidos
    """
    if patterns is None:
        patterns = [
            "_teaser_v_*.mp4",
            "_teaser_*.mp4", 
            "_temp_*.wav",
            "_temp_*.mp4",
            "_concat_list.txt",
            "_teaser_list.txt",
            "concat_list.txt",
            "test*.mp4",
            "temp*.mp4"
        ]
    
    removed_count = 0
    outputs_dir = workspace_root / "outputs"
    
    if not outputs_dir.exists():
        return 0
    
    for pattern in patterns:
        # Busca na pasta outputs
        files = list(outputs_dir.glob(pattern))
        for file_path in files:
            try:
                if file_path.is_file():
                    file_path.unlink()
                    removed_count += 1
                    print(f"🧹 Removido: {file_path.name}")
            except Exception as e:
                print(f"⚠️ Erro ao remover {file_path.name}: {e}")
        
        # Busca em subpastas
        for subdir in outputs_dir.iterdir():
            if subdir.is_dir():
                files = list(subdir.glob(pattern))
                for file_path in files:
                    try:
                        if file_path.is_file():
                            file_path.unlink()
                            removed_count += 1
                            print(f"🧹 Removido: {file_path.name}")
                    except Exception as e:
                        print(f"⚠️ Erro ao remover {file_path.name}: {e}")
    
    return removed_count

def cleanup_etapa_outputs(workspace_root: Path, keep_final: bool = True) -> int:
    """
    Limpa outputs de etapas, mantendo apenas arquivos finais.
    
    Args:
        workspace_root: Diretório raiz do workspace
        keep_final: Se deve manter arquivos finais (turbo_simple.mp4, teaser_final.mp4)
        
    Returns:
        Número de arquivos removidos
    """
    removed_count = 0
    outputs_dir = workspace_root / "outputs"
    
    if not outputs_dir.exists():
        return 0
    
    # Arquivos que devem ser mantidos
    keep_files = set()
    if keep_final:
        keep_files.update([
            "turbo_simple.mp4",
            "teaser_final.mp4"
        ])
    
    # Remove arquivos temporários da pasta outputs
    for file_path in outputs_dir.iterdir():
        if file_path.is_file() and file_path.name not in keep_files:
            try:
                file_path.unlink()
                removed_count += 1
                print(f"🧹 Removido: {file_path.name}")
            except Exception as e:
                print(f"⚠️ Erro ao remover {file_path.name}: {e}")
    
    # Limpa arquivos temporários das subpastas
    removed_count += cleanup_temp_files(workspace_root)
    
    return removed_count

def cleanup_workspace(workspace_root: Path) -> dict:
    """
    Limpeza completa do workspace.
    
    Args:
        workspace_root: Diretório raiz do workspace
        
    Returns:
        Dicionário com estatísticas de limpeza
    """
    print("🧹 Iniciando limpeza do workspace...")
    
    stats = {
        "temp_files": 0,
        "etapa_outputs": 0,
        "total": 0
    }
    
    # Limpa arquivos temporários
    stats["temp_files"] = cleanup_temp_files(workspace_root)
    
    # Limpa outputs de etapas
    stats["etapa_outputs"] = cleanup_etapa_outputs(workspace_root)
    
    stats["total"] = stats["temp_files"] + stats["etapa_outputs"]
    
    print(f"✅ Limpeza concluída: {stats['total']} arquivos removidos")
    
    return stats
