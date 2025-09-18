#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 7: Turbo com Crossfade de Áudio
========================================================

Processamento otimizado com crossfade de áudio e filtro por mesma resolução.
Refatorado para melhor estrutura e eficiência.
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
from utils.general import run_cmd, format_seconds
from utils.file import safe_remove
from utils.video import get_video_duration, ffprobe_streams

class ProcessingMode(Enum):
    """Modos de processamento disponíveis."""
    CONCAT = "concat"
    CROSSFADE_SIMPLES = "crossfade-simples"
    AUDIO_V_FADE = "audio-v-fade"
    AUDIO_CROSSFADE = "audio-crossfade"

@dataclass
class CrossfadeConfig:
    """Configuração do crossfade de áudio."""
    audio_xfade_s: float = 0.30
    audio_curve_1: str = "tri"
    audio_curve_2: str = "tri"
    audio_sr: int = 48000
    audio_ch: int = 2
    audio_br: str = "192k"
    window_seconds: float = 6.0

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
    """Etapa 7: Turbo com Crossfade de Áudio."""
    
    def __init__(self, mode: str = "concat"):
        super().__init__(
            etapa_id=7,
            nome="Turbo com Crossfade de Áudio",
            descricao="Processamento otimizado com crossfade de áudio e filtro por mesma resolução"
        )
        self.mode = ProcessingMode(mode)
        self.config = CrossfadeConfig()
        self.space_margin_gb = 3.0
    
    def _check_dependencies(self) -> bool:
        """Verifica dependências necessárias."""
        # Verifica se FFmpeg está disponível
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
    
    def _get_free_space_gb(self, path: Path = None) -> float:
        """Obtém espaço livre em GB."""
        if path is None:
            path = Path.cwd()
        try:
            st = shutil.disk_usage(path)
            return st.free / (1024**3)
        except Exception:
            return 0.0
    
    def _log_space(self, msg: str = ""):
        """Log do espaço em disco."""
        free_gb = self._get_free_space_gb()
        print(f"[disk] livre≈{free_gb:.1f} GB {msg}")
    
    def _purge_by_prefixes(self, folder: Path, prefixes: List[str]) -> int:
        """Remove arquivos com prefixos específicos."""
        freed = 0
        if not folder.exists():
            return freed
        
        for item in folder.iterdir():
            if not item.is_file():
                continue
            if any(item.name.startswith(prefix) for prefix in prefixes):
                try:
                    size = item.stat().st_size
                    safe_remove(str(item))
                    freed += size
                except Exception:
                    pass
        
        if freed > 0:
            print(f"[clean] removidos ~{freed/1024/1024:.1f} MB de {folder}")
        
        return freed
    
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
    
    def _fast_trim_copy_video_only(self, src: str, cut_s: float, dst: str) -> bool:
        """Corta vídeo sem re-encoding (apenas vídeo)."""
        safe_remove(dst)
        cmd = ["ffmpeg", "-y"]
        
        if cut_s and cut_s > 0:
            cmd += ["-i", src, "-ss", f"{cut_s:.3f}"]
        else:
            cmd += ["-i", src]
        
        cmd += ["-an", "-c:v", "copy", "-avoid_negative_ts", "make_zero", dst]
        code, out, err = run_cmd(cmd)
        return code == 0
    
    def _concat_demuxer_copy_files(self, file_list: List[str], out_path: str) -> Tuple[bool, str]:
        """Concatena arquivos de vídeo sem re-encoding."""
        list_file = Path(out_path).parent / "_concat_list_video.txt"
        
        with open(list_file, "w", encoding="utf-8") as f:
            for p in file_list:
                # Usa caminho absoluto para evitar problemas
                abs_path = Path(p).resolve()
                f.write(f"file '{abs_path}'\n")
        
        safe_remove(out_path)
        
        # Tenta primeiro com copy (mais rápido)
        code, out, err = run_cmd([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-c", "copy", out_path
        ])
        
        # Se falhou, tenta com re-encoding
        if code != 0:
            print("[warn] Concat com copy falhou, tentando com re-encoding...")
            code, out, err = run_cmd([
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", str(list_file),
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k",
                "-pix_fmt", "yuv420p",
                out_path
            ])
        
        safe_remove(str(list_file))
        return code == 0, (err or "")
    
    def _make_audio_trim_copy(self, src: str, cut_s: float, dst: str) -> bool:
        """Cria cópia de áudio recortada."""
        safe_remove(dst)
        cmd = ["ffmpeg", "-y"]
        
        if cut_s and cut_s > 0:
            cmd += ["-i", src, "-ss", f"{cut_s:.3f}"]
        else:
            cmd += ["-i", src]
        
        cmd += [
            "-vn", "-ar", str(self.config.audio_sr), 
            "-ac", str(self.config.audio_ch), 
            "-c:a", "aac", "-b:a", self.config.audio_br, 
            dst
        ]
        
        code, out, err = run_cmd(cmd)
        return code == 0
    
    def _mix_audio_from_trimmed(self, trimmed_audios: List[str], out_path: str) -> bool:
        """Mistura áudios com crossfade."""
        n = len(trimmed_audios)
        safe_remove(out_path)
        
        if n == 1:
            # Apenas remuxar/garantir formato
            code, out, err = run_cmd([
                "ffmpeg", "-y",
                "-i", trimmed_audios[0],
                "-ar", str(self.config.audio_sr), 
                "-ac", str(self.config.audio_ch), 
                "-c:a", "aac", "-b:a", self.config.audio_br,
                out_path
            ])
            return code == 0
        
        # Monta grafo de acrossfades
        inputs = []
        for f in trimmed_audios:
            inputs += ["-i", f]
        
        filters = []
        last = "[0:a]"
        for i in range(1, n):
            out_lbl = f"[a{i:02d}]" if i < n-1 else "[aout]"
            cur = f"[{i}:a]"
            filters.append(f"{last}{cur}acrossfade=d={self.config.audio_xfade_s}:c1={self.config.audio_curve_1}:c2={self.config.audio_curve_2}{out_lbl}")
            last = out_lbl
        
        fc = ";".join(filters)
        
        cmd = ["ffmpeg", "-y"] + inputs + [
            "-filter_complex", fc,
            "-map", "[aout]",
            "-ar", str(self.config.audio_sr), 
            "-ac", str(self.config.audio_ch),
            "-c:a", "aac", "-b:a", self.config.audio_br,
            out_path
        ]
        
        code, out, err = run_cmd(cmd)
        return code == 0
    
    def _estimate_cut_seconds(self, video1: str, video2: str) -> float:
        """Estima segundos de corte baseado no alinhamento."""
        # Implementação simplificada - pode ser melhorada
        # Por enquanto, retorna um valor fixo baseado na configuração
        return self.config.window_seconds
    
    def _process_audio_crossfade_step1(self, video_files: List[Dict], output_dir: Path) -> ProcessingResult:
        """Etapa 1: Separação de áudios e vídeos (mantém temporários)."""
        start_time = time.time()
        
        print(f"🎬 Etapa 1: Separando áudios e vídeos...")
        print(f"   Processando {len(video_files)} vídeos...")
        
        try:
            # Converte para lista de paths
            files = [v["path"] for v in video_files]
            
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
                    videos_dropped=len(dropped),
                    error_message="É necessário pelo menos 2 vídeos"
                )
            
            # Cria diretórios de trabalho com timestamp
            timestamp = int(time.time())
            temp_base_dir = output_dir / "temp"
            timestamp_dir = temp_base_dir / str(timestamp)
            temp_base_dir.mkdir(exist_ok=True)
            timestamp_dir.mkdir(exist_ok=True)
            
            # 1) Planejamento de cortes
            print("[info] Planejando cortes...")
            t0 = time.time()
            cuts = [0.0]
            for i in range(1, len(files)):
                c = self._estimate_cut_seconds(files[i-1], files[i])
                if c < 0.05:
                    c = 0.0
                cuts.append(round(float(c), 3))
                print(f"  Corte no início de {Path(files[i]).name}: {cuts[-1]}s")
            print(f"[timing] planejamento: {time.time()-t0:.2f}s")
            
            # Salva cut sheet
            cut_sheet = {
                "sources_dir": str(Path(files[0]).parent),
                "outputs_dir": str(output_dir),
                "temp_base_dir": str(temp_base_dir),
                "timestamp_dir": str(timestamp_dir),
                "timestamp": timestamp,
                "window_seconds": float(self.config.window_seconds),
                "audio_xfade_s": float(self.config.audio_xfade_s),
                "kept_files": [{"path": str(f), "cut_from_start": float(cuts[i])} for i, f in enumerate(files)],
                "dropped_files": [str(p) for p in dropped],
                "step": 1,
                "status": "separated"
            }
            
            # Salva cut sheet na pasta status
            status_dir = Path("status")
            status_dir.mkdir(exist_ok=True)
            with open(status_dir / "cut_sheet.json", "w", encoding="utf-8") as f:
                json.dump(cut_sheet, f, ensure_ascii=False, indent=2)
            
            # 2) Separação de vídeos (copy, -an)
            print("[info] Separando VÍDEOS (copy, -an)...")
            t0 = time.time()
            separated_videos = []
            
            for idx, f in enumerate(files):
                cut = cuts[idx]
                video_dst = str(timestamp_dir / f"video_{idx:03d}_{Path(f).stem}.mp4")
                ok = self._fast_trim_copy_video_only(f, cut, video_dst)
                
                if not ok:
                    print(f"[warn] Falha ao separar vídeo de {Path(f).name}")
                    return ProcessingResult(
                        output_path="",
                        status="error",
                        processing_time=time.time() - start_time,
                        file_size=0,
                        videos_processed=idx,
                        videos_dropped=len(dropped),
                        error_message=f"Falha ao separar vídeo de {Path(f).name}"
                    )
                
                vdur = get_video_duration(video_dst) or 0.0
                print(f"  ▸ {Path(f).name}: start={cut:.3f}s  dur(video)={vdur:.3f}s")
                separated_videos.append(video_dst)
            
            print(f"[done] {len(separated_videos)} vídeos separados em: {timestamp_dir}")
            print(f"[timing] separação de vídeos: {time.time()-t0:.2f}s")
            
            # 3) Separação de áudios
            print("[info] Separando ÁUDIOS...")
            t0 = time.time()
            separated_audios = []
            
            for idx, f in enumerate(files):
                cut = cuts[idx]
                audio_dst = str(timestamp_dir / f"audio_{idx:03d}_{Path(f).stem}.m4a")
                ok = self._make_audio_trim_copy(f, cut, audio_dst)
                
                if not ok:
                    print(f"[warn] Falha ao separar áudio de {Path(f).name}")
                    return ProcessingResult(
                        output_path="",
                        status="error",
                        processing_time=time.time() - start_time,
                        file_size=0,
                        videos_processed=len(files),
                        videos_dropped=len(dropped),
                        error_message=f"Falha ao separar áudio de {Path(f).name}"
                    )
                
                separated_audios.append(audio_dst)
            
            print(f"[done] {len(separated_audios)} áudios separados em: {timestamp_dir}")
            print(f"[timing] separação de áudios: {time.time()-t0:.2f}s")
            print(f"[info] Diretório de trabalho: {timestamp_dir}")
            
            # Atualiza cut sheet com arquivos separados
            cut_sheet.update({
                "separated_videos": separated_videos,
                "separated_audios": separated_audios,
                "step": 1,
                "status": "completed"
            })
            
            # Atualiza cut sheet na pasta status
            with open(status_dir / "cut_sheet.json", "w", encoding="utf-8") as f:
                json.dump(cut_sheet, f, ensure_ascii=False, indent=2)
            
            processing_time = time.time() - start_time
            print(f"[timing] total etapa 1: {processing_time:.2f}s")
            self._log_space("(após separação)")
            
            return ProcessingResult(
                output_path=str(output_dir),
                status="completed",
                processing_time=processing_time,
                file_size=0,
                videos_processed=len(files),
                videos_dropped=len(dropped)
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            print(f"❌ Exceção durante separação: {e}")
            return ProcessingResult(
                output_path="",
                status="error",
                processing_time=processing_time,
                file_size=0,
                videos_processed=0,
                videos_dropped=0,
                error_message=str(e)
            )
    
    def execute(self) -> bool:
        """Executa a etapa 7 - Etapa 1: Separação de áudios e vídeos."""
        print("🎬 Etapa 7 - Modo Audio-Crossfade")
        print("   Etapa 1: Separação de áudios e vídeos")
        print()
        
        # Verifica dependências
        if not self._check_dependencies():
            return False
        
        # Obtém configurações
        status = self.load_status()
        videos_status = status.get("videos", {})
        video_files = videos_status.get("video_files", [])
        
        if not video_files:
            self.print_error("Nenhum vídeo encontrado. Execute primeiro a etapa 3.")
            return False
        
        # Obtém caminhos do workspace
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        output_dir = workspace_root / "outputs"
        output_dir.mkdir(exist_ok=True)
        
        # Processa vídeos - Etapa 1: Separação
        result = self._process_audio_crossfade_step1(video_files, output_dir)
        
        # Salva status
        status.update({
            "audio_crossfade_step1_available": result.status == "completed",
            "audio_crossfade_step1_implemented": True,
            "audio_crossfade_step1_data": {
                "output_dir": result.output_path,
                "status": result.status,
                "processing_time": result.processing_time,
                "videos_processed": result.videos_processed,
                "videos_dropped": result.videos_dropped,
                "error": result.error_message
            }
        })
        self.save_status(status)
        
        if result.status == "completed":
            self.print_success("Etapa 1 concluída com sucesso - Áudios e vídeos separados")
            print(f"   Diretório de trabalho: {result.output_path}")
            print(f"   Vídeos processados: {result.videos_processed}")
            print(f"   Vídeos descartados: {result.videos_dropped}")
            print(f"   Estrutura: temp/(timestamp)/")
            print(f"   Arquivos temporários mantidos para acompanhamento")
            return True
        else:
            self.print_error(f"Falha na Etapa 1: {result.error_message}")
            return False