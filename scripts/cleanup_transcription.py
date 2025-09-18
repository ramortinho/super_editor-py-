#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Limpeza de Transcrição
=======================================

Limpa dados de transcrição desnecessários para reduzir tamanho.
"""

import json
from pathlib import Path
from status.status_manager import StatusManager

def cleanup_transcription():
    """Limpa dados de transcrição desnecessários."""
    print("🧹 Limpando dados de transcrição...")
    
    status_manager = StatusManager()
    transcription_data = status_manager.load_transcription()
    
    if not transcription_data:
        print("❌ Nenhum dado de transcrição encontrado")
        return False
    
    print(f"📊 Dados atuais: {len(transcription_data)} chaves")
    
    # Limpa dados detalhados de transcrição, mantendo apenas resumos
    cleaned_data = {
        "text_alignment_available": transcription_data.get("text_alignment_available", False),
        "text_alignment_implemented": transcription_data.get("text_alignment_implemented", False),
        "text_aligned": transcription_data.get("text_aligned", False),
        "transcription_summary": transcription_data.get("transcription_summary", {}),
        # Remove dados detalhados que ocupam muito espaço
        "transcription_data": {}  # Limpa dados detalhados
    }
    
    # Salva dados limpos
    status_manager.save_transcription(cleaned_data)
    
    # Verifica tamanho
    old_size = status_manager.get_file_size("transcription")
    print(f"✅ Dados limpos salvos")
    print(f"   Tamanho anterior: {old_size / 1024:.1f} KB")
    
    # Recarrega para verificar novo tamanho
    new_size = status_manager.get_file_size("transcription")
    print(f"   Tamanho atual: {new_size / 1024:.1f} KB")
    print(f"   Redução: {((old_size - new_size) / old_size * 100):.1f}%")
    
    return True

if __name__ == "__main__":
    cleanup_transcription()
