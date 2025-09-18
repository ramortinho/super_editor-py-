#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🧱 Super Editor - Classes Base
==============================

Classes base para todas as etapas do Super Editor.
"""

import os
import json
from pathlib import Path
from typing import Dict, Any, Optional
from abc import ABC, abstractmethod
from status.status_manager import StatusManager
from utils.cleanup import cleanup_temp_files

class BaseEtapa(ABC):
    """Classe base para todas as etapas do Super Editor."""
    
    def __init__(self, etapa_id: int, nome: str, descricao: str):
        self.etapa_id = etapa_id
        self.nome = nome
        self.descricao = descricao
        self.status_manager = StatusManager()
    
    def load_status(self) -> Dict[str, Any]:
        """Carrega o status completo do workspace (compatibilidade)."""
        return self.status_manager.load_all()
    
    def save_status(self, status: Dict[str, Any]) -> None:
        """Salva o status no workspace (compatibilidade)."""
        # Para compatibilidade, salva em todos os arquivos relevantes
        # Isso mantém a funcionalidade existente
        for key, data in status.items():
            if key in ["WORKSPACE_ROOT", "SOURCES_DIR", "OUTPUTS_DIR", "CREDENTIALS_DIR", 
                      "HAS_NVIDIA_SMI", "NVENC_USABLE", "has_nvenc", "has_libx264", 
                      "environment_checked", "ffmpeg_available"]:
                env_data = self.status_manager.load_environment()
                env_data[key] = data
                self.status_manager.save_environment(env_data)
            elif key in ["dependencies_installed", "critical_packages_available", 
                        "installed_packages", "failed_packages", "installation_success_rate",
                        "python_version", "virtual_env"]:
                dep_data = self.status_manager.load_dependencies()
                dep_data[key] = data
                self.status_manager.save_dependencies(dep_data)
            elif key in ["google_drive_configured", "google_drive_available", "google_drive_status",
                        "google_drive_error", "google_drive_credentials_file", "google_drive_token_file",
                        "google_drive_folder_id"]:
                gd_data = self.status_manager.load_google_drive()
                gd_data[key] = data
                self.status_manager.save_google_drive(gd_data)
            elif key in ["utilities_configured", "video_files_count", "total_video_files",
                        "test_mode", "test_limit", "video_files"]:
                vid_data = self.status_manager.load_videos()
                vid_data[key] = data
                self.status_manager.save_videos(vid_data)
            elif key in ["audio_alignment_available", "audio_alignment_implemented", "audio_aligned",
                        "alignment_data", "alignment_summary"]:
                align_data = self.status_manager.load_alignment()
                align_data[key] = data
                self.status_manager.save_alignment(align_data)
            elif key in ["text_alignment_available", "text_alignment_implemented", "text_aligned",
                        "transcription_data", "transcription_summary"]:
                trans_data = self.status_manager.load_transcription()
                trans_data[key] = data
                self.status_manager.save_transcription(trans_data)
            elif key in ["turbo_processing_available", "turbo_processing_implemented", "turbo_processing_data",
                        "turbo_processing_summary", "turbo_same_resolution_available", 
                        "turbo_same_resolution_implemented", "turbo_optimized_result"]:
                proc_data = self.status_manager.load_processing()
                proc_data[key] = data
                self.status_manager.save_processing(proc_data)
    
    def print_header(self):
        """Imprime o cabeçalho da etapa."""
        print(f"🎬 Super Editor - {self.nome}")
        print("=" * 60)
        print()
    
    def print_success(self, message: str = None):
        """Imprime mensagem de sucesso."""
        if message:
            print(f"✅ {message}")
        print(f"✅ Etapa {self.etapa_id} concluída com sucesso!")
    
    def print_error(self, message: str):
        """Imprime mensagem de erro."""
        print(f"❌ {message}")
    
    def print_warning(self, message: str):
        """Imprime mensagem de aviso."""
        print(f"⚠️ {message}")
    
    def cleanup_temp_files(self) -> int:
        """Remove arquivos temporários criados durante a execução."""
        try:
            status = self.load_status()
            workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
            return cleanup_temp_files(workspace_root)
        except Exception as e:
            print(f"⚠️ Erro na limpeza: {e}")
            return 0
    
    def check_dependencies(self, required_keys: list) -> bool:
        """Verifica se as dependências estão satisfeitas."""
        status = self.load_status()
        for key in required_keys:
            # Mapeia chaves para seus módulos correspondentes
            if key in ["environment_checked", "ffmpeg_available", "HAS_NVIDIA_SMI"]:
                module_status = status.get("environment", {})
            elif key in ["dependencies_installed", "critical_packages_available"]:
                module_status = status.get("dependencies", {})
            elif key in ["google_drive_configured", "google_drive_available"]:
                module_status = status.get("google_drive", {})
            elif key in ["utilities_configured", "video_files_count"]:
                module_status = status.get("videos", {})
            elif key in ["audio_alignment_available", "audio_aligned"]:
                module_status = status.get("alignment", {})
            elif key in ["text_alignment_available", "text_aligned"]:
                module_status = status.get("transcription", {})
            elif key in ["turbo_processing_available", "turbo_same_resolution_available"]:
                module_status = status.get("processing", {})
            else:
                module_status = status
            
            if not module_status.get(key, False):
                self.print_error(f"Execute primeiro a etapa necessária para {key}")
                return False
        return True
    
    @abstractmethod
    def execute(self) -> bool:
        """Executa a etapa. Retorna True se bem-sucedida."""
        pass
    
    def run(self) -> bool:
        """Executa a etapa com tratamento de erro."""
        try:
            self.print_header()
            return self.execute()
        except Exception as e:
            self.print_error(f"Erro na execução: {e}")
            return False

class EtapaManager:
    """Gerenciador principal das etapas."""
    
    def __init__(self):
        self.etapas: Dict[int, BaseEtapa] = {}
        self.status_file = Path("workspace/status.json")
    
    def register_etapa(self, etapa: BaseEtapa):
        """Registra uma etapa no gerenciador."""
        self.etapas[etapa.etapa_id] = etapa
    
    def get_etapa(self, etapa_id: int) -> Optional[BaseEtapa]:
        """Retorna uma etapa pelo ID."""
        return self.etapas.get(etapa_id)
    
    def list_etapas(self) -> Dict[int, Dict[str, str]]:
        """Lista todas as etapas registradas."""
        return {
            etapa_id: {
                "nome": etapa.nome,
                "descricao": etapa.descricao
            }
            for etapa_id, etapa in self.etapas.items()
        }
    
    def run_etapa(self, etapa_id: int) -> bool:
        """Executa uma etapa específica."""
        etapa = self.get_etapa(etapa_id)
        if not etapa:
            print(f"❌ Etapa {etapa_id} não encontrada")
            return False
        
        return etapa.run()
    
    def run_pipeline(self, start_etapa: int = 0, end_etapa: int = None) -> bool:
        """Executa um pipeline de etapas."""
        if end_etapa is None:
            end_etapa = max(self.etapas.keys())
        
        success = True
        for etapa_id in range(start_etapa, end_etapa + 1):
            if etapa_id in self.etapas:
                print(f"\n🚀 Executando Etapa {etapa_id}: {self.etapas[etapa_id].nome}")
                if not self.run_etapa(etapa_id):
                    success = False
                    break
        
        return success
