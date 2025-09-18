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
    
    def _process_videos_turbo(self, video_files: List[Dict], output_path: str) -> ProcessingResult:
        """Processa vídeos com modo turbo e crossfade."""
        start_time = time.time()
        
        print(f"⚡ Processando {len(video_files)} vídeos em modo turbo...")
        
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
                    output_path=output_path,
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=len(dropped),
                    error_message="É necessário pelo menos 2 vídeos"
                )
            
            # Obtém diretório de outputs
            output_dir = Path(output_path).parent
            output_dir.mkdir(exist_ok=True)
            
            # 1) Planejamento de cortes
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
                "window_seconds": float(self.config.window_seconds),
                "audio_xfade_s": float(self.config.audio_xfade_s),
                "kept_files": [{"path": str(f), "cut_from_start": float(cuts[i])} for i, f in enumerate(files)],
                "dropped_files": [str(p) for p in dropped]
            }
            
            with open(output_dir / "cut_sheet.json", "w", encoding="utf-8") as f:
                json.dump(cut_sheet, f, ensure_ascii=False, indent=2)
            
            # 2) Processamento de vídeo (copy, -an)
            print("[info] Preparando trims de VÍDEO (copy, -an)…")
            t0 = time.time()
            trimmed_videos = []
            
            for idx, f in enumerate(files):
                cut = cuts[idx]
                tdst = str(output_dir / f"_fast_video_{idx:03d}.mp4")
                ok = self._fast_trim_copy_video_only(f, cut, tdst)
                
                if not ok:
                    print(f"[warn] Falha no vídeo copy em {Path(f).name}.")
                    return ProcessingResult(
                        output_path=output_path,
                        status="error",
                        processing_time=time.time() - start_time,
                        file_size=0,
                        videos_processed=idx,
                        videos_dropped=len(dropped),
                        error_message=f"Falha no vídeo copy em {Path(f).name}"
                    )
                
                vdur = get_video_duration(tdst) or 0.0
                print(f"  ▸ {Path(f).name}: start={cut:.3f}s  dur(video)={vdur:.3f}s")
                trimmed_videos.append(tdst)
            
            # Concatena vídeos
            video_only_path = str(output_dir / "_video_only.mp4")
            ok_concat, err = self._concat_demuxer_copy_files(trimmed_videos, video_only_path)
            
            if not ok_concat:
                print("[warn] Concat de vídeo-only falhou.")
                print((err or "")[:500])
                return ProcessingResult(
                    output_path=output_path,
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=len(files),
                    videos_dropped=len(dropped),
                    error_message=f"Falha na concatenação de vídeo: {err[:200]}"
                )
            
            print(f"[done] Vídeo-only concatenado: {video_only_path}")
            print(f"[timing] vídeo (trim+concat): {time.time()-t0:.2f}s")
            
            # Limpa trims de vídeo
            self._purge_by_prefixes(output_dir, ["_fast_video_"])
            self._log_space("(após video-only)")
            
            # 3) Processamento de áudio com crossfade
            print(f"[info] Gerando ÁUDIO com crossfade d={self.config.audio_xfade_s:.2f}s...")
            t0 = time.time()
            trimmed_audios = []
            
            for idx, f in enumerate(files):
                cut = cuts[idx]
                adst = str(output_dir / f"_ax_{idx:03d}.m4a")
                ok = self._make_audio_trim_copy(f, cut, adst)
                
                if not ok:
                    print(f"[error] Falha ao preparar áudio de {Path(f).name}")
                    return ProcessingResult(
                        output_path=output_path,
                        status="error",
                        processing_time=time.time() - start_time,
                        file_size=0,
                        videos_processed=len(files),
                        videos_dropped=len(dropped),
                        error_message=f"Falha ao preparar áudio de {Path(f).name}"
                    )
                trimmed_audios.append(adst)
            
            # Mistura áudios
            audio_mix_path = str(output_dir / "_audmix.m4a")
            ok = self._mix_audio_from_trimmed(trimmed_audios, audio_mix_path)
            
            if not ok or not Path(audio_mix_path).exists():
                print("[error] Falha ao gerar áudio com crossfade.")
                return ProcessingResult(
                    output_path=output_path,
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=len(files),
                    videos_dropped=len(dropped),
                    error_message="Falha ao gerar áudio com crossfade"
                )
            
            print(f"[done] Áudio mix: {audio_mix_path}")
            print(f"[timing] áudio (xfade): {time.time()-t0:.2f}s")
            self._log_space("(após audio mix)")
            
            # 4) Mux final (vídeo copy + áudio mix)
            if self._get_free_space_gb() < self.space_margin_gb:
                print(f"[clean] espaço < {self.space_margin_gb} GB → removendo arquivos temporários...")
                self._purge_by_prefixes(output_dir, ["_plan_", "_a_tail", "_b_head"])
            
            safe_remove(output_path)
            t0 = time.time()
            
            code, out, err = run_cmd([
                "ffmpeg", "-y",
                "-i", video_only_path, "-i", audio_mix_path,
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", self.config.audio_br,
                "-movflags", "+faststart",
                output_path
            ])
            
            if code != 0:
                print("[error] Falha ao muxar vídeo+áudio.")
                print((err or "")[:600])
                return ProcessingResult(
                    output_path=output_path,
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=len(files),
                    videos_dropped=len(dropped),
                    error_message=f"Falha ao muxar vídeo+áudio: {err[:200]}"
                )
            
            print(f"[done] Saída (Turbo + xfade): {output_path}")
            print(f"[timing] mux final: {time.time()-t0:.2f}s")
            
            # Limpeza final
            self._purge_by_prefixes(output_dir, ["_fast_video_", "_ax_", "_audmix", "_concat_list", "_plan_", "_a_tail", "_b_head"])
            safe_remove(video_only_path)
            safe_remove(audio_mix_path)
            self._log_space("(final)")
            
            processing_time = time.time() - start_time
            file_size = Path(output_path).stat().st_size if Path(output_path).exists() else 0
            
            print(f"[timing] total: {processing_time:.2f}s")
            
            return ProcessingResult(
                output_path=output_path,
                status="completed",
                processing_time=processing_time,
                file_size=file_size,
                videos_processed=len(files),
                videos_dropped=len(dropped)
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            print(f"❌ Exceção durante processamento: {e}")
            return ProcessingResult(
                output_path=output_path,
                status="error",
                processing_time=processing_time,
                file_size=0,
                videos_processed=0,
                videos_dropped=0,
                error_message=str(e)
            )
    
    def execute(self) -> bool:
        """Executa a etapa 7."""
        print("⚡ Processamento turbo com crossfade de áudio...")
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
        
        # Gera nome do arquivo de saída
        timestamp = int(time.time())
        output_path = output_dir / f"{timestamp}_merged_videos_audio_crossfade.mp4"
        
        # Processa vídeos
        result = self._process_videos_turbo(video_files, str(output_path))
        
        # Salva status
        status.update({
            "turbo_processing_available": result.status == "completed",
            "turbo_processing_implemented": True,
            "turbo_processing_data": {
                "output_path": result.output_path,
                "status": result.status,
                "processing_time": result.processing_time,
                "file_size": result.file_size,
                "videos_processed": result.videos_processed,
                "videos_dropped": result.videos_dropped,
                "error": result.error_message
            }
        })
        self.save_status(status)
        
        # Limpa arquivos temporários
        print("🧹 Limpando arquivos temporários...")
        cleaned = self.cleanup_temp_files()
        if cleaned > 0:
            print(f"   Removidos {cleaned} arquivos temporários")
        
        if result.status == "completed":
            self.print_success("Processamento turbo com crossfade concluído com sucesso")
            print(f"   Arquivo: {Path(result.output_path).name} ({result.file_size / (1024*1024):.1f} MB)")
            print(f"   Vídeos processados: {result.videos_processed}")
            print(f"   Vídeos descartados: {result.videos_dropped}")
            return True
        else:
            self.print_error(f"Falha no processamento turbo: {result.error_message}")
            return False