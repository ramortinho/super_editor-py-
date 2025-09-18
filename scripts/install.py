#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🔧 Super Editor - Script de Instalação Automática
=================================================

Instala automaticamente todas as dependências e configura o ambiente.
"""

import os
import sys
import subprocess
import platform
from pathlib import Path

def print_banner():
    """Exibe o banner da instalação."""
    print("=" * 60)
    print("🔧 SUPER EDITOR - Instalação Automática")
    print("=" * 60)
    print()

def check_python_version():
    """Verifica a versão do Python."""
    print("🐍 Verificando versão do Python...")
    
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 8):
        print(f"❌ Python {version.major}.{version.minor} detectado.")
        print("   Requer Python 3.8 ou superior!")
        return False
    
    print(f"✅ Python {version.major}.{version.minor}.{version.micro} OK")
    return True

def create_venv():
    """Cria ambiente virtual se não existir."""
    print("\n📦 Verificando ambiente virtual...")
    
    venv_path = Path("venv")
    
    if venv_path.exists():
        print("✅ Ambiente virtual já existe")
        return True
    
    print("🔨 Criando ambiente virtual...")
    try:
        subprocess.run([sys.executable, "-m", "venv", "venv"], check=True)
        print("✅ Ambiente virtual criado")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Erro ao criar ambiente virtual: {e}")
        return False

def get_venv_python():
    """Retorna o caminho do Python no ambiente virtual."""
    if platform.system() == "Windows":
        return Path("venv/Scripts/python.exe")
    else:
        return Path("venv/bin/python")

def install_requirements():
    """Instala as dependências do requirements.txt."""
    print("\n📦 Instalando dependências Python...")
    
    venv_python = get_venv_python()
    
    if not venv_python.exists():
        print("❌ Ambiente virtual não encontrado!")
        return False
    
    requirements_file = Path("requirements.txt")
    if not requirements_file.exists():
        print("❌ Arquivo requirements.txt não encontrado!")
        return False
    
    try:
        # Atualiza pip primeiro
        print("  🔄 Atualizando pip...")
        subprocess.run([
            str(venv_python), "-m", "pip", "install", "--upgrade", "pip"
        ], check=True)
        
        # Instala dependências
        print("  📦 Instalando dependências...")
        subprocess.run([
            str(venv_python), "-m", "pip", "install", "-r", "requirements.txt"
        ], check=True)
        
        print("✅ Dependências instaladas com sucesso!")
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"❌ Erro ao instalar dependências: {e}")
        return False

def create_workspace():
    """Cria a estrutura do workspace."""
    print("\n📁 Criando estrutura do workspace...")
    
    workspace_root = Path("workspace")
    sources_dir = workspace_root / "sources"
    outputs_dir = workspace_root / "outputs"
    credentials_dir = Path("credentials")
    
    # Cria diretórios
    workspace_root.mkdir(exist_ok=True)
    sources_dir.mkdir(exist_ok=True)
    outputs_dir.mkdir(exist_ok=True)
    credentials_dir.mkdir(exist_ok=True)
    
    print(f"✅ Workspace criado em: {workspace_root}")
    print(f"📁 Sources: {sources_dir}")
    print(f"📁 Outputs: {outputs_dir}")
    print(f"🔑 Credentials: {credentials_dir}")
    
    return True

def create_etapa_files():
    """Cria os arquivos de etapa baseados nos blocos do Colab."""
    print("\n🔨 Criando arquivos de etapa...")
    
    # Lista de arquivos de etapa a serem criados
    etapas = [
        "etapa0.py", "etapa1.py", "etapa2.py", "etapa3.py", "etapa4.py",
        "etapa5.py", "etapa6.py", "etapa7.py", "etapa8.py", "etapa9.py", "etapa10.py"
    ]
    
    created_count = 0
    for etapa in etapas:
        if not Path(etapa).exists():
            # Cria arquivo básico da etapa
            with open(etapa, 'w', encoding='utf-8') as f:
                f.write(f'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - {etapa.replace('.py', '').upper()}
==================================================

Este arquivo será preenchido com o conteúdo do bloco correspondente do Colab.
"""

