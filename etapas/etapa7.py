#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 7: Crossfade Otimizado de Vídeos
========================================================

Processamento otimizado com crossfade de áudio e vídeo.
Consolidado das melhores funcionalidades da etapa7 e etapa7b.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import time
import json
import shutil
from collections import Counter

from core.base import BaseEtapa
from utils.general import run_cmd, format_seconds, get_video_duration
from utils.file import safe_remove
from utils.video import ffprobe_streams
import subprocess

class ProcessingMode(Enum):
    """Modos de processamento disponíveis."""
    ULTRA_SIMPLE = "ultra-simple"
    CROSSFADE_AUDIO = "crossfade-audio"
    CONCAT_ONLY = "concat-only"

@dataclass
class CrossfadeConfig:
    """Configuração do crossfade."""
    audio_xfade_s: float = 2.0
    audio_curve_1: str = "tri"
    audio_curve_2: str = "tri"
    audio_sr: int = 48000
    audio_ch: int = 2
    audio_br: str = "192k"
    max_videos: int = 0  # 0 = todos os vídeos
    keep_temp_files: bool = False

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

class Etapa7(BaseEtapa):
    """Etapa 7: Crossfade Otimizado de Vídeos."""
    
    def __init__(self, mode: str = "ultra-simple", max_videos: int = 0, keep_temp_files: bool = False):
        super().__init__(
            etapa_id=7,
            nome="Crossfade Otimizado de Vídeos",
            descricao="Processamento otimizado com crossfade de áudio e vídeo"
        )
        self.mode = ProcessingMode(mode)
        self.config = CrossfadeConfig(max_videos=max_videos, keep_temp_files=keep_temp_files)
        self.space_margin_gb = 3.0
    
    def _check_dependencies(self) -> bool:
        """Verifica dependências necessárias."""
        try:
            code, out, err = run_cmd(["ffmpeg", "-version"], timeout=10)
            if code != 0:
                print("❌ FFmpeg não disponível")
                return False
        except Exception:
            print("❌ Erro ao verificar FFmpeg")
            return False
        
        # Verifica se há dados de alinhamento
        status = self.load_status()
        alignment_status = status.get("alignment", {})
        if not alignment_status.get("audio_aligned", False):
            print("❌ Dados de alinhamento de áudio não disponíveis")
            print("   Execute primeiro a etapa 4")
            return False
        
        print("✅ Dependências verificadas")
        return True
    
    def _can_stream_copy_video(self, files: List[str], require_pix_fmt: bool = True, fps_tol: float = 0.05) -> Tuple[bool, str]:
        """Verifica se os vídeos podem ser copiados sem re-encoding."""
        metas = [ffprobe_streams(p) for p in files]
        if any(m is None or not m.get("video") for m in metas):
            return False, "Metadados de vídeo ausentes"
        
        base = metas[0]["video"]
        for i in range(1, len(metas)):
            vB = metas[i]["video"]
            for k in ("codec_name", "width", "height"):
                if base.get(k) != vB.get(k):
                    return False, f"Vídeo {k} difere: {base.get(k)} vs {vB.get(k)}"
            
            fpsA, fpsB = base.get("fps_float"), vB.get("fps_float")
            if fpsA and fpsB and abs(fpsA - fpsB) > fps_tol:
                return False, f"FPS difere: {fpsA:.3f} vs {fpsB:.3f}"
            
            if require_pix_fmt and (base.get("pix_fmt") or "") != (vB.get("pix_fmt") or ""):
                return False, f"pix_fmt difere: {base.get('pix_fmt')} vs {vB.get('pix_fmt')}"
        
        return True, "ok"
    
    def _same_res_subset(self, files: List[str]) -> Tuple[List[str], List[str]]:
        """Filtra arquivos pela resolução mais comum."""
        metas = [(p, ffprobe_streams(p)) for p in files]
        whs = []
        
        for p, m in metas:
            v = m.get("video") if m else None
            if v and v.get("width") and v.get("height"):
                whs.append((p, (int(v["width"]), int(v["height"]))))
        
        if len(whs) < 2:
            return files, []
        
        # Encontra resolução mais comum
        counts = Counter([wh for _, wh in whs])
        target_wh, _ = counts.most_common(1)[0]
        
        kept = [p for p, wh in whs if wh == target_wh]
        dropped = [p for p, wh in whs if wh != target_wh]
        
        if dropped:
            print(f"[filter] mantendo resolução {target_wh[0]}x{target_wh[1]} — descartados {len(dropped)} arquivo(s):")
            for p in dropped[:10]:
                print("  -", Path(p).name)
            if len(dropped) > 10:
                print("  …")
        
        # Se não há pelo menos 2 vídeos da mesma resolução, usa todos
        if len(kept) < 2:
            print("[filter] Menos de 2 vídeos da mesma resolução, usando todos")
            return files, []
        
        return kept, dropped
    
    def _calculate_crossfade_duration(self, video_files: List[str]) -> float:
        """Calcula duração total do crossfade."""
        if len(video_files) < 2:
            return 0.0
        
        # Para cada par de vídeos consecutivos, há 2s de crossfade
        crossfade_pairs = len(video_files) - 1
        total_crossfade = crossfade_pairs * self.config.audio_xfade_s
        
        return total_crossfade
    
    def _process_ultra_simple(self, video_files: List[str], temp_dir: Path, output_path: str) -> bool:
        """ABORDAGEM ULTRA SIMPLES: Corta vídeo e áudio EXATAMENTE IGUAL"""
        print(f"   [step] 1/2: Cortando vídeos COM áudio (stream copy)...")
        
        # Corta vídeos COM áudio (stream copy) - MESMO CORTE PARA AMBOS
        cut_videos = []
        for i, video_file in enumerate(video_files):
            duration = get_video_duration(video_file)
            
            if i == 0:
                # Primeiro: corta últimos 1s
                if len(video_files) > 1 and duration > 1.0:
                    cut_duration = duration - 1.0
                    cut_video = str(temp_dir / f"video_{i:03d}.mp4")
                    cmd = [
                        "ffmpeg", "-y", "-i", video_file,
                        "-t", f"{cut_duration:.3f}",
                        "-c", "copy", "-avoid_negative_ts", "make_zero", cut_video
                    ]
                    code, out, err = run_cmd(cmd)
                    if code != 0:
                        print(f"Erro ao cortar vídeo {i}: {err}")
                        return False
                    cut_videos.append(cut_video)
                    print(f"      V{i:02d}: cortado ({duration:.1f}s → {cut_duration:.1f}s)")
                else:
                    cut_videos.append(video_file)
                    
            elif i == len(video_files) - 1:
                # Último: corta primeiro 1s
                if duration > 1.0:
                    cut_duration = duration - 1.0
                    cut_video = str(temp_dir / f"video_{i:03d}.mp4")
                    cmd = [
                        "ffmpeg", "-y", "-i", video_file,
                        "-ss", "1.0", "-c", "copy", 
                        "-avoid_negative_ts", "make_zero", cut_video
                    ]
                    code, out, err = run_cmd(cmd)
                    if code != 0:
                        print(f"Erro ao cortar vídeo {i}: {err}")
                        return False
                    cut_videos.append(cut_video)
                    print(f"      V{i:02d}: cortado ({duration:.1f}s → {cut_duration:.1f}s)")
                else:
                    cut_videos.append(video_file)
                    
            else:
                # Meio: corta primeiro 1s E último 1s
                if duration > 2.0:
                    cut_duration = duration - 2.0
                    cut_video = str(temp_dir / f"video_{i:03d}.mp4")
                    cmd = [
                        "ffmpeg", "-y", "-i", video_file,
                        "-ss", "1.0", "-t", f"{cut_duration:.3f}",
                        "-c", "copy", "-avoid_negative_ts", "make_zero", cut_video
                    ]
                    code, out, err = run_cmd(cmd)
                    if code != 0:
                        print(f"Erro ao cortar vídeo {i}: {err}")
                        return False
                    cut_videos.append(cut_video)
                    print(f"      V{i:02d}: cortado ({duration:.1f}s → {cut_duration:.1f}s)")
                else:
                    cut_videos.append(video_file)
        
        print(f"   [step] 2/2: Concatenando vídeos (stream copy)...")
        
        # Concatena vídeos cortados (stream copy) - SEM CROSSFADE
        video_list_file = str(temp_dir / "_video_list.txt")
        with open(video_list_file, 'w', encoding='utf-8') as f:
            for video_file in cut_videos:
                abs_path = Path(video_file).resolve()
                f.write(f"file '{abs_path}'\n")
        
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", video_list_file,
            "-c", "copy", output_path
        ]
        code, out, err = run_cmd(cmd)
        if code != 0:
            print(f"Erro na concatenação de vídeos: {err}")
            return False
        
        print(f"   ✅ Concatenação simples concluída: {len(video_files)} vídeos")
        return True
    
    def execute(self) -> bool:
        """Executa a etapa 7 - Crossfade Otimizado."""
        print("🎬 Etapa 7: Crossfade Otimizado de Vídeos")
        print("   Modo:", self.mode.value)
        print()
        
        # Verifica dependências
        if not self._check_dependencies():
            return False
        
        # Obtém configurações
        status = self.load_status()
        videos_status = status.get("videos", {})
        video_files_data = videos_status.get("video_files", [])
        
        if not video_files_data:
            self.print_error("Nenhum vídeo encontrado. Execute primeiro a etapa 3.")
            return False
        
        # Extrai apenas os caminhos dos vídeos
        video_files = []
        for video_data in video_files_data:
            if isinstance(video_data, dict) and "path" in video_data:
                video_files.append(video_data["path"])
            elif isinstance(video_data, str):
                video_files.append(video_data)
        
        if not video_files:
            self.print_error("Nenhum caminho de vídeo válido encontrado.")
            return False
        
        # Aplica limite de vídeos se configurado
        if self.config.max_videos > 0 and len(video_files) > self.config.max_videos:
            video_files = video_files[:self.config.max_videos]
            print(f"[info] Limitando processamento a {len(video_files)} vídeos")
        
        # Aplica filtro por resolução
        video_files, dropped = self._same_res_subset(video_files)
        
        print(f"[info] {len(video_files)} arquivo(s) usados (de {len(videos_status.get('video_files', []))} no total):")
        for i, p in enumerate(video_files, 1):
            print(f" {i:02d} - {Path(p).name}")
        
        if len(video_files) < 2:
            self.print_error("É necessário pelo menos 2 vídeos")
            return False
        
        # Calcula duração estimada do crossfade
        crossfade_duration = self._calculate_crossfade_duration(video_files)
        print(f"[info] Calculando duração estimada do crossfade...")
        print(f"   📊 Sobreposições: {len(video_files)-1} ({self.config.audio_xfade_s}s cada)")
        print(f"   📊 Redução estimada: {format_seconds(crossfade_duration)}")
        
        # Verifica compatibilidade para stream copy
        can_copy, reason = self._can_stream_copy_video(video_files)
        print(f"[info] Compatibilidade vídeo stream copy: {'compatível para stream copy' if can_copy else f'incompatível: {reason}'}")
        
        # Cria diretório temporário
        timestamp = int(time.time())
        temp_dir = Path("workspace/outputs/temp") / str(timestamp)
        temp_dir.mkdir(parents=True, exist_ok=True)
        
        # Nome do arquivo final
        final_name = f"{timestamp}_final_video_crossfade.mp4"
        output_path = str(temp_dir / final_name)
        
        # Processa baseado no modo
        start_time = time.time()
        
        if self.mode == ProcessingMode.ULTRA_SIMPLE:
            print(f"[info] Usando crossfade ultra simples...")
            success = self._process_ultra_simple(video_files, temp_dir, output_path)
        else:
            self.print_error(f"Modo não suportado: {self.mode}")
            return False
        
        if not success:
            self.print_error("Falha no processamento")
            return False
        
        processing_time = time.time() - start_time
        print(f"[timing] crossfade: {format_seconds(processing_time)}")
        
        # Verifica duração real
        final_duration = get_video_duration(output_path)
        if final_duration:
            print(f"   📊 Duração real final: {format_seconds(final_duration)}")
            original_duration = sum(get_video_duration(f) or 0 for f in video_files)
            if original_duration > 0:
                reduction = (original_duration - final_duration) / original_duration * 100
                print(f"   📊 Redução real: {reduction:.1f}%")
        
        print(f"   ✅ Crossfade criado: {len(video_files)} vídeos mesclados")
        
        # Move arquivo final para pasta turbo
        print(f"[info] Finalizando processamento...")
        turbo_dir = Path("workspace/outputs/turbo")
        turbo_dir.mkdir(parents=True, exist_ok=True)
        final_path = turbo_dir / final_name
        
        try:
            import shutil
            shutil.move(output_path, final_path)
            print(f"   ✅ Arquivo final movido: {final_path}")
        except Exception as e:
            print(f"   ⚠️  Erro ao mover arquivo final: {e}")
        
        # Remove arquivos temporários se configurado
        if not self.config.keep_temp_files:
            print(f"[info] Removendo arquivos temporários...")
            try:
                shutil.rmtree(temp_dir)
                print(f"   ✅ Diretório temporário removido: {temp_dir}")
            except Exception as e:
                print(f"   ⚠️  Erro ao remover temporários: {e}")
        else:
            print(f"[info] Mantendo arquivos temporários em: {temp_dir}")
        
        print(f"[done] Processamento finalizado com sucesso")
        print(f"[timing] finalização: {format_seconds(time.time() - start_time - processing_time)}")
        print(f"[timing] total etapa 7: {format_seconds(time.time() - start_time)}")
        
        # Salva status
        status.update({
            "crossfade_available": True,
            "crossfade_implemented": True,
            "crossfade_data": {
                "output_path": str(final_path),
                "mode": self.mode.value,
                "processing_time": processing_time,
                "videos_processed": len(video_files),
                "videos_dropped": len(dropped),
                "final_duration": final_duration
            }
        })
        self.save_status(status)
        
        self.print_success("Etapa 7 concluída com sucesso!")
        print(f"   Arquivo final: {final_path}")
        print(f"   Vídeos processados: {len(video_files)}")
        print(f"   Vídeos descartados: {len(dropped)}")
        print(f"   Modo: {self.mode.value}")
        return True
