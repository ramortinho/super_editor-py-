#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 0: Verificação do Ambiente
=================================================

Verifica o ambiente e configurações iniciais.
Refatorado para melhor estrutura e eficiência.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Any, Tuple, Optional
from dataclasses import dataclass

from core.base import BaseEtapa
from utils.file import ensure_dir, get_free_space_gb, log_space
from utils.general import run_cmd

@dataclass
class EnvironmentCheck:
    """Resultado da verificação do ambiente."""
    ffmpeg_available: bool = False
    ffprobe_available: bool = False
    has_nvidia: bool = False
    has_nvenc: bool = False
    has_libx264: bool = True
    free_space_gb: float = 0.0
    workspace_created: bool = False

@dataclass
class WorkspaceConfig:
    """Configuração do workspace."""
    root: Path
    sources: Path
    outputs: Path
    credentials: Path
    
    @classmethod
    def create_default(cls, base_path: Path = None) -> 'WorkspaceConfig':
        """Cria configuração padrão do workspace."""
        if base_path is None:
            base_path = Path.cwd()
        
        workspace_root = base_path / "workspace"
        return cls(
            root=workspace_root,
            sources=workspace_root / "sources",
            outputs=workspace_root / "outputs",
            credentials=base_path / "credentials"
        )

class Etapa0(BaseEtapa):
    """Etapa 0: Verificação do Ambiente."""
    
    def __init__(self):
        super().__init__(
            etapa_id=0,
            nome="Verificação do Ambiente",
            descricao="Verifica FFmpeg, GPU, espaço em disco, ativa venv e cria workspace"
        )
    
    def _activate_virtual_environment(self) -> bool:
        """Ativa o ambiente virtual se existir."""
        venv_path = Path("venv")
        
        if not venv_path.exists():
            print("⚠️ Ambiente virtual 'venv' não encontrado")
            print("💡 Execute: python -m venv venv")
            return False
        
        # Detecta o sistema operacional
        if os.name == 'nt':  # Windows
            python_executable = venv_path / "Scripts" / "python.exe"
            activate_script = venv_path / "Scripts" / "activate.bat"
        else:  # Linux/Mac
            python_executable = venv_path / "bin" / "python"
            activate_script = venv_path / "bin" / "activate"
        
        if not python_executable.exists():
            print("❌ Python do ambiente virtual não encontrado")
            return False
        
        try:
            # Atualiza o sys.executable para usar o Python do venv
            old_executable = sys.executable
            sys.executable = str(python_executable)
            
            # Atualiza o PATH para incluir o venv
            venv_bin = str(python_executable.parent)
            if venv_bin not in os.environ.get('PATH', ''):
                os.environ['PATH'] = venv_bin + os.pathsep + os.environ.get('PATH', '')
            
            # Define VIRTUAL_ENV
            os.environ['VIRTUAL_ENV'] = str(venv_path.absolute())
            
            print(f"✅ Ambiente virtual ativado: {python_executable}")
            print(f"   📁 VIRTUAL_ENV: {os.environ['VIRTUAL_ENV']}")
            return True
        except Exception as e:
            print(f"❌ Erro ao ativar ambiente virtual: {e}")
            return False
    
    def _check_tool(self, tool_name: str, command: list, timeout: int = 10) -> bool:
        """Verifica se uma ferramenta está disponível."""
        try:
            code, out, err = run_cmd(command, timeout=timeout)
            if code == 0:
                print(f"✅ {tool_name} disponível")
                return True
            else:
                print(f"❌ {tool_name} não encontrado")
                return False
        except Exception:
            print(f"❌ Erro ao verificar {tool_name}")
            return False
    
    def check_ffmpeg(self) -> bool:
        """Verifica se FFmpeg está disponível."""
        return self._check_tool("FFmpeg", ["ffmpeg", "-version"])
    
    def check_ffprobe(self) -> bool:
        """Verifica se ffprobe está disponível."""
        return self._check_tool("ffprobe", ["ffprobe", "-version"])
    
    def _check_nvidia(self) -> bool:
        """Verifica se NVIDIA GPU está disponível."""
        try:
            code, out, err = run_cmd(["nvidia-smi"], timeout=10)
            if code == 0:
                print("✅ NVIDIA GPU detectada")
                return True
            else:
                print("⚠️ NVIDIA GPU não detectada")
                return False
        except Exception:
            print("⚠️ nvidia-smi não disponível")
            return False
    
    def _check_nvenc(self) -> bool:
        """Verifica se NVENC está disponível."""
        try:
            code, out, err = run_cmd(["ffmpeg", "-hide_banner", "-encoders"], timeout=10)
            if code == 0 and "h264_nvenc" in out:
                print("✅ NVENC disponível")
                return True
            else:
                print("⚠️ NVENC não disponível")
                return False
        except Exception:
            print("⚠️ Erro ao verificar NVENC")
            return False
    
    def _check_libx264(self) -> bool:
        """Verifica se libx264 está disponível."""
        try:
            code, out, err = run_cmd(["ffmpeg", "-hide_banner", "-encoders"], timeout=10)
            if code == 0 and "libx264" in out:
                print("✅ libx264 disponível")
                return True
            else:
                print("⚠️ libx264 não disponível")
                return False
        except Exception:
            print("⚠️ Erro ao verificar libx264")
            return False
    
    def check_gpu(self) -> Dict[str, bool]:
        """Verifica disponibilidade de GPU."""
        has_nvidia = self._check_nvidia()
        has_nvenc = self._check_nvenc() if has_nvidia else False
        has_libx264 = self._check_libx264()
        
        return {
            "has_nvidia": has_nvidia,
            "has_nvenc": has_nvenc,
            "has_libx264": has_libx264
        }
    
    def check_disk_space(self) -> bool:
        """Verifica espaço em disco disponível."""
        free_gb = get_free_space_gb()
        log_space("(verificação inicial)")
        
        if free_gb < 10:
            self.print_warning(f"Pouco espaço em disco: {free_gb:.1f} GB")
            self.print_warning("Recomendado pelo menos 10 GB para processamento")
            return False
        else:
            print(f"✅ Espaço em disco suficiente: {free_gb:.1f} GB")
            return True
    
    def create_workspace(self, config: WorkspaceConfig = None) -> Tuple[WorkspaceConfig, bool]:
        """Cria estrutura do workspace."""
        if config is None:
            config = WorkspaceConfig.create_default()
        
        # Cria diretórios principais
        directories_to_create = [
            config.root,
            config.sources,
            config.outputs
        ]
        
        # Cria subdiretórios de outputs
        subdirs_to_create = [
            config.outputs / "turbo",
            config.outputs / "teasers",
            config.outputs / "aligned"
        ]
        
        all_dirs = directories_to_create + subdirs_to_create
        
        success = True
        for directory in all_dirs:
            try:
                ensure_dir(str(directory))
                if not directory.exists():
                    print(f"❌ Falha ao criar diretório: {directory}")
                    success = False
            except Exception as e:
                print(f"❌ Erro ao criar {directory}: {e}")
                success = False
        
        if success:
            print("✅ Estrutura do workspace criada")
        else:
            print("⚠️ Alguns diretórios não foram criados corretamente")
        
        return config, success
    
    def _perform_environment_check(self) -> EnvironmentCheck:
        """Realiza verificação completa do ambiente."""
        env_check = EnvironmentCheck()
        
        # Verifica FFmpeg
        env_check.ffmpeg_available = self.check_ffmpeg()
        env_check.ffprobe_available = self.check_ffprobe()
        
        if not (env_check.ffmpeg_available and env_check.ffprobe_available):
            self.print_error("FFmpeg/ffprobe não disponível. Instale e tente novamente.")
            return env_check
        
        print()
        
        # Verifica GPU
        gpu_info = self.check_gpu()
        env_check.has_nvidia = gpu_info["has_nvidia"]
        env_check.has_nvenc = gpu_info["has_nvenc"]
        env_check.has_libx264 = gpu_info["has_libx264"]
        print()
        
        # Verifica espaço em disco
        env_check.free_space_gb = get_free_space_gb()
        disk_ok = self.check_disk_space()
        if not disk_ok:
            self.print_warning("Continuando com pouco espaço em disco...")
        print()
        
        return env_check
    
    def _create_workspace_structure(self) -> Tuple[WorkspaceConfig, bool]:
        """Cria estrutura do workspace."""
        workspace_config, success = self.create_workspace()
        print()
        return workspace_config, success
    
    def _save_environment_status(self, env_check: EnvironmentCheck, workspace_config: WorkspaceConfig) -> None:
        """Salva status do ambiente no arquivo de status."""
        status = {
            "WORKSPACE_ROOT": str(workspace_config.root),
            "SOURCES_DIR": str(workspace_config.sources),
            "OUTPUTS_DIR": str(workspace_config.outputs),
            "CREDENTIALS_DIR": str(workspace_config.credentials),
            "HAS_NVIDIA_SMI": env_check.has_nvidia,
            "NVENC_USABLE": env_check.has_nvenc,
            "has_nvenc": env_check.has_nvenc,
            "has_libx264": env_check.has_libx264,
            "environment_checked": True,
            "ffmpeg_available": env_check.ffmpeg_available and env_check.ffprobe_available
        }
        
        self.save_status(status)
    
    def _print_environment_summary(self, env_check: EnvironmentCheck) -> None:
        """Imprime resumo da verificação do ambiente."""
        print("📊 Resumo da Verificação:")
        print(f"   🎬 FFmpeg: {'✅' if env_check.ffmpeg_available else '❌'}")
        print(f"   🔍 ffprobe: {'✅' if env_check.ffprobe_available else '❌'}")
        print(f"   🎮 NVIDIA: {'✅' if env_check.has_nvidia else '❌'}")
        print(f"   ⚡ NVENC: {'✅' if env_check.has_nvenc else '❌'}")
        print(f"   📦 libx264: {'✅' if env_check.has_libx264 else '❌'}")
        print(f"   💾 Espaço: {env_check.free_space_gb:.1f} GB")
    
    def execute(self) -> bool:
        """Executa a etapa 0."""
        print("🔍 Verificando ambiente...")
        print()
        
        # Ativa ambiente virtual se existir
        venv_activated = self._activate_virtual_environment()
        if venv_activated:
            print()
        
        # Realiza verificação do ambiente
        env_check = self._perform_environment_check()
        
        if not (env_check.ffmpeg_available and env_check.ffprobe_available):
            return False
        
        # Cria estrutura do workspace
        workspace_config, workspace_success = self._create_workspace_structure()
        
        if not workspace_success:
            self.print_warning("Workspace criado com problemas, mas continuando...")
        
        # Salva status
        self._save_environment_status(env_check, workspace_config)
        
        # Mostra resumo
        self._print_environment_summary(env_check)
        
        self.print_success("Ambiente verificado e workspace criado")
        return True
