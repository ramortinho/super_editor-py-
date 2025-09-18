#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Migração de Status
===================================

Migra o status.json monolítico para o sistema modular.
"""

import json
from pathlib import Path
from status.status_manager import StatusManager

def migrate_status():
    """Migra o status.json para o sistema modular."""
    print("🔄 Iniciando migração do status...")
    
    # Carrega o status atual
    old_status_file = Path("workspace/status.json")
    if not old_status_file.exists():
        print("❌ Arquivo status.json não encontrado")
        return False
    
    print("📖 Carregando status atual...")
    try:
        with open(old_status_file, 'r', encoding='utf-8') as f:
            old_status = json.load(f)
    except Exception as e:
        print(f"❌ Erro ao carregar status: {e}")
        return False
    
    print(f"📊 Status atual tem {len(old_status)} chaves")
    
    # Cria o gerenciador de status
    status_manager = StatusManager()
    
    # Separa os dados por categoria
    environment_data = {
        "WORKSPACE_ROOT": old_status.get("WORKSPACE_ROOT"),
        "SOURCES_DIR": old_status.get("SOURCES_DIR"),
        "OUTPUTS_DIR": old_status.get("OUTPUTS_DIR"),
        "CREDENTIALS_DIR": old_status.get("CREDENTIALS_DIR"),
        "HAS_NVIDIA_SMI": old_status.get("HAS_NVIDIA_SMI"),
        "NVENC_USABLE": old_status.get("NVENC_USABLE"),
        "has_nvenc": old_status.get("has_nvenc"),
        "has_libx264": old_status.get("has_libx264"),
        "environment_checked": old_status.get("environment_checked"),
        "ffmpeg_available": old_status.get("ffmpeg_available")
    }
    
    dependencies_data = {
        "dependencies_installed": old_status.get("dependencies_installed"),
        "critical_packages_available": old_status.get("critical_packages_available"),
        "installed_packages": old_status.get("installed_packages", []),
        "failed_packages": old_status.get("failed_packages", []),
        "installation_success_rate": old_status.get("installation_success_rate"),
        "python_version": old_status.get("python_version"),
        "virtual_env": old_status.get("virtual_env")
    }
    
    google_drive_data = {
        "google_drive_configured": old_status.get("google_drive_configured"),
        "google_drive_available": old_status.get("google_drive_available"),
        "google_drive_status": old_status.get("google_drive_status"),
        "google_drive_error": old_status.get("google_drive_error"),
        "google_drive_credentials_file": old_status.get("google_drive_credentials_file"),
        "google_drive_token_file": old_status.get("google_drive_token_file"),
        "google_drive_folder_id": old_status.get("google_drive_folder_id")
    }
    
    videos_data = {
        "utilities_configured": old_status.get("utilities_configured"),
        "video_files_count": old_status.get("video_files_count"),
        "total_video_files": old_status.get("total_video_files"),
        "test_mode": old_status.get("test_mode"),
        "test_limit": old_status.get("test_limit"),
        "video_files": old_status.get("video_files", [])
    }
    
    alignment_data = {
        "audio_alignment_available": old_status.get("audio_alignment_available"),
        "audio_alignment_implemented": old_status.get("audio_alignment_implemented"),
        "audio_aligned": old_status.get("audio_aligned"),
        "alignment_data": old_status.get("alignment_data", {}),
        "alignment_summary": old_status.get("alignment_summary", {})
    }
    
    transcription_data = {
        "text_alignment_available": old_status.get("text_alignment_available"),
        "text_alignment_implemented": old_status.get("text_alignment_implemented"),
        "text_aligned": old_status.get("text_aligned"),
        "transcription_data": old_status.get("transcription_data", {}),
        "transcription_summary": old_status.get("transcription_summary", {})
    }
    
    processing_data = {
        "turbo_processing_available": old_status.get("turbo_processing_available"),
        "turbo_processing_implemented": old_status.get("turbo_processing_implemented"),
        "turbo_processing_data": old_status.get("turbo_processing_data", {}),
        "turbo_processing_summary": old_status.get("turbo_processing_summary", {}),
        "turbo_same_resolution_available": old_status.get("turbo_same_resolution_available"),
        "turbo_same_resolution_implemented": old_status.get("turbo_same_resolution_implemented"),
        "turbo_optimized_result": old_status.get("turbo_optimized_result", {})
    }
    
    workspace_data = {
        "workspace_created": old_status.get("workspace_created"),
        "workspace_structure": old_status.get("workspace_structure", {}),
        "workspace_config": old_status.get("workspace_config", {})
    }
    
    # Salva cada categoria
    print("💾 Salvando status modular...")
    
    status_manager.save_environment(environment_data)
    print("   ✅ Environment salvo")
    
    status_manager.save_dependencies(dependencies_data)
    print("   ✅ Dependencies salvo")
    
    status_manager.save_google_drive(google_drive_data)
    print("   ✅ Google Drive salvo")
    
    status_manager.save_videos(videos_data)
    print("   ✅ Videos salvo")
    
    status_manager.save_alignment(alignment_data)
    print("   ✅ Alignment salvo")
    
    status_manager.save_transcription(transcription_data)
    print("   ✅ Transcription salvo")
    
    status_manager.save_processing(processing_data)
    print("   ✅ Processing salvo")
    
    status_manager.save_workspace(workspace_data)
    print("   ✅ Workspace salvo")
    
    # Mostra estatísticas
    print("\n📊 Estatísticas da migração:")
    sizes = status_manager.get_all_file_sizes()
    total_size = 0
    
    for key, size in sizes.items():
        size_kb = size / 1024
        total_size += size
        print(f"   {key}: {size_kb:.1f} KB")
    
    print(f"   Total: {total_size / 1024:.1f} KB")
    
    # Backup do arquivo original
    backup_file = Path("workspace/status_backup.json")
    print(f"\n💾 Fazendo backup do arquivo original...")
    try:
        old_status_file.rename(backup_file)
        print(f"   ✅ Backup salvo em: {backup_file}")
    except Exception as e:
        print(f"   ⚠️ Erro ao fazer backup: {e}")
    
    print("\n✅ Migração concluída com sucesso!")
    return True

if __name__ == "__main__":
    migrate_status()
