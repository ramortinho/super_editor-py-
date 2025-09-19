#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor v2.0
===================

Sistema de Processamento de Vídeos Local
Arquitetura refatorada com classes e módulos organizados.
"""

import sys
import argparse
from pathlib import Path

# Adiciona o diretório atual ao path
sys.path.append(str(Path(__file__).parent))

from core.base import EtapaManager, BaseEtapa
from utils.cleanup import cleanup_workspace
from etapas.etapa0 import Etapa0
from etapas.etapa1 import Etapa1
from etapas.etapa2 import Etapa2
from etapas.etapa3 import Etapa3
from etapas.etapa4 import Etapa4
from etapas.etapa5 import Etapa5
from etapas.etapa7 import Etapa7
from etapas.etapa7b import Etapa7B
from etapas.etapa8 import Etapa8
from etapas.etapa8b import Etapa8B
from etapas.etapa8c import Etapa8C
from etapas.etapa9 import Etapa9
from etapas.etapa9c import Etapa9C
from etapas.etapa9d import Etapa9D
from etapas.etapa10 import Etapa10

def print_banner():
    """Imprime o banner do Super Editor."""
    print("=" * 60)
    print("🎬 Super Editor v2.0")
    print("   Sistema de Processamento de Vídeos Local")
    print("   Arquitetura Refatorada com Classes")
    print("=" * 60)

def print_etapas(manager: EtapaManager):
    """Imprime lista de etapas disponíveis."""
    etapas = manager.list_etapas()
    print("\n📋 Etapas Disponíveis:")
    print("-" * 40)
    
    for etapa_id, info in sorted(etapas.items()):
        etapa_id_str = f"{etapa_id:.1f}" if isinstance(etapa_id, float) else str(etapa_id)
        print(f"   {etapa_id_str:>4}. {info['nome']}")
        print(f"       {info['descricao']}")
        print()

def main():
    """Função principal do Super Editor v2."""
    parser = argparse.ArgumentParser(
        description="Super Editor v2.0 - Sistema de Processamento de Vídeos",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
            Exemplos de uso:
            python super_editor.py --etapa 0          # Executa etapa 0
            python super_editor.py --pipeline 0 5     # Executa pipeline das etapas 0-5
            python super_editor.py --status           # Mostra status atual
            python super_editor.py --list             # Lista etapas disponíveis
        """
    )
    
    parser.add_argument("--etapa", type=str, metavar="N",
                       help="Executa uma etapa específica (0-10, incluindo 9.1/9c ou 9.2/9d)")
    parser.add_argument("--pipeline", nargs=2, type=int, metavar=("INICIO", "FIM"),
                       help="Executa pipeline de etapas do INICIO ao FIM")
    parser.add_argument("--status", action="store_true",
                       help="Mostra status atual do workspace")
    parser.add_argument("--cleanup", action="store_true", 
                       help="Limpa arquivos temporários do workspace")
    parser.add_argument("--list", action="store_true",
                       help="Lista etapas disponíveis")
    parser.add_argument("--install", action="store_true",
                       help="Executa instalação de dependências")
    parser.add_argument("--model", type=str, default="large-v3",
                       choices=["tiny", "base", "small", "medium", "large", "large-v2", "large-v3"],
                       help="Modelo Whisper para transcrição (padrão: large-v3)")
    parser.add_argument("--mode", type=str, default="audio-crossfade",
                       choices=["audio-crossfade"],
                       help="Modo de execução da etapa 7 (padrão: audio-crossfade)")
    parser.add_argument("--max-videos", type=int, default=0,
                       help="Limite de vídeos para processar (0 = todos, padrão: 0)")
    parser.add_argument("--keep-temp", action="store_true",
                       help="Manter arquivos temporários após processamento")
    
    args = parser.parse_args()
    
    print_banner()
    
    # Cria gerenciador e registra etapas
    manager = EtapaManager()
    
    # Registra todas as etapas
    manager.register_etapa(Etapa0())
    manager.register_etapa(Etapa1())
    manager.register_etapa(Etapa2())
    manager.register_etapa(Etapa3())
    manager.register_etapa(Etapa4())
    manager.register_etapa(Etapa5(model_size=args.model))
    # Etapa 6 foi removida (normalização)
    manager.register_etapa(Etapa7(mode=args.mode, max_videos=args.max_videos, keep_temp_files=args.keep_temp))
    manager.register_etapa(Etapa7B(max_videos=args.max_videos, keep_temp_files=args.keep_temp))
    manager.register_etapa(Etapa8())
    manager.register_etapa(Etapa8B())
    manager.register_etapa(Etapa8C())
    manager.register_etapa(Etapa9())
    manager.register_etapa(Etapa9C())
    manager.register_etapa(Etapa9D())
    manager.register_etapa(Etapa10())
    
    # Processa argumentos
    if args.list:
        print_etapas(manager)
        return
    
    # Padroniza IDs de etapa (9c = 9.1, 9d = 9.2)
    if args.etapa and str(args.etapa).lower() == '9c':
        args.etapa = 9.1
    elif args.etapa and str(args.etapa).lower() == '9d':
        args.etapa = 9.2
    elif args.etapa:
        try:
            args.etapa = float(args.etapa)
        except ValueError:
            print(f"❌ ID de etapa inválido: {args.etapa}")
            return
    
    if args.status:
        # Usa uma etapa temporária para carregar o status
        temp_etapa = Etapa0()
        status = temp_etapa.load_status()
        
        print("\n📊 Status do Workspace:")
        print("-" * 30)
        for key, value in status.items():
            if isinstance(value, (list, dict)) and len(str(value)) > 100:
                print(f"   {key}: {type(value).__name__} ({len(value)} itens)")
            else:
                print(f"   {key}: {value}")
        return
    
    if args.cleanup:
        # Limpeza de arquivos temporários
        print("\n🧹 Limpeza do Workspace")
        print("-" * 30)
        
        temp_etapa = Etapa0()
        status = temp_etapa.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        
        stats = cleanup_workspace(workspace_root)
        
        print(f"\n📊 Resumo da Limpeza:")
        print(f"   Arquivos temporários: {stats['temp_files']}")
        print(f"   Outputs de etapas: {stats['etapa_outputs']}")
        print(f"   Total removido: {stats['total']}")
        return
    
    if args.install:
        print("\n🔧 Executando instalação de dependências...")
        success = manager.run_etapa(1)  # Etapa 1 é a instalação
        if success:
            print("✅ Instalação concluída com sucesso!")
        else:
            print("❌ Erro na instalação")
        return
    
    if args.etapa is not None:
        print(f"\n🚀 Executando Etapa {args.etapa}")
        print("-" * 40)
        
        success = manager.run_etapa(args.etapa)
        if not success:
            print(f"\n❌ Etapa {args.etapa} falhou")
            sys.exit(1)
        return
    
    if args.pipeline:
        inicio, fim = args.pipeline
        print(f"\n🚀 Executando Pipeline das Etapas {inicio}-{fim}")
        print("-" * 50)
        
        success = manager.run_pipeline(inicio, fim)
        if success:
            print(f"\n✅ Pipeline {inicio}-{fim} concluído com sucesso!")
        else:
            print(f"\n❌ Pipeline {inicio}-{fim} falhou")
            sys.exit(1)
        return
    
    # Se nenhum argumento foi fornecido, mostra ajuda
    print("\n❓ Nenhuma operação especificada")
    print("Use --help para ver as opções disponíveis")
    print("\n💡 Dica: Comece com 'python super_editor.py --etapa 0'")

if __name__ == "__main__":
    main()