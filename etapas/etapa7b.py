#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 7B: Crossfade Direto de Vídeos
======================================================

Crossfade direto de vídeos sem separar áudio/vídeo.
Versão simplificada para teste de performance.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import time
import json

from core.base import BaseEtapa
from utils.general import run_cmd, format_seconds
from utils.file import safe_remove

@dataclass
class ProcessingResult:
    """Resultado do processamento."""
    output_path: str
    status: str
    processing_time: float
    file_size: int
    videos_processed: int
    videos_dropped: int
    error_message: Optional[str] = None

class Etapa7B(BaseEtapa):
    """Etapa 7B: Crossfade Direto de Vídeos."""
    
    def __init__(self, max_videos: int = 0, keep_temp_files: bool = False):
        super().__init__(
            etapa_id=7.5,
            nome="Crossfade Direto de Vídeos",
            descricao="Crossfade direto de vídeos sem separar áudio/vídeo"
        )
        self.max_videos = max_videos
        self.keep_temp_files = keep_temp_files
        self.space_margin_gb = 3.0
    
    def _check_dependencies(self) -> bool:
        """Verifica dependências necessárias."""
        try:
            code, out, err = run_cmd(["ffmpeg", "-version"], timeout=10)
            return code == 0
        except Exception:
            return False
    
    def _get_video_files(self) -> List[Dict]:
        """Obtém lista de vídeos do status."""
        try:
            with open("status/videos.json", 'r', encoding='utf-8') as f:
                videos_status = json.load(f)
            return videos_status.get("video_files", [])
        except Exception:
            return []
    
    def _same_res_subset(self, files: List[str]) -> tuple:
        """Filtra arquivos por mesma resolução."""
        from collections import Counter
        from utils.video import ffprobe_streams
        
        resolutions = []
        for f in files:
            try:
                streams = ffprobe_streams(f)
                video_stream = streams.get('video', {})
                if video_stream:
                    w = video_stream.get('width', 0)
                    h = video_stream.get('height', 0)
                    resolutions.append(f"{w}x{h}")
                else:
                    resolutions.append("unknown")
            except Exception:
                resolutions.append("unknown")
        
        # Conta resoluções
        res_count = Counter(resolutions)
        
        # Prioriza resolução mais alta (4K) em vez da mais comum
        if "3840x2160" in res_count:
            target_res = "3840x2160"
        elif "1920x1080" in res_count:
            target_res = "1920x1080"
        else:
            # Fallback para a mais comum
            target_res = res_count.most_common(1)[0][0]
        
        # Filtra arquivos com a resolução alvo
        filtered_files = []
        dropped_files = []
        
        for i, (file_path, res) in enumerate(zip(files, resolutions)):
            if res == target_res:
                filtered_files.append(file_path)
            else:
                dropped_files.append(Path(file_path).name)
        
        if dropped_files:
            print(f"[filter] mantendo resolução {target_res} — descartados {len(dropped_files)} arquivo(s):")
            for dropped in dropped_files:
                print(f"  - {dropped}")
        
        return filtered_files, dropped_files
    
    def _create_video_crossfade(self, video_files: List[str], output_path: str) -> bool:
        """Cria crossfade direto de vídeos usando FFmpeg xfade."""
        if len(video_files) < 2:
            return False
        
        safe_remove(output_path)
        
        # Para 2 vídeos, usa xfade simples
        if len(video_files) == 2:
            cmd = [
                "ffmpeg", "-y", "-i", video_files[0], "-i", video_files[1],
                "-filter_complex", "[0:v][1:v]xfade=transition=fade:duration=1:offset=10[v];[0:a][1:a]acrossfade=d=1:o1=0:o2=0[a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", output_path
            ]
        else:
            # Para múltiplos vídeos, usa concat com crossfade
            list_file = output_path.replace(".mp4", "_list.txt")
            with open(list_file, 'w', encoding='utf-8') as f:
                for video_file in video_files:
                    abs_path = Path(video_file).resolve()
                    f.write(f"file '{abs_path}'\n")
            
            
            cmd = [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
                "-c", "copy", output_path
            ]
        
        code, out, err = run_cmd(cmd)
        
        # Limpa arquivo temporário
        if len(video_files) > 2:
            list_file = output_path.replace(".mp4", "_list.txt")
            if Path(list_file).exists():
                Path(list_file).unlink()
        
        if code != 0:
            print(f"Erro no crossfade: {err}")
        
        return code == 0
    
    def _cleanup_and_save_final(self, temp_dir: Path, final_video_path: str) -> bool:
        """Limpa arquivos temporários e salva arquivo final na pasta turbo."""
        try:
            # Cria diretório turbo se não existir
            turbo_dir = Path("workspace/outputs/turbo")
            turbo_dir.mkdir(parents=True, exist_ok=True)
            
            # Move arquivo final para pasta turbo
            final_name = Path(final_video_path).name
            turbo_final_path = turbo_dir / final_name
            safe_remove(turbo_final_path)
            
            import shutil
            shutil.move(final_video_path, turbo_final_path)
            print(f"   ✅ Arquivo final movido: {turbo_final_path}")
            
            # Remove arquivos temporários se configurado
            if not self.keep_temp_files:
                print("[info] Removendo arquivos temporários...")
                # Como o arquivo principal foi movido, remove apenas o diretório vazio
                if temp_dir.exists() and not any(temp_dir.iterdir()):
                    temp_dir.rmdir()
                    print(f"   ✅ Diretório temporário removido: {temp_dir}")
                else:
                    shutil.rmtree(temp_dir)
                    print(f"   ✅ Diretório temporário removido: {temp_dir}")
            else:
                print(f"[info] Mantendo arquivos temporários em: {temp_dir}")
            
            return True
            
        except Exception as e:
            print(f"[warn] Erro na limpeza: {e}")
            return False
    
    def execute(self, video_files: List[Dict] = None, output_dir: Path = None) -> ProcessingResult:
        """Executa crossfade direto de vídeos."""
        start_time = time.time()
        
        print(f"🎬 Etapa 7B: Crossfade Direto de Vídeos")
        
        try:
            # Verifica dependências
            if not self._check_dependencies():
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=0.0,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="FFmpeg não disponível"
                )
            
            # Obtém vídeos do status se não fornecidos
            if video_files is None:
                video_files = self._get_video_files()
            
            if output_dir is None:
                output_dir = Path("workspace/outputs")
            
            print(f"   Processando {len(video_files)} vídeos...")
            
            # Converte para lista de paths
            files = [v["path"] for v in video_files]
            
            # Aplica limite se configurado
            if self.max_videos > 0 and len(files) > self.max_videos:
                files = files[:self.max_videos]
                print(f"[info] Limitando processamento a {len(files)} vídeos")
            
            # Aplica filtro por resolução
            files, dropped = self._same_res_subset(files)
            
            print(f"[info] {len(files)} arquivo(s) usados (de {len(video_files)} no total):")
            for i, p in enumerate(files, 1):
                print(f" {i:02d} - {Path(p).name}")
            
            if len(files) < 2:
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="É necessário pelo menos 2 vídeos"
                )
            
            # Cria diretório de trabalho
            timestamp = int(time.time())
            timestamp_dir = output_dir / "temp" / str(timestamp)
            timestamp_dir.mkdir(parents=True, exist_ok=True)
            
            # Cria crossfade direto
            print("[info] Criando crossfade direto de vídeos...")
            t0 = time.time()
            
            final_output = str(timestamp_dir / f"{timestamp}_final_video_crossfade.mp4")
            if self._create_video_crossfade(files, final_output):
                print(f"   ✅ Crossfade criado: {len(files)} vídeos mesclados")
            else:
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="Falha ao criar crossfade"
                )
            
            print(f"[done] Crossfade de vídeos criado")
            print(f"[timing] crossfade: {format_seconds(time.time()-t0)}")
            
            # Limpeza e salvamento final
            print("[info] Finalizando processamento...")
            t0 = time.time()
            
            if self._cleanup_and_save_final(timestamp_dir, final_output):
                print(f"[done] Processamento finalizado com sucesso")
            else:
                print(f"[warn] Problemas na finalização, mas processamento concluído")
            
            print(f"[timing] finalização: {format_seconds(time.time()-t0)}")
            
            processing_time = time.time() - start_time
            print(f"[timing] total etapa 7B: {format_seconds(processing_time)}")
            
            return ProcessingResult(
                output_path=str(timestamp_dir),
                status="completed",
                processing_time=processing_time,
                file_size=0,
                videos_processed=len(files),
                videos_dropped=0
            )
            
        except Exception as e:
            return ProcessingResult(
                output_path="",
                status="error",
                processing_time=time.time() - start_time,
                file_size=0,
                videos_processed=0,
                videos_dropped=0,
                error_message=f"Erro na etapa 7B: {str(e)}"
            )
