#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Gerenciador de Status
======================================

Sistema modular de gerenciamento de status.
"""

import json
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime

class StatusManager:
    """Gerenciador modular de status."""
    
    def __init__(self, status_dir: Path = None):
        if status_dir is None:
            status_dir = Path("status")
        
        self.status_dir = Path(status_dir)
        self.status_dir.mkdir(exist_ok=True)
        
        # Arquivos de status específicos
        self.files = {
            "environment": self.status_dir / "environment.json",
            "dependencies": self.status_dir / "dependencies.json", 
            "google_drive": self.status_dir / "google_drive.json",
            "videos": self.status_dir / "videos.json",
            "alignment": self.status_dir / "alignment.json",
            "transcription": self.status_dir / "transcription.json",
            "processing": self.status_dir / "processing.json",
            "workspace": self.status_dir / "workspace.json"
        }
    
    def _load_file(self, file_key: str) -> Dict[str, Any]:
        """Carrega um arquivo de status específico."""
        file_path = self.files.get(file_key)
        if not file_path or not file_path.exists():
            return {}
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️ Erro ao carregar {file_key}: {e}")
            return {}
    
    def _save_file(self, file_key: str, data: Dict[str, Any]) -> bool:
        """Salva um arquivo de status específico."""
        file_path = self.files.get(file_key)
        if not file_path:
            return False
        
        try:
            # Adiciona timestamp
            data["last_updated"] = datetime.now().isoformat()
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"⚠️ Erro ao salvar {file_key}: {e}")
            return False
    
    def load_environment(self) -> Dict[str, Any]:
        """Carrega status do ambiente."""
        return self._load_file("environment")
    
    def save_environment(self, data: Dict[str, Any]) -> bool:
        """Salva status do ambiente."""
        return self._save_file("environment", data)
    
    def load_dependencies(self) -> Dict[str, Any]:
        """Carrega status das dependências."""
        return self._load_file("dependencies")
    
    def save_dependencies(self, data: Dict[str, Any]) -> bool:
        """Salva status das dependências."""
        return self._save_file("dependencies", data)
    
    def load_google_drive(self) -> Dict[str, Any]:
        """Carrega status do Google Drive."""
        return self._load_file("google_drive")
    
    def save_google_drive(self, data: Dict[str, Any]) -> bool:
        """Salva status do Google Drive."""
        return self._save_file("google_drive", data)
    
    def load_videos(self) -> Dict[str, Any]:
        """Carrega status dos vídeos."""
        return self._load_file("videos")
    
    def save_videos(self, data: Dict[str, Any]) -> bool:
        """Salva status dos vídeos."""
        return self._save_file("videos", data)
    
    def load_alignment(self) -> Dict[str, Any]:
        """Carrega status do alinhamento."""
        return self._load_file("alignment")
    
    def save_alignment(self, data: Dict[str, Any]) -> bool:
        """Salva status do alinhamento."""
        return self._save_file("alignment", data)
    
    def load_transcription(self) -> Dict[str, Any]:
        """Carrega status da transcrição."""
        return self._load_file("transcription")
    
    def save_transcription(self, data: Dict[str, Any]) -> bool:
        """Salva status da transcrição."""
        return self._save_file("transcription", data)
    
    def load_processing(self) -> Dict[str, Any]:
        """Carrega status do processamento."""
        return self._load_file("processing")
    
    def save_processing(self, data: Dict[str, Any]) -> bool:
        """Salva status do processamento."""
        return self._save_file("processing", data)
    
    def load_workspace(self) -> Dict[str, Any]:
        """Carrega configurações do workspace."""
        return self._load_file("workspace")
    
    def save_workspace(self, data: Dict[str, Any]) -> bool:
        """Salva configurações do workspace."""
        return self._save_file("workspace", data)
    
    def load_all(self) -> Dict[str, Any]:
        """Carrega todos os status em um único dicionário."""
        all_status = {}
        for key in self.files.keys():
            all_status[key] = self._load_file(key)
        return all_status
    
    def get_file_size(self, file_key: str) -> int:
        """Retorna o tamanho de um arquivo de status."""
        file_path = self.files.get(file_key)
        if file_path and file_path.exists():
            return file_path.stat().st_size
        return 0
    
    def get_all_file_sizes(self) -> Dict[str, int]:
        """Retorna o tamanho de todos os arquivos de status."""
        sizes = {}
        for key in self.files.keys():
            sizes[key] = self.get_file_size(key)
        return sizes
    
    def cleanup_old_files(self, keep_days: int = 30) -> int:
        """Remove arquivos de status antigos."""
        import time
        cutoff_time = time.time() - (keep_days * 24 * 60 * 60)
        removed_count = 0
        
        for file_path in self.files.values():
            if file_path.exists() and file_path.stat().st_mtime < cutoff_time:
                try:
                    file_path.unlink()
                    removed_count += 1
                except Exception:
                    pass
        
        return removed_count
