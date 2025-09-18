#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Etapa 9D - Mesclar Final com Teaser
=====================================

Mescla o vídeo final_turbo com o teaser que já tem BGM.
Cria uma versão final completa com teaser + conteúdo principal.
"""

import os
import json
import time
import subprocess
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from core.base import BaseEtapa
from utils.general import run_cmd, safe_remove, get_video_duration

# Flags FFmpeg
FF_BASE = ["-hide_banner", "-loglevel", "error"]
FF_NOPROMPT = ["-nostdin"]

@dataclass
class MergeConfig:
    """Configurações para mesclagem final."""
    final_turbo_name: str = "turbo_optimized.mp4"  # Usa o arquivo gerado pela Etapa 8
    teaser_bgm_name: str = "teaser_final_with_bgm.mp4"
    output_name: str = "final_complete_with_teaser.mp4"
    audio_sr: int = 48000
    audio_ch: int = 2
    audio_br: str = "192k"
    video_preset: str = "fast"
    video_crf: int = 23
    video_pix_fmt: str = "yuv420p"

class MergeStatus(Enum):
    """Status da mesclagem final."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class MergeResult:
    """Resultado da mesclagem final."""
    status: MergeStatus
    output_path: str
    final_turbo_path: str
    teaser_bgm_path: str
    final_duration: float
    teaser_duration: float
    total_duration: float
    processing_time: float
    file_size: int
    error_message: str = ""

