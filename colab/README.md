# 🎬 Super Editor - Processamento de Vídeos Local

Sistema completo para processamento automático de vídeos com alinhamento por áudio e texto.

## 📁 Estrutura do Projeto

```
super_editor/
├── colab/                    # Blocos do Google Colab (organizados)
│   ├── bloco0.py            # Configuração do ambiente
│   ├── bloco1.py            # Instalação de dependências
│   ├── bloco2.py            # Configuração Google Drive + pastas
│   ├── bloco3.py            # Utilitários (ffprobe, verificação)
│   ├── bloco4.py            # Alinhamento por áudio (GCC-PHAT)
│   ├── bloco5.py            # Alinhamento por texto (Whisper)
│   ├── bloco6.py            # Normalização de vídeos
│   ├── bloco7.py            # Turbo com crossfade
│   ├── bloco8.py            # Turbo mesma resolução
│   ├── bloco9.py            # Teaser automático
│   ├── bloco9b.py           # Teaser com LLM
│   ├── bloco9c.py           # Teaser avançado
│   └── bloco10.py           # Upload para Google Drive
├── credentials/              # Credenciais e tokens (protegidos)
│   ├── credentials.json     # Credenciais da API Google Drive
│   ├── token.pickle         # Token de autenticação salvo
│   ├── credentials.json.example  # Exemplo de credenciais
│   └── README.md            # Documentação de credenciais
├── workspace/               # Área de trabalho
│   ├── sources/             # Vídeos de entrada
│   ├── outputs/             # Vídeos processados
│   └── assets/              # Assets de áudio
├── venv/                    # Ambiente virtual Python
├── .gitignore              # Arquivos ignorados pelo Git
├── exemplo_uso.py          # Exemplo de uso completo
└── README.md               # Este arquivo
```

## 🚀 Como Usar

### 🎯 Aplicação Local (Recomendado)

#### Instalação Automática
```bash
# Instalação completa automatizada
python install.py

# Ativar ambiente virtual
venv\Scripts\activate  # Windows
# ou
source venv/bin/activate  # Linux/Mac

# Executar aplicação
python super_editor.py
```

#### Uso da Aplicação
```bash
# Menu interativo
python super_editor.py

# Executar etapa específica
python super_editor.py --etapa 0

# Pipeline completo
python super_editor.py --pipeline

# Verificar status
python super_editor.py --status
```

### 📱 Google Colab (Original)

#### 1. Configurar Ambiente
```python
exec(open('colab/bloco0.py').read())  # Configura ambiente
exec(open('colab/bloco1.py').read())  # Instala dependências
```

#### 2. Configurar Google Drive (Opcional)
```python
exec(open('colab/bloco2.py').read())  # Configura Drive + pastas
```

#### 3. Processar Vídeos
```python
exec(open('colab/bloco3.py').read())  # Utilitários
exec(open('colab/bloco4.py').read())  # Alinhamento áudio
exec(open('colab/bloco5.py').read())  # Alinhamento texto
exec(open('colab/bloco6.py').read())  # Normalização
exec(open('colab/bloco7.py').read())  # Turbo crossfade
exec(open('colab/bloco8.py').read())  # Turbo mesma resolução
exec(open('colab/bloco9.py').read())  # Teaser automático
exec(open('colab/bloco10.py').read()) # Upload Drive
```

## ⚙️ Pré-requisitos

- Python 3.13+
- FFmpeg instalado
- Google Drive API (opcional)

## 📋 Dependências

- faster-whisper
- librosa
- soundfile
- rapidfuzz
- rich
- google-api-python-client

## 🎯 Funcionalidades

- ✅ Alinhamento automático por áudio
- ✅ Transcrição e alinhamento por texto
- ✅ Normalização de vídeos
- ✅ Crossfade inteligente
- ✅ Teaser automático
- ✅ Upload para Google Drive
- ✅ Processamento em lote
- ✅ Processamento local otimizado

## 🔧 Configuração Google Drive

### 📋 Passos Rápidos

1. **Acesse**: https://console.developers.google.com/
2. **Crie projeto**: "Super Editor Local"
3. **Ative API**: Google Drive API
4. **Crie credenciais**: OAuth 2.0 (Desktop)
5. **Baixe**: `credentials.json`
6. **Coloque**: Na pasta do projeto

### ✅ Verificação

Execute o Bloco 2 - ele fará a autenticação automaticamente.

### 🔒 Segurança

- `credentials/credentials.json` - Não compartilhe
- `credentials/token.pickle` - Específico da sua máquina
- Delete `credentials/token.pickle` para reautenticar
- Arquivos protegidos pelo `.gitignore`

## 📱 Aplicação Local

### ✅ Vantagens da Aplicação Local

- **Interface amigável** com menu interativo
- **Preservação de sources** (não baixa novamente)
- **Execução de etapas individuais** ou pipeline completo
- **Configuração automática** do ambiente
- **Logs detalhados** e tratamento de erros
- **Otimizado para Windows** com detecção de hardware

### 🚀 Início Rápido Local

```bash
# 1. Instalação automática
python install.py

# 2. Ativar ambiente virtual
venv\Scripts\activate

# 3. Executar aplicação
python super_editor.py

# 4. Colocar vídeos em workspace/sources/
# 5. Executar pipeline completo
```

### 📁 Arquivos da Aplicação Local

- `super_editor.py` - Gerenciador principal
- `etapa0.py` até `etapa10.py` - Etapas do processamento
- `install.py` - Script de instalação automática
- `requirements.txt` - Dependências Python
- `README_LOCAL.md` - Documentação detalhada

## 📝 Notas

- Execute os blocos em ordem sequencial
- Bloco 2 é opcional (funciona sem Google Drive)
- Vídeos suportados: MP4, MOV, M4V, MKV
- Processamento otimizado para Windows
- Ambiente virtual: `venv/`
- **Aplicação local preserva sources existentes**
