#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para ativar ambiente virtual e executar comandos
"""

import os
import sys
import subprocess
from pathlib import Path

def activate_and_run():
    """Ativa o ambiente virtual e executa o super_editor.py"""
    venv_path = Path("venv")
    
    if not venv_path.exists():
        print("❌ Ambiente virtual 'venv' não encontrado")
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
    
    # Prepara o comando para ativar o venv e executar o super_editor
    if os.name == 'nt':  # Windows
        cmd = f'"{activate_script}" && python super_editor.py {" ".join(sys.argv[1:])}'
        # Usa cmd.exe para executar o comando
        result = subprocess.run(cmd, shell=True, cwd=Path.cwd())
    else:  # Linux/Mac
        cmd = f'source "{activate_script}" && python super_editor.py {" ".join(sys.argv[1:])}'
        result = subprocess.run(cmd, shell=True, executable='/bin/bash', cwd=Path.cwd())
    
    return result.returncode == 0

if __name__ == "__main__":
    success = activate_and_run()
    sys.exit(0 if success else 1)