class FinalMerger:
    """Mesclador de vídeo final com teaser."""
    
    def __init__(self, workspace_root: Path, config: MergeConfig = None):
        self.workspace_root = workspace_root
        self.outputs_dir = workspace_root / "outputs"
        self.config = config or MergeConfig()
        self.logs_dir = Path("logs")
        self.logs_dir.mkdir(exist_ok=True)
    
    def _get_log_path(self, strategy_name: str) -> Path:
        """Gera caminho para log com timestamp."""
        timestamp = int(time.time())
        return self.logs_dir / f"9d_{strategy_name}_{timestamp}.log"
    
    def _save_log(self, log_path: Path, cmd: list, code: int, out: str, err: str) -> None:
        """Salva log de execução."""
        try:
            with open(log_path, 'w', encoding='utf-8') as f:
                f.write(f"Comando: {' '.join(cmd)}\n\n")
                f.write(f"Exit code: {code}\n")
                f.write(f"STDOUT: {out}\n")
                f.write(f"STDERR: {err}\n")
        except Exception:
            pass
    
    def merge_final_with_teaser(self) -> MergeResult:
        """Mescla final_turbo com teaser que tem BGM."""
        start_time = time.time()
        
        try:
            print("🎬 Iniciando mesclagem final...")
            
            # 1. Verifica se os arquivos existem
            final_turbo_path = self.outputs_dir / self.config.final_turbo_name
            if not final_turbo_path.exists():
                # Tenta na subpasta turbo_optimized
                final_turbo_path = self.outputs_dir / "turbo_optimized" / self.config.final_turbo_name
            
            teaser_bgm_path = self.outputs_dir / self.config.teaser_bgm_name
            
            if not final_turbo_path.exists():
                return MergeResult(
                    status=MergeStatus.FAILED,
                    output_path="",
                    final_turbo_path="",
                    teaser_bgm_path="",
                    final_duration=0.0,
                    teaser_duration=0.0,
                    total_duration=0.0,
                    processing_time=0.0,
                    file_size=0,
                    error_message=f"Arquivo não encontrado: {self.config.final_turbo_name}"
                )
            
            if not teaser_bgm_path.exists():
                return MergeResult(
                    status=MergeStatus.FAILED,
                    output_path="",
                    final_turbo_path="",
                    teaser_bgm_path="",
                    final_duration=0.0,
                    teaser_duration=0.0,
                    total_duration=0.0,
                    processing_time=0.0,
                    file_size=0,
                    error_message=f"Arquivo não encontrado: {self.config.teaser_bgm_name}"
                )
            
            print(f"✅ Arquivos encontrados:")
            print(f"   - {final_turbo_path.name} ({self._format_size(final_turbo_path.stat().st_size)})")
            print(f"   - {teaser_bgm_path.name} ({self._format_size(teaser_bgm_path.stat().st_size)})")
            
            # 2. Obtém durações
            final_duration = get_video_duration(str(final_turbo_path))
            teaser_duration = get_video_duration(str(teaser_bgm_path))
            
            if not final_duration or not teaser_duration:
                return MergeResult(
                    status=MergeStatus.FAILED,
                    output_path="",
                    final_turbo_path=str(final_turbo_path),
                    teaser_bgm_path=str(teaser_bgm_path),
                    final_duration=final_duration or 0.0,
                    teaser_duration=teaser_duration or 0.0,
                    total_duration=0.0,
                    processing_time=0.0,
                    file_size=0,
                    error_message="Não foi possível obter durações dos arquivos"
                )
            
            print(f"⏱️ Durações:")
            print(f"   - Final Turbo: {self._format_duration(final_duration)}")
            print(f"   - Teaser BGM: {self._format_duration(teaser_duration)}")
            
            # 3. Mescla os arquivos
            output_path = self.outputs_dir / self.config.output_name
            success = self._merge_videos(str(final_turbo_path), str(teaser_bgm_path), str(output_path), final_duration, teaser_duration)
            
            processing_time = time.time() - start_time
            
            if success and output_path.exists():
                file_size = output_path.stat().st_size
                total_duration = final_duration + teaser_duration
                
                return MergeResult(
                    status=MergeStatus.COMPLETED,
                    output_path=str(output_path),
                    final_turbo_path=str(final_turbo_path),
                    teaser_bgm_path=str(teaser_bgm_path),
                    final_duration=final_duration,
                    teaser_duration=teaser_duration,
                    total_duration=total_duration,
                    processing_time=processing_time,
                    file_size=file_size
                )
            else:
                return MergeResult(
                    status=MergeStatus.FAILED,
                    output_path="",
                    final_turbo_path=str(final_turbo_path),
                    teaser_bgm_path=str(teaser_bgm_path),
                    final_duration=final_duration,
                    teaser_duration=teaser_duration,
                    total_duration=0.0,
                    processing_time=processing_time,
                    file_size=0,
                    error_message="Falha na mesclagem de vídeos"
                )
                
        except Exception as e:
            processing_time = time.time() - start_time
            return MergeResult(
                status=MergeStatus.FAILED,
                output_path="",
                final_turbo_path="",
                teaser_bgm_path="",
                final_duration=0.0,
                teaser_duration=0.0,
                total_duration=0.0,
                processing_time=processing_time,
                file_size=0,
                error_message=str(e)
            )
    
    def _merge_videos(self, final_turbo_path: str, teaser_bgm_path: str, output_path: str, 
                     final_duration: float, teaser_duration: float) -> bool:
        """Mescla os vídeos usando FFmpeg com múltiplas estratégias."""
        try:
            safe_remove(output_path)
            
            print(f"🎬 Concatenando teaser + final_turbo...")
            print(f"   🎬 Teaser BGM: {Path(teaser_bgm_path).name} (primeiro)")
            print(f"   📁 Final Turbo: {Path(final_turbo_path).name} (segundo)")
            print(f"   📤 Saída: {Path(output_path).name}")
            
            # Estratégia 1: Concat demuxer com -c copy (preserva qualidade máxima)
            print("   ⚡ Estratégia 1: Concat demuxer com -c copy (qualidade máxima)")
            if self._try_concat_copy(teaser_bgm_path, final_turbo_path, output_path):
                return True
            
            # Estratégia 2: Concat demuxer com re-encoding mínimo
            print("   ⚡ Estratégia 2: Concat demuxer com re-encoding mínimo")
            if self._try_concat_reencode(teaser_bgm_path, final_turbo_path, output_path):
                return True
            
            # Estratégia 3: Filter complex (como bloco9d.py)
            print("   ⚡ Estratégia 3: Filter complex (normalização H.265)")
            if self._try_filter_complex(teaser_bgm_path, final_turbo_path, output_path):
                return True
            
            print("❌ Todas as estratégias falharam")
            return False
                
        except Exception as e:
            print(f"❌ Erro na mesclagem: {e}")
            return False
    
    def _try_concat_copy(self, teaser_path: str, final_path: str, output_path: str) -> bool:
        """Tenta concatenação com -c copy (qualidade máxima)."""
        try:
            # Cria lista de arquivos
            list_file = str(Path(output_path).parent / "_concat_list.txt")
            with open(list_file, 'w', encoding='utf-8') as f:
                f.write(f"file '{Path(teaser_path).resolve()}'\n")
                f.write(f"file '{Path(final_path).resolve()}'\n")
            
            cmd = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", list_file,
                "-c", "copy",  # Preserva qualidade máxima
                str(output_path)
            ]
            
            print("🚧 Executando concat com -c copy...")
            code, out, err = run_cmd(cmd, timeout=600)
            
            # Salva log
            log_path = self._get_log_path("concat_copy")
            self._save_log(log_path, cmd, code, out, err)
            
            safe_remove(list_file)
            
            if code == 0 and Path(output_path).exists():
                print("✅ Concat com -c copy bem-sucedido!")
                print(f"📝 Log: {log_path}")
                return True
            else:
                print(f"⚠️ Concat com -c copy falhou: {err[:100] if err else 'Erro desconhecido'}")
                return False
                
        except Exception as e:
            print(f"⚠️ Erro no concat copy: {e}")
            return False
    
    def _try_concat_reencode(self, teaser_path: str, final_path: str, output_path: str) -> bool:
        """Tenta concatenação com re-encoding mínimo."""
        try:
            # Cria lista de arquivos
            list_file = str(Path(output_path).parent / "_concat_list.txt")
            with open(list_file, 'w', encoding='utf-8') as f:
                f.write(f"file '{Path(teaser_path).resolve()}'\n")
                f.write(f"file '{Path(final_path).resolve()}'\n")
            
            cmd = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", list_file,
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",  # Qualidade muito alta
                "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart",
                str(output_path)
            ]
            
            print("🚧 Executando concat com re-encoding...")
            code, out, err = run_cmd(cmd, timeout=1200)
            
            # Salva log
            log_path = self._get_log_path("concat_reencode")
            self._save_log(log_path, cmd, code, out, err)
            
            safe_remove(list_file)
            
            if code == 0 and Path(output_path).exists():
                print("✅ Concat com re-encoding bem-sucedido!")
                print(f"📝 Log: {log_path}")
                return True
            else:
                print(f"⚠️ Concat com re-encoding falhou: {err[:100] if err else 'Erro desconhecido'}")
                return False
                
        except Exception as e:
            print(f"⚠️ Erro no concat reencode: {e}")
            return False
    
    def _try_filter_complex(self, teaser_path: str, final_path: str, output_path: str) -> bool:
        """Tenta filter complex (como bloco9d.py)."""
        try:
            cmd = [
                "ffmpeg", "-y",
                "-i", str(teaser_path),
                "-i", str(final_path),
                "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[outv][outa]",
                "-map", "[outv]",
                "-map", "[outa]",
                "-c:v", "libx265", "-preset", "fast", "-crf", "18",  # Qualidade muito alta
                "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart",
                str(output_path)
            ]
            
            print("🚧 Executando filter complex...")
            code, out, err = run_cmd(cmd, timeout=1200)
            
            # Salva log
            log_path = self._get_log_path("filter_complex")
            self._save_log(log_path, cmd, code, out, err)
            
            if code == 0 and Path(output_path).exists():
                print("✅ Filter complex bem-sucedido!")
                print(f"📝 Log: {log_path}")
                return True
            else:
                print(f"⚠️ Filter complex falhou: {err[:100] if err else 'Erro desconhecido'}")
                return False
                
        except Exception as e:
            print(f"⚠️ Erro no filter complex: {e}")
            return False
    
    def _format_duration(self, seconds: float) -> str:
        """Formata duração em HH:MM:SS."""
        if seconds < 0:
            return "00:00:00"
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds = int(seconds % 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    
    def _format_size(self, bytes_size: int) -> str:
        """Formata tamanho em unidades humanas."""
        if bytes_size == 0:
            return "0 B"
        units = ["B", "KB", "MB", "GB", "TB"]
        size = float(bytes_size)
        i = 0
        while size >= 1024 and i < len(units) - 1:
            size /= 1024.0
            i += 1
        return f"{size:.1f} {units[i]}"

class Etapa9D(BaseEtapa):
    """Etapa 9D: Mesclar Final com Teaser."""
    
    def __init__(self):
        super().__init__(
            etapa_id=9.2,
            nome="Mesclar Final com Teaser",
            descricao="Mescla vídeo final_turbo com teaser que tem BGM"
        )
        self.config = MergeConfig()
    
    def execute(self) -> bool:
        """Executa a etapa 9D."""
        print("🎬 Mesclando final com teaser...")
        print()
        
        # Verifica dependências
        if not self._check_dependencies():
            return False
        
        # Obtém configurações
        status = self.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        
        # Cria mesclador
        merger = FinalMerger(workspace_root, self.config)
        
        # Mescla vídeos
        result = merger.merge_final_with_teaser()
        
        # Salva status
        self._save_merge_status(status, result)
        
        if result.status == MergeStatus.COMPLETED:
            self.print_success(f"Mesclagem final concluída: {Path(result.output_path).name}")
            self.print_success(f"Arquivo: {result.output_path}")
            self.print_success(f"Tamanho: {merger._format_size(result.file_size)}")
            self.print_success(f"Duração total: {merger._format_duration(result.total_duration)}")
            self.print_success(f"Tempo de processamento: {result.processing_time:.1f}s")
            return True
        else:
            self.print_error(f"Falha na mesclagem final: {result.error_message}")
            return False
    
    def _check_dependencies(self) -> bool:
        """Verifica dependências."""
        status = self.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        outputs_dir = workspace_root / "outputs"
        
        # Verifica se os arquivos existem fisicamente
        final_turbo_path = outputs_dir / self.config.final_turbo_name
        if not final_turbo_path.exists():
            # Tenta na subpasta turbo_optimized
            final_turbo_path = outputs_dir / "turbo_optimized" / self.config.final_turbo_name
        
        teaser_bgm_path = outputs_dir / self.config.teaser_bgm_name
        
        if not final_turbo_path.exists():
            self.print_error(f"Arquivo não encontrado: {self.config.final_turbo_name}")
            self.print_error("Execute primeiro a etapa 7 ou 8 para gerar o vídeo turbo.")
            return False
        
        if not teaser_bgm_path.exists():
            self.print_error(f"Arquivo não encontrado: {self.config.teaser_bgm_name}")
            self.print_error("Execute primeiro a etapa 9.1 para gerar o teaser com BGM.")
            return False
        
        print(f"✅ Arquivos de dependência encontrados:")
        print(f"   - {final_turbo_path.name}")
        print(f"   - {teaser_bgm_path.name}")
        
        return True
    
    def _save_merge_status(self, status: Dict, result: MergeResult) -> None:
        """Salva status da mesclagem final."""
        merge_status = {
            "final_merge_available": result.status == MergeStatus.COMPLETED,
            "final_merge_implemented": True,
            "final_merge_result": {
                "output_path": result.output_path,
                "final_turbo_path": result.final_turbo_path,
                "teaser_bgm_path": result.teaser_bgm_path,
                "final_duration": result.final_duration,
                "teaser_duration": result.teaser_duration,
                "total_duration": result.total_duration,
                "processing_time": result.processing_time,
                "file_size": result.file_size,
                "status": result.status.value,
                "error": result.error_message
            }
        }
        
        status["final_merge"] = merge_status
        self.save_status(status)
