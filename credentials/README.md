# 🔐 Credenciais e Tokens

Esta pasta contém arquivos sensíveis de autenticação do Google Drive API.

## 📁 Arquivos

- `credentials.json` - Credenciais da API do Google Drive (não versionado)
- `token.pickle` - Token de autenticação salvo (não versionado)
- `credentials.json.example` - Exemplo de estrutura do arquivo de credenciais

## ⚠️ Importante

- **NUNCA** commite estes arquivos no Git
- Mantenha-os seguros e privados
- Use o arquivo `.example` como referência

## 🔧 Configuração

1. Copie `credentials.json.example` para `credentials.json`
2. Preencha com suas credenciais reais do Google Cloud Console
3. Execute o bloco de autenticação para gerar o `token.pickle`

## 🛡️ Segurança

Estes arquivos estão protegidos pelo `.gitignore` e não serão enviados para repositórios públicos.

