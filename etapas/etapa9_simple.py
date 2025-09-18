#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 9: Teaser Automático (Versão Simplificada)
================================================================

Geração automática de teaser combinando os melhores trechos de todos os vídeos.
Versão simplificada que funciona.
"""

import os
import time
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass

from core.base import BaseEtapa
from utils.video import run_cmd, safe_remove, FF_BASE, FF_NOPROMPT
from utils.file import human_size, format_seconds

@dataclass
class TeaserConfig:
    """Configurações para geração de teaser."""
    target_duration: float = 75.0
    segment_duration: float = 3.0
    test_limit: int = 10

class TeaserGenerator:
    """Gerador de teaser simplificado."""
    
    def __init__(self, workspace_root: Path, config: TeaserConfig = None):
        self.workspace_root = workspace_root
        self.outputs_dir = workspace_root / "outputs"
        self.config = config or TeaserConfig()
    
    def generate_teaser(self, video_files: List[Dict], output_path: str) -> bool:
        """Gera o teaser completo (versão simplificada)."""
        print("🎬 Gerando teaser...")
        
        try:
            # Versão simplificada: pega os primeiros 3 segundos de cada vídeo
            print("✂️ Criando teaser simplificado...")
            
            # Cria lista de arquivos para concat
            list_file = str(Path(output_path).parent / "_teaser_list.txt")
            with open(list_file, 'w') as f:
                for i, video in enumerate(video_files[:self.config.test_limit]):
                    video_path = video['path']
                    f.write(f"file '{video_path}'\n")
                    f.write(f"duration {self.config.segment_duration}\n")
            
            # Comando FFmpeg simplificado
            cmd = [
                "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                "-f", "concat", "-safe", "0", "-i", list_file,
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                "-t", str(self.config.target_duration),  # Limita duração total
                output_path
            ]
            
            print(f"🎬 Executando FFmpeg...")
            code, out, err = run_cmd(cmd, timeout=600)
            
            # Limpa arquivo temporário
            safe_remove(list_file)
            
            if code == 0:
                print("✅ Teaser gerado com sucesso!")
                return True
            else:
                print(f"❌ Erro no FFmpeg: {err}")
                return False
            
        except Exception as e:
            print(f"❌ Erro na geração do teaser: {e}")
            return False

class Etapa9(BaseEtapa):
    """Etapa 9: Teaser Automático (Versão Simplificada)."""
    
    def __init__(self):
        super().__init__(
            etapa_id=9,
            nome="Teaser Automático",
            descricao="Geração automática de teaser combinando melhores trechos"
        )
        self.config = TeaserConfig()
    
    def execute(self) -> bool:
        """Executa a etapa 9."""
        print("🎬 Gerando teaser automático...")
        print()
        
        # Verifica dependências
        if not self.check_dependencies(["utilities_configured", "audio_aligned"]):
            return False
        
        # Obtém configurações
        status = self.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        videos_status = status.get("videos", {})
        video_files = videos_status.get("video_files", [])
        
        if not video_files:
            self.print_error("Nenhum vídeo encontrado. Execute primeiro a etapa 3.")
            return False
        
        # Aplica limitação de vídeos para testes
        if len(video_files) > self.config.test_limit:
            print(f"⚠️ Modo teste: limitando a {self.config.test_limit} vídeos para análise mais rápida")
            video_files = video_files[:self.config.test_limit]
            print(f"   ... e mais {len(videos_status.get('video_files', [])) - self.config.test_limit} vídeos não processados")
        
        print(f"🎥 Gerando teaser a partir de {len(video_files)} vídeos...")
        
        # Cria diretório de teasers
        teasers_dir = workspace_root / "outputs" / "teasers"
        teasers_dir.mkdir(parents=True, exist_ok=True)
        
        # Caminho do teaser final
        teaser_path = teasers_dir / "teaser_final.mp4"
        print(f"🎬 Criando teaser final: {teaser_path}")
        
        # Cria gerador de teaser
        generator = TeaserGenerator(workspace_root, self.config)
        
        # Gera teaser
        success = generator.generate_teaser(video_files, str(teaser_path))
        
        if success:
            # Salva status de sucesso
            self._save_teaser_status(status, str(teaser_path))
            self.print_success(f"Teaser gerado com sucesso: {teaser_path}")
            return True
        else:
            # Salva status de erro
            self._save_teaser_error(status, "Falha na geração do teaser")
            self.print_error("Falha na geração do teaser")
            return False
    
    def _save_teaser_status(self, status: Dict, teaser_path: str) -> None:
        """Salva status de sucesso do teaser."""
        teaser_status = {
            "teaser_available": True,
            "teaser_implemented": True,
            "teaser_generated": True,
            "teaser_path": teaser_path,
            "teaser_duration": self.config.target_duration,
            "teaser_size": Path(teaser_path).stat().st_size if Path(teaser_path).exists() else 0
        }
        
        # Salva no módulo de processamento
        processing_status = status.get("processing", {})
        processing_status.update(teaser_status)
        self.status_manager.save_processing(processing_status)
    
    def _save_teaser_error(self, status: Dict, error_message: str) -> None:
        """Salva status de erro do teaser."""
        teaser_status = {
            "teaser_available": False,
            "teaser_implemented": True,
            "teaser_generated": False,
            "teaser_error": error_message
        }
        
        # Salva no módulo de processamento
        processing_status = status.get("processing", {})
        processing_status.update(teaser_status)
        self.status_manager.save_processing(processing_status)
