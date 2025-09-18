#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Limpeza de Status
==================================

Limpa arquivos de status desnecessários e otimiza o sistema.
"""

import os
from pathlib import Path
from status.status_manager import StatusManager

def cleanup_status():
    """Limpa arquivos de status desnecessários."""
    print("🧹 Limpando sistema de status...")
    
    # Remove arquivos temporários
    temp_files = [
        "migrate_status.py",
        "cleanup_transcription.py",
        "cleanup_status.py"
    ]
    
    removed_count = 0
    for file_name in temp_files:
        file_path = Path(file_name)
        if file_path.exists():
            try:
                file_path.unlink()
                print(f"   ✅ Removido: {file_name}")
                removed_count += 1
            except Exception as e:
                print(f"   ⚠️ Erro ao remover {file_name}: {e}")
    
    # Mostra estatísticas finais
    status_manager = StatusManager()
    sizes = status_manager.get_all_file_sizes()
    total_size = sum(sizes.values())
    
    print(f"\n📊 Status final do sistema:")
    for key, size in sizes.items():
        size_kb = size / 1024
        print(f"   {key}: {size_kb:.1f} KB")
    
    print(f"   Total: {total_size / 1024:.1f} KB")
    print(f"   Arquivos removidos: {removed_count}")
    
    print("\n✅ Limpeza concluída!")
    return True

if __name__ == "__main__":
    cleanup_status()
