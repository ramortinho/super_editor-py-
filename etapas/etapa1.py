#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 1: Instalação de Dependências
=====================================================

Instala e configura dependências Python necessárias.
Refatorado para melhor estrutura e eficiência.
"""

import os
import subprocess
import sys
import warnings
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from core.base import BaseEtapa
from utils.general import run_cmd

# Suprime warnings específicos do ctranslate2
warnings.filterwarnings("ignore", message="pkg_resources is deprecated", category=UserWarning)
warnings.filterwarnings("ignore", message=".*pkg_resources.*", category=UserWarning)

class PackagePriority(Enum):
    """Prioridade dos pacotes para instalação."""
    CRITICAL = "critical"
    IMPORTANT = "important"
    OPTIONAL = "optional"

@dataclass
class PackageInfo:
    """Informações sobre um pacote Python."""
    name: str
    priority: PackagePriority
    min_version: Optional[str] = None
    install_name: Optional[str] = None  # Nome diferente para instalação
    import_name: Optional[str] = None   # Nome diferente para importação
    
    def __post_init__(self):
        if self.install_name is None:
            self.install_name = self.name
        if self.import_name is None:
            self.import_name = self.name

@dataclass
class InstallationResult:
    """Resultado da instalação de dependências."""
    success: bool
    installed_packages: List[str]
    failed_packages: List[str]
    critical_packages_available: bool
    total_packages: int
    success_rate: float

class Etapa1(BaseEtapa):
    """Etapa 1: Instalação de Dependências."""
    
    # Configuração de pacotes
    PACKAGES = [
        PackageInfo("numpy", PackagePriority.CRITICAL, "1.20.0"),
        PackageInfo("scipy", PackagePriority.IMPORTANT, "1.7.0"),
        PackageInfo("librosa", PackagePriority.CRITICAL, "0.9.0"),
        PackageInfo("soundfile", PackagePriority.CRITICAL, "0.10.0"),
        PackageInfo("faster-whisper", PackagePriority.CRITICAL, "0.9.0", import_name="faster_whisper"),
        PackageInfo("rapidfuzz", PackagePriority.IMPORTANT, "2.0.0"),
        PackageInfo("rich", PackagePriority.OPTIONAL, "12.0.0"),
        PackageInfo("google-api-python-client", PackagePriority.OPTIONAL, "2.0.0", import_name="googleapiclient"),
        PackageInfo("google-auth-httplib2", PackagePriority.OPTIONAL, "0.1.0", import_name="google_auth_httplib2"),
        PackageInfo("google-auth-oauthlib", PackagePriority.OPTIONAL, "0.5.0", import_name="google_auth_oauthlib"),
    ]
    
    # Timeouts para diferentes tipos de instalação
    TIMEOUTS = {
        "single_package": 300,
        "requirements_file": 600,
        "upgrade_pip": 120
    }
    
    def __init__(self):
        super().__init__(
            etapa_id=1,
            nome="Instalação de Dependências",
            descricao="Instala pacotes Python necessários"
        )
    
    def _install_single_package(self, package_info: PackageInfo) -> bool:
        """Instala um pacote Python individual."""
        try:
            # Mostra informações do pacote
            version_info = f" (≥{package_info.min_version})" if package_info.min_version else ""
            print(f"   📦 {package_info.name}{version_info}")
            
            # Constrói comando de instalação
            cmd = [sys.executable, "-m", "pip", "install", "--quiet"]
            
            # Adiciona nome do pacote com versão mínima se especificada
            if package_info.min_version:
                package_spec = f"{package_info.install_name}>={package_info.min_version}"
            else:
                package_spec = package_info.install_name
            
            cmd.append(package_spec)
            
            # Suprime warnings durante a instalação
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                code, out, err = run_cmd(cmd, timeout=self.TIMEOUTS["single_package"])
            
            if code == 0:
                print(f"   ✅ {package_info.name} instalado com sucesso")
                return True
            else:
                print(f"   ❌ Erro ao instalar {package_info.name}: {err}")
                return False
        except Exception as e:
            print(f"   ❌ Erro ao instalar {package_info.name}: {e}")
            return False
    
    def _install_from_requirements(self) -> bool:
        """Instala dependências do requirements.txt."""
        requirements_file = Path("requirements.txt")
        
        if not requirements_file.exists():
            self.print_warning("Arquivo requirements.txt não encontrado")
            return False
        
        try:
            print("📦 Instalando dependências do requirements.txt...")
            cmd = [sys.executable, "-m", "pip", "install", "-r", str(requirements_file), "--quiet"]
            
            # Suprime warnings durante a instalação
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                code, out, err = run_cmd(cmd, timeout=self.TIMEOUTS["requirements_file"])
            
            if code == 0:
                print("✅ Dependências do requirements.txt instaladas com sucesso")
                return True
            else:
                print(f"❌ Erro ao instalar dependências do requirements.txt: {err}")
                return False
        except Exception as e:
            print(f"❌ Erro ao instalar dependências do requirements.txt: {e}")
            return False
    
    def _check_package_installed(self, package_info: PackageInfo) -> bool:
        """Verifica se um pacote está instalado e importável."""
        try:
            __import__(package_info.import_name)
            return True
        except ImportError:
            return False
    
    def _get_packages_by_priority(self, priority: PackagePriority) -> List[PackageInfo]:
        """Retorna pacotes filtrados por prioridade."""
        return [pkg for pkg in self.PACKAGES if pkg.priority == priority]
    
    def _install_packages_by_priority(self, priority: PackagePriority) -> Tuple[List[str], List[str]]:
        """Instala pacotes por prioridade."""
        packages = self._get_packages_by_priority(priority)
        installed = []
        failed = []
        
        for package_info in packages:
            if self._check_package_installed(package_info):
                version_info = f" (≥{package_info.min_version})" if package_info.min_version else ""
                print(f"   ✅ {package_info.name}{version_info} já instalado")
                installed.append(package_info.name)
            else:
                if self._install_single_package(package_info):
                    installed.append(package_info.name)
                else:
                    failed.append(package_info.name)
        
        return installed, failed
    
    def _upgrade_pip(self) -> bool:
        """Atualiza o pip para a versão mais recente."""
        try:
            print("🔄 Atualizando pip...")
            cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "pip", "--quiet"]
            code, out, err = run_cmd(cmd, timeout=self.TIMEOUTS["upgrade_pip"])
            
            if code == 0:
                print("✅ pip atualizado com sucesso")
                return True
            else:
                print(f"⚠️ Aviso: não foi possível atualizar pip: {err}")
                return False
        except Exception as e:
            print(f"⚠️ Aviso: erro ao atualizar pip: {e}")
            return False
    
    def _check_virtual_environment(self) -> bool:
        """Verifica se está em um ambiente virtual."""
        # Verifica se está em um venv tradicional
        is_venv = hasattr(sys, 'real_prefix') or (hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix)
        
        # Verifica se o executável está dentro de uma pasta venv
        venv_in_path = 'venv' in sys.executable.lower() or 'virtualenv' in sys.executable.lower()
        
        # Verifica se VIRTUAL_ENV está definido
        has_virtual_env = 'VIRTUAL_ENV' in os.environ
        
        is_in_venv = is_venv or venv_in_path or has_virtual_env
        
        if is_in_venv:
            print("✅ Ambiente virtual detectado")
            if has_virtual_env:
                print(f"   📁 VIRTUAL_ENV: {os.environ.get('VIRTUAL_ENV')}")
            print(f"   🐍 Python: {sys.executable}")
        else:
            self.print_warning("Não está em um ambiente virtual")
            self.print_warning("Recomendado usar: python -m venv venv")
        
        return is_in_venv
    
    def _perform_installation(self) -> InstallationResult:
        """Realiza instalação completa das dependências."""
        all_installed = []
        all_failed = []
        
        # Atualiza pip primeiro
        self._upgrade_pip()
        print()
        
        # Instala pacotes críticos
        print("📦 Instalando pacotes críticos...")
        critical_installed, critical_failed = self._install_packages_by_priority(PackagePriority.CRITICAL)
        all_installed.extend(critical_installed)
        all_failed.extend(critical_failed)
        print()
        
        # Instala pacotes importantes
        print("📦 Instalando pacotes importantes...")
        important_installed, important_failed = self._install_packages_by_priority(PackagePriority.IMPORTANT)
        all_installed.extend(important_installed)
        all_failed.extend(important_failed)
        print()
        
        # Instala pacotes opcionais
        print("📦 Instalando pacotes opcionais...")
        optional_installed, optional_failed = self._install_packages_by_priority(PackagePriority.OPTIONAL)
        all_installed.extend(optional_installed)
        all_failed.extend(optional_failed)
        print()
        
        # Tenta instalar do requirements.txt
        print("📦 Instalando do requirements.txt...")
        req_success = self._install_from_requirements()
        print()
        
        # Verifica pacotes críticos
        critical_packages = self._get_packages_by_priority(PackagePriority.CRITICAL)
        critical_available = all(self._check_package_installed(pkg) for pkg in critical_packages)
        
        # Calcula estatísticas
        total_packages = len(all_installed) + len(all_failed)
        success_rate = len(all_installed) / total_packages if total_packages > 0 else 0.0
        
        return InstallationResult(
            success=critical_available,
            installed_packages=all_installed,
            failed_packages=all_failed,
            critical_packages_available=critical_available,
            total_packages=total_packages,
            success_rate=success_rate
        )
    
    def _save_installation_status(self, result: InstallationResult, is_venv: bool) -> None:
        """Salva status da instalação."""
        status = self.load_status()
        status.update({
            "dependencies_installed": result.success,
            "critical_packages_available": result.critical_packages_available,
            "installed_packages": result.installed_packages,
            "failed_packages": result.failed_packages,
            "installation_success_rate": result.success_rate,
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "virtual_env": is_venv
        })
        self.save_status(status)
    
    def _print_installation_summary(self, result: InstallationResult) -> None:
        """Imprime resumo da instalação."""
        print("📊 Resumo da Instalação:")
        print(f"   📦 Pacotes instalados: {len(result.installed_packages)}")
        print(f"   ❌ Pacotes falharam: {len(result.failed_packages)}")
        print(f"   📈 Taxa de sucesso: {result.success_rate:.1%}")
        print(f"   🔑 Pacotes críticos: {'✅' if result.critical_packages_available else '❌'}")
        
        if result.failed_packages:
            print(f"   ⚠️ Falharam: {', '.join(result.failed_packages)}")
    
    def execute(self) -> bool:
        """Executa a etapa 1."""
        print("🔧 Instalando dependências Python...")
        print()
        
        # Verifica ambiente virtual
        is_venv = self._check_virtual_environment()
        print()
        
        # Realiza instalação
        result = self._perform_installation()
        
        # Salva status
        self._save_installation_status(result, is_venv)
        
        # Mostra resumo
        self._print_installation_summary(result)
        print()
        
        if result.success:
            self.print_success("Dependências instaladas e verificadas")
            return True
        else:
            self.print_error("Algumas dependências críticas não estão disponíveis")
            return False
