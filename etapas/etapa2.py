#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 2: Configuração Google Drive
====================================================

Configura integração com Google Drive para upload de vídeos.
Refatorado para melhor estrutura e preparação para implementação futura.
"""

import os
import json
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from core.base import BaseEtapa

class GoogleDriveStatus(Enum):
    """Status da configuração do Google Drive."""
    NOT_CONFIGURED = "not_configured"
    CONFIGURED = "configured"
    ERROR = "error"
    DISABLED = "disabled"

@dataclass
class GoogleDriveConfig:
    """Configuração do Google Drive."""
    enabled: bool = False
    credentials_file: Optional[Path] = None
    token_file: Optional[Path] = None
    folder_id: Optional[str] = None
    status: GoogleDriveStatus = GoogleDriveStatus.NOT_CONFIGURED
    error_message: Optional[str] = None

class Etapa2(BaseEtapa):
    """Etapa 2: Configuração Google Drive."""
    
    def __init__(self):
        super().__init__(
            etapa_id=2,
            nome="Configuração Google Drive",
            descricao="Configura integração com Google Drive para upload"
        )
    
    def _check_google_drive_dependencies(self) -> bool:
        """Verifica se as dependências do Google Drive estão disponíveis."""
        try:
            import googleapiclient.discovery
            import google_auth_oauthlib.flow
            import google_auth_httplib2
            print("✅ Dependências do Google Drive disponíveis")
            return True
        except ImportError as e:
            print(f"❌ Dependências do Google Drive não disponíveis: {e}")
            return False
    
    def _check_credentials_file(self) -> Optional[Path]:
        """Verifica se o arquivo de credenciais existe."""
        credentials_dir = Path("credentials")
        credentials_file = credentials_dir / "credentials.json"
        
        if credentials_file.exists():
            print(f"✅ Arquivo de credenciais encontrado: {credentials_file}")
            return credentials_file
        else:
            print(f"⚠️ Arquivo de credenciais não encontrado: {credentials_file}")
            print(f"   💡 Use o arquivo {credentials_dir / 'credentials.json.example'} como referência")
            return None
    
    def _check_token_file(self) -> Optional[Path]:
        """Verifica se o arquivo de token existe."""
        credentials_dir = Path("credentials")
        token_file = credentials_dir / "token.pickle"
        
        if token_file.exists():
            print(f"✅ Arquivo de token encontrado: {token_file}")
            return token_file
        else:
            print(f"⚠️ Arquivo de token não encontrado: {token_file}")
            return None
    
    def _validate_credentials_file(self, credentials_file: Path) -> bool:
        """Valida se o arquivo de credenciais é válido."""
        try:
            with open(credentials_file, 'r') as f:
                creds_data = json.load(f)
            
            # Verifica se tem as chaves necessárias
            required_keys = ['client_id', 'client_secret', 'auth_uri', 'token_uri']
            if 'installed' in creds_data:
                installed = creds_data['installed']
                if all(key in installed for key in required_keys):
                    print("✅ Arquivo de credenciais válido")
                    return True
                else:
                    missing_keys = [key for key in required_keys if key not in installed]
                    print(f"❌ Arquivo de credenciais inválido: chaves ausentes: {missing_keys}")
                    return False
            else:
                print("❌ Arquivo de credenciais inválido: formato incorreto")
                return False
        except Exception as e:
            print(f"❌ Erro ao validar credenciais: {e}")
            return False
    
    def _create_sample_credentials_file(self) -> bool:
        """Cria arquivo de exemplo para credenciais."""
        credentials_dir = Path("credentials")
        credentials_dir.mkdir(exist_ok=True)
        
        sample_file = credentials_dir / "credentials.json.example"
        sample_content = {
            "installed": {
                "client_id": "YOUR_CLIENT_ID.apps.googleusercontent.com",
                "project_id": "your-project-id",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
                "client_secret": "YOUR_CLIENT_SECRET",
                "redirect_uris": ["http://localhost"]
            }
        }
        
        try:
            with open(sample_file, 'w') as f:
                json.dump(sample_content, f, indent=2)
            print(f"✅ Arquivo de exemplo criado: {sample_file}")
            return True
        except Exception as e:
            print(f"❌ Erro ao criar arquivo de exemplo: {e}")
            return False
    
    def _configure_google_drive(self) -> GoogleDriveConfig:
        """Configura o Google Drive."""
        config = GoogleDriveConfig()
        
        # Verifica dependências
        if not self._check_google_drive_dependencies():
            config.status = GoogleDriveStatus.ERROR
            config.error_message = "Dependências do Google Drive não disponíveis"
            return config
        
        # Verifica arquivo de credenciais
        credentials_file = self._check_credentials_file()
        if credentials_file:
            if self._validate_credentials_file(credentials_file):
                config.credentials_file = credentials_file
                config.enabled = True
            else:
                config.status = GoogleDriveStatus.ERROR
                config.error_message = "Arquivo de credenciais inválido"
                return config
        else:
            # Cria arquivo de exemplo
            self._create_sample_credentials_file()
            config.status = GoogleDriveStatus.NOT_CONFIGURED
            config.error_message = "Arquivo de credenciais não encontrado. Use o arquivo de exemplo criado."
            return config
        
        # Verifica arquivo de token
        token_file = self._check_token_file()
        if token_file:
            config.token_file = token_file
            config.status = GoogleDriveStatus.CONFIGURED
        else:
            config.status = GoogleDriveStatus.NOT_CONFIGURED
            config.error_message = "Token de autenticação não encontrado. Execute a autenticação primeiro."
        
        return config
    
    def _save_google_drive_status(self, config: GoogleDriveConfig) -> None:
        """Salva status da configuração do Google Drive."""
        status = self.load_status()
        status.update({
            "google_drive_configured": config.status == GoogleDriveStatus.CONFIGURED,
            "google_drive_available": config.enabled,
            "google_drive_status": config.status.value,
            "google_drive_error": config.error_message,
            "google_drive_credentials_file": str(config.credentials_file) if config.credentials_file else None,
            "google_drive_token_file": str(config.token_file) if config.token_file else None,
            "google_drive_folder_id": config.folder_id
        })
        self.save_status(status)
    
    def _print_google_drive_summary(self, config: GoogleDriveConfig) -> None:
        """Imprime resumo da configuração do Google Drive."""
        print("📊 Resumo da Configuração Google Drive:")
        print(f"   ☁️ Status: {config.status.value}")
        print(f"   🔑 Habilitado: {'✅' if config.enabled else '❌'}")
        print(f"   📄 Credenciais: {'✅' if config.credentials_file else '❌'}")
        print(f"   🎫 Token: {'✅' if config.token_file else '❌'}")
        
        if config.error_message:
            print(f"   ⚠️ Erro: {config.error_message}")
    
    def execute(self) -> bool:
        """Executa a etapa 2."""
        print("☁️ Configurando Google Drive...")
        print()
        
        # Configura Google Drive
        config = self._configure_google_drive()
        
        # Salva status
        self._save_google_drive_status(config)
        
        # Mostra resumo
        self._print_google_drive_summary(config)
        print()
        
        if config.status == GoogleDriveStatus.CONFIGURED:
            self.print_success("Google Drive configurado com sucesso")
            return True
        elif config.status == GoogleDriveStatus.NOT_CONFIGURED:
            self.print_warning("Google Drive não configurado - use o arquivo de exemplo para configurar")
            return True  # Não é um erro, apenas não configurado
        else:
            self.print_error(f"Erro na configuração do Google Drive: {config.error_message}")
            return False
