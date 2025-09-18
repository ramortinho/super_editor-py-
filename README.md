# 🎬 Super Editor - Processamento de Vídeos Local

Sistema completo para processamento automático de vídeos com alinhamento por áudio e texto.

## 🚀 Início Rápido

### 1. Instalação Automática
```bash
python scripts/install.py
```

### 2. Ativar Ambiente Virtual
```bash
# Opção 1: Ativação Manual
# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate

# Opção 2: Script Automático (Recomendado)
python scripts/activate_venv.py --etapa 0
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

### Usar Script de Ativação Automática
```bash
# Executa qualquer comando com venv ativado automaticamente
python scripts/activate_venv.py --etapa 0
python scripts/activate_venv.py --pipeline 0 5
python scripts/activate_venv.py --status
```

## 📁 Estrutura

```
super_editor/
├── super_editor.py      # Gerenciador principal
├── requirements.txt     # Dependências Python
├── core/               # Classes base e gerenciador
│   ├── base.py         # BaseEtapa e EtapaManager
│   └── __init__.py
├── etapas/             # Etapas do processamento
│   ├── etapa0.py até etapa10.py
│   └── __init__.py
├── utils/              # Utilitários especializados
│   ├── audio.py        # Funções de áudio
│   ├── video.py        # Funções de vídeo
│   ├── file.py         # Funções de arquivo
│   ├── general.py      # Funções gerais
│   └── __init__.py
├── status/             # Sistema de status modular
│   ├── status_manager.py
│   └── *.json          # Arquivos de status específicos
├── scripts/            # Scripts utilitários
│   ├── install.py      # Instalação automática
│   ├── activate_venv.py # Ativação automática do venv
│   ├── migrate_status.py
│   ├── cleanup_*.py
│   └── __init__.py
├── workspace/          # Área de trabalho
│   ├── sources/        # Vídeos de entrada
│   └── outputs/        # Vídeos processados
├── credentials/        # Credenciais Google Drive
├── colab/             # Código original do Colab
└── venv/              # Ambiente virtual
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