print("🚧 Esta etapa ainda não foi implementada.")
print("   Execute: python super_editor.py --install para configurar.")
''')
            created_count += 1
    
    print(f"✅ {created_count} arquivos de etapa criados")
    return True

def check_ffmpeg():
    """Verifica se FFmpeg está instalado."""
    print("\n🎬 Verificando FFmpeg...")
    
    try:
        result = subprocess.run(["ffmpeg", "-version"], 
                              capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            version_line = result.stdout.splitlines()[0]
            print(f"✅ FFmpeg encontrado: {version_line}")
            return True
    except:
        pass
    
    print("⚠️ FFmpeg não encontrado!")
    print()
    print("📋 Para instalar FFmpeg:")
    if platform.system() == "Windows":
        print("   1. Chocolatey: choco install ffmpeg")
        print("   2. Baixar de: https://ffmpeg.org/download.html")
        print("   3. Adicionar ao PATH: C:\\ffmpeg\\bin")
    elif platform.system() == "Darwin":  # macOS
        print("   1. Homebrew: brew install ffmpeg")
    else:  # Linux
        print("   1. Ubuntu/Debian: sudo apt install ffmpeg")
        print("   2. CentOS/RHEL: sudo yum install ffmpeg")
    
    print("   4. Reiniciar o terminal após instalação")
    return False

def create_gitignore():
    """Cria arquivo .gitignore."""
    print("\n📝 Criando .gitignore...")
    
    gitignore_content = """# Super Editor - Arquivos ignorados
# =================================

# Ambiente virtual
venv/
.venv/

# Workspace (preserva sources)
workspace/outputs/
workspace/*.json
workspace/*.wav
workspace/*.mp4
workspace/*.txt
workspace/_*

# Credenciais
credentials/credentials.json
credentials/token.pickle

# Cache
.cache/
__pycache__/
*.pyc
*.pyo
*.pyd

# Logs
*.log

# Arquivos temporários
*.tmp
*.temp
.DS_Store
Thumbs.db

# IDE
.vscode/
.idea/
*.swp
*.swo

# Sistema
*.pid
"""
    
    with open(".gitignore", "w", encoding="utf-8") as f:
        f.write(gitignore_content)
    
    print("✅ .gitignore criado")
    return True

def create_readme():
    """Cria README.md."""
    print("\n📖 Criando README.md...")
    
    readme_content = """# 🎬 Super Editor - Processamento de Vídeos Local

Sistema completo para processamento automático de vídeos com alinhamento por áudio e texto.

## 🚀 Início Rápido

### 1. Instalação Automática
```bash
python install.py
```

### 2. Ativar Ambiente Virtual
```bash
# Windows
venv\\Scripts\\activate

# Linux/Mac
source venv/bin/activate
```

### 3. Executar Aplicação
```bash
python super_editor.py
```

## 📋 Uso

### Menu Interativo
```bash
python super_editor.py
```

### Executar Etapa Específica
```bash
python super_editor.py --etapa 0
```

### Pipeline Completo
```bash
python super_editor.py --pipeline
```

### Verificar Status
```bash
python super_editor.py --status
```

## 📁 Estrutura

```
super_editor/
├── super_editor.py      # Gerenciador principal
├── install.py           # Script de instalação
├── requirements.txt     # Dependências Python
├── etapa0.py até etapa10.py  # Etapas do processamento
├── workspace/           # Área de trabalho
│   ├── sources/         # Vídeos de entrada
│   └── outputs/         # Vídeos processados
├── credentials/         # Credenciais Google Drive
└── venv/               # Ambiente virtual
```

## ⚙️ Pré-requisitos

- Python 3.8+
- FFmpeg instalado
- Google Drive API (opcional)

## 📝 Notas

- Execute as etapas em ordem sequencial
- Etapa 2 é opcional (funciona sem Google Drive)
- Vídeos suportados: MP4, MOV, M4V, MKV
- Ambiente virtual: `venv/`
"""
    
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(readme_content)
    
    print("✅ README.md criado")
    return True

def main():
    """Função principal da instalação."""
    print_banner()
    
    # Verifica Python
    if not check_python_version():
        sys.exit(1)
    
    # Cria ambiente virtual
    if not create_venv():
        sys.exit(1)
    
    # Instala dependências
    if not install_requirements():
        sys.exit(1)
    
    # Cria workspace
    if not create_workspace():
        sys.exit(1)
    
    # Cria arquivos de etapa
    if not create_etapa_files():
        sys.exit(1)
    
    # Verifica FFmpeg
    ffmpeg_ok = check_ffmpeg()
    
    # Cria arquivos auxiliares
    create_gitignore()
    create_readme()
    
    print("\n" + "="*60)
    print("🎉 INSTALAÇÃO CONCLUÍDA!")
    print("="*60)
    print()
    print("📋 Próximos passos:")
    print("1. Ative o ambiente virtual:")
    if platform.system() == "Windows":
        print("   venv\\Scripts\\activate")
    else:
        print("   source venv/bin/activate")
    print()
    print("2. Execute a aplicação:")
    print("   python super_editor.py")
    print()
    if not ffmpeg_ok:
        print("⚠️ Lembre-se de instalar FFmpeg antes de usar!")
    print("👋 Boa sorte com seu processamento de vídeos!")
    print()

if __name__ == "__main__":
    main()
