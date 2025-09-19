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
import subprocess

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
    max_videos: int = 0  # 0 = todos os vídeos
    keep_temp_files: bool = False  # False = remove arquivos temporários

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
    
    def __init__(self, mode: str = "audio-crossfade", max_videos: int = 0, keep_temp_files: bool = False):
        super().__init__(
            etapa_id=7,
            nome="Turbo com Crossfade de Áudio",
            descricao="Processamento otimizado com crossfade de áudio e filtro por mesma resolução"
        )
        self.mode = ProcessingMode(mode)
        self.config = CrossfadeConfig(max_videos=max_videos, keep_temp_files=keep_temp_files)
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
            cmd += ["-ss", f"{cut_s:.3f}", "-i", src]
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
        """Cria cópia de áudio recortada sem re-encoding."""
        safe_remove(dst)
        cmd = ["ffmpeg", "-y"]
        
        if cut_s and cut_s > 0:
            cmd += ["-ss", f"{cut_s:.3f}", "-i", src]
        else:
            cmd += ["-i", src]
        
        cmd += [
            "-vn", "-c:a", "copy", "-avoid_negative_ts", "make_zero", dst
        ]
        
        code, out, err = run_cmd(cmd)
        return code == 0
    
    def _trim_video_to_duration(self, src: str, target_duration: float, dst: str) -> bool:
        """Corta vídeo para duração exata sem re-encoding."""
        safe_remove(dst)
        cmd = [
            "ffmpeg", "-y", "-i", src, "-t", f"{target_duration:.9f}",
            "-an", "-c:v", "copy", "-avoid_negative_ts", "make_zero", dst
        ]
        code, out, err = run_cmd(cmd)
        return code == 0
    
    def _trim_audio_to_duration(self, src: str, target_duration: float, dst: str) -> bool:
        """Corta áudio para duração exata sem re-encoding."""
        safe_remove(dst)
        cmd = [
            "ffmpeg", "-y", "-i", src, "-t", f"{target_duration:.9f}",
            "-vn", "-c:a", "copy", "-avoid_negative_ts", "make_zero", dst
        ]
        code, out, err = run_cmd(cmd)
        return code == 0
    
    def _get_audio_duration(self, file_path: str) -> float:
        """Obtém duração do áudio usando ffprobe."""
        try:
            cmd = [
                "ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                "-of", "csv=p=0", str(file_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return float(result.stdout.strip())
            return None
        except Exception as e:
            print(f"Erro ao obter duração do áudio {file_path}: {e}")
            return None
    
    def _trim_video_3s_edges(self, src: str, dst: str) -> bool:
        """Remove 3s do início e 3s do final do vídeo."""
        safe_remove(dst)
        # Primeiro obtém a duração total
        duration = self._get_audio_duration(src)
        if not duration:
            return False
        
        # Calcula a duração final (remove 6s total: 3s início + 3s final)
        final_duration = duration - 6.0
        if final_duration <= 0:
            return False
        
        cmd = [
            "ffmpeg", "-y", "-i", src, "-ss", "3.0", "-t", f"{final_duration:.3f}",
            "-an", "-c:v", "copy", "-avoid_negative_ts", "make_zero", dst
        ]
        code, out, err = run_cmd(cmd)
        if code != 0:
            print(f"Erro no trim: {err}")
        return code == 0
    
    def _create_audio_crossfade(self, audio_files: List[str], output_path: str) -> bool:
        """Cria crossfade de áudio usando filtro acrossfade do FFmpeg."""
        if len(audio_files) < 2:
            return False
        
        safe_remove(output_path)
        
        # Para apenas 2 arquivos, usa acrossfade simples
        if len(audio_files) == 2:
            cmd = [
                "ffmpeg", "-y", "-i", audio_files[0], "-i", audio_files[1],
                "-filter_complex", "[0:a][1:a]acrossfade=d=1:o1=0:o2=0[out]",
                "-map", "[out]", "-c:a", "aac", "-b:a", "128k", output_path
            ]
        else:
            # Para múltiplos arquivos, usa concat com crossfade
            # Primeiro cria um arquivo de lista
            list_file = output_path.replace(".mp4", "_list.txt")
            with open(list_file, 'w', encoding='utf-8') as f:
                for audio_file in audio_files:
                    # Usa caminho absoluto para evitar problemas
                    abs_path = Path(audio_file).resolve()
                    f.write(f"file '{abs_path}'\n")
            
            # Usa concat demuxer (mais simples e eficiente)
            cmd = [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
                "-c", "copy", output_path
            ]
        
        code, out, err = run_cmd(cmd)
        
        # Limpa arquivo temporário se existir
        if len(audio_files) > 2:
            list_file = output_path.replace(".mp4", "_list.txt")
            if Path(list_file).exists():
                Path(list_file).unlink()
        
        if code != 0:
            print(f"Erro no crossfade: {err}")
        
        return code == 0
    
    def _create_video_concat(self, video_files: List[str], output_path: str) -> bool:
        """Concatena vídeos usando FFmpeg concat demuxer (copy codec)."""
        if len(video_files) < 2:
            return False
        
        safe_remove(output_path)
        
        # Cria arquivo de lista para concat
        list_file = output_path.replace(".mp4", "_list.txt")
        with open(list_file, 'w', encoding='utf-8') as f:
            for video_file in video_files:
                # Usa caminho absoluto para evitar problemas
                abs_path = Path(video_file).resolve()
                f.write(f"file '{abs_path}'\n")
        
        # Usa concat demuxer com copy codec (sem reencodamento)
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
            "-c", "copy", output_path
        ]
        
        code, out, err = run_cmd(cmd)
        
        # Limpa arquivo temporário
        if Path(list_file).exists():
            Path(list_file).unlink()
        
        if code != 0:
            print(f"Erro na concatenação: {err}")
        
        return code == 0
    
    def _merge_audio_video_final(self, video_path: str, audio_path: str, output_path: str) -> bool:
        """Mescla áudio final com vídeo final usando copy codec."""
        safe_remove(output_path)
        
        cmd = [
            "ffmpeg", "-y", "-i", video_path, "-i", audio_path,
            "-c:v", "copy", "-c:a", "copy", "-map", "0:v:0", "-map", "1:a:0",
            "-shortest", output_path
        ]
        
        code, out, err = run_cmd(cmd)
        
        if code != 0:
            print(f"Erro na mesclagem final: {err}")
        
        return code == 0
    
    def _cleanup_and_save_final(self, temp_dir: Path, final_video_path: str) -> bool:
        """Limpa arquivos temporários e salva arquivo final na pasta turbo."""
        try:
            # Cria diretório turbo se não existir
            turbo_dir = Path("workspace/outputs/turbo")
            turbo_dir.mkdir(parents=True, exist_ok=True)
            
            # Copia arquivo final para pasta turbo
            final_name = Path(final_video_path).name
            turbo_final_path = turbo_dir / final_name
            safe_remove(turbo_final_path)
            
            import shutil
            shutil.copy2(final_video_path, turbo_final_path)
            print(f"   ✅ Arquivo final salvo: {turbo_final_path}")
            
            # Remove arquivos temporários se configurado
            if not self.config.keep_temp_files:
                print("[info] Removendo arquivos temporários...")
                shutil.rmtree(temp_dir)
                print(f"   ✅ Diretório temporário removido: {temp_dir}")
            else:
                print(f"[info] Mantendo arquivos temporários em: {temp_dir}")
            
            return True
            
        except Exception as e:
            print(f"[warn] Erro na limpeza: {e}")
            return False
    
    def _process_audio_crossfade_step2(self, video_files: List[Dict], output_dir: Path) -> ProcessingResult:
        """Etapa 2: Cortes de vídeo e separação de áudios em 3 partes."""
        start_time = time.time()
        
        print(f"🎬 Etapa 2: Cortes e separação de áudios...")
        print(f"   Processando {len(video_files)} vídeos...")
        
        try:
            # Carrega cut_sheet
            cut_sheet_path = Path("status/cut_sheet.json")
            if not cut_sheet_path.exists():
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=0.0,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="cut_sheet.json não encontrado"
                )
            
            with open(cut_sheet_path, 'r', encoding='utf-8') as f:
                cut_sheet = json.load(f)
            
            separated_videos = cut_sheet.get("separated_videos", [])
            separated_audios = cut_sheet.get("separated_audios", [])
            
            if len(separated_videos) != len(separated_audios):
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=0.0,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="Número de vídeos e áudios não confere"
                )
            
            # Cria diretório de trabalho
            timestamp_dir = Path(cut_sheet.get("timestamp_dir", ""))
            if not timestamp_dir.exists():
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=0.0,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="Diretório de trabalho não encontrado"
                )
            
            # 1) Usa vídeos sync diretamente (sem cortes)
            print("[info] Usando vídeos sync diretamente (sem cortes)...")
            t0 = time.time()
            sync_videos = []
            
            for idx, video_path in enumerate(separated_videos):
                video_file = Path(video_path)
                sync_videos.append(str(video_file))
                print(f"   ✅ {video_file.name}: Usado diretamente")
            
            print(f"[done] {len(sync_videos)} vídeos sync utilizados")
            print(f"[timing] preparação de vídeos: {format_seconds(time.time()-t0)}")
            
            # 2) Criação de crossfade de áudio (sem cortes)
            print("[info] Criando crossfade de áudio (sem cortes)...")
            t0 = time.time()
            
            # Lista todos os arquivos de áudio sincronizados
            audio_files = []
            for idx, audio_path in enumerate(separated_audios):
                # audio_path já é o caminho completo do cut_sheet
                if Path(audio_path).exists():
                    audio_files.append(audio_path)
            
            # Cria crossfade de todos os áudios
            crossfade_output = str(timestamp_dir / "audio_crossfade_final.mp4")
            if self._create_audio_crossfade(audio_files, crossfade_output):
                print(f"   ✅ Crossfade criado: {len(audio_files)} áudios mesclados")
            else:
                print(f"[warn] Falha ao criar crossfade de áudio")
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="Falha ao criar crossfade de áudio"
                )
            
            print(f"[done] Crossfade de áudio criado")
            print(f"[timing] criação de crossfade: {format_seconds(time.time()-t0)}")
            
            # 3) Concatenação de vídeos sync
            print("[info] Concatenando vídeos sync...")
            t0 = time.time()
            
            concat_output = str(timestamp_dir / "video_concat_final.mp4")
            if self._create_video_concat(sync_videos, concat_output):
                print(f"   ✅ Concatenação criada: {len(sync_videos)} vídeos mesclados")
            else:
                print(f"[warn] Falha ao concatenar vídeos")
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="Falha ao concatenar vídeos"
                )
            
            print(f"[done] Concatenação de vídeos criada")
            print(f"[timing] concatenação de vídeos: {format_seconds(time.time()-t0)}")
            
            # 4) Mesclagem final (áudio + vídeo)
            print("[info] Mesclando áudio e vídeo finais...")
            t0 = time.time()
            
            final_output = str(timestamp_dir / "final_video_with_audio.mp4")
            if self._merge_audio_video_final(concat_output, crossfade_output, final_output):
                print(f"   ✅ Mesclagem final criada: vídeo + áudio sincronizados")
            else:
                print(f"[warn] Falha na mesclagem final")
                return ProcessingResult(
                    output_path="",
                    status="error",
                    processing_time=time.time() - start_time,
                    file_size=0,
                    videos_processed=0,
                    videos_dropped=0,
                    error_message="Falha na mesclagem final"
                )
            
            print(f"[done] Mesclagem final criada")
            print(f"[timing] mesclagem final: {format_seconds(time.time()-t0)}")
            
            # 5) Limpeza de arquivos desnecessários
            print("[info] Limpando arquivos desnecessários...")
            t0 = time.time()
            cleaned_count = 0
            
            for video_path in separated_videos:
                video_file = Path(video_path)
                if "_sync" in video_file.name:
                    # Remove arquivo original se existe sync
                    original_file = timestamp_dir / video_file.name.replace("_sync.mp4", ".mp4")
                    if original_file.exists():
                        original_file.unlink()
                        cleaned_count += 1
                else:
                    # Remove arquivo sync se existe original
                    sync_file = timestamp_dir / video_file.name.replace(".mp4", "_sync.mp4")
                    if sync_file.exists():
                        sync_file.unlink()
                        cleaned_count += 1
            
            for audio_path in separated_audios:
                audio_file = Path(audio_path)
                if "_sync" in audio_file.name:
                    # Remove arquivo original se existe sync
                    original_file = timestamp_dir / audio_file.name.replace("_sync.mp4", ".mp4")
                    if original_file.exists():
                        original_file.unlink()
                        cleaned_count += 1
                else:
                    # Remove arquivo sync se existe original
                    sync_file = timestamp_dir / audio_file.name.replace(".mp4", "_sync.mp4")
                    if sync_file.exists():
                        sync_file.unlink()
                        cleaned_count += 1
            
            print(f"[done] {cleaned_count} arquivos desnecessários removidos")
            print(f"[timing] limpeza: {format_seconds(time.time()-t0)}")
            
            # Atualiza cut_sheet
            cut_sheet.update({
                "sync_videos": sync_videos,
                "crossfade_audio": crossfade_output,
                "concat_video": concat_output,
                "final_video": final_output,
                "step": 2,
                "status": "completed"
            })
            
            # Salva cut_sheet atualizado
            status_dir = Path("status")
            with open(status_dir / "cut_sheet.json", "w", encoding="utf-8") as f:
                json.dump(cut_sheet, f, ensure_ascii=False, indent=2)
            
            # Limpeza e salvamento final
            print("[info] Finalizando processamento...")
            t0 = time.time()
            
            if self._cleanup_and_save_final(timestamp_dir, final_output):
                print(f"[done] Processamento finalizado com sucesso")
            else:
                print(f"[warn] Problemas na finalização, mas processamento concluído")
            
            print(f"[timing] finalização: {format_seconds(time.time()-t0)}")
            
            processing_time = time.time() - start_time
            print(f"[timing] total etapa 2: {format_seconds(processing_time)}")
            self._log_space("(após cortes e separação)")
            
            return ProcessingResult(
                output_path=str(timestamp_dir),
                status="completed",
                processing_time=processing_time,
                file_size=0,
                videos_processed=len(sync_videos),
                videos_dropped=len(separated_videos) - len(sync_videos)
            )
            
        except Exception as e:
            return ProcessingResult(
                output_path="",
                status="error",
                processing_time=0.0,
                file_size=0,
                videos_processed=0,
                videos_dropped=0,
                error_message=f"Erro na etapa 2: {str(e)}"
            )
    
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
            
            # Aplica limite de vídeos se configurado
            if self.config.max_videos > 0 and len(files) > self.config.max_videos:
                files = files[:self.config.max_videos]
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
            print(f"[timing] planejamento: {format_seconds(time.time()-t0)}")
            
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
            print("[info] Separando VÍDEOS (copy, -an, sem re-encoding)...")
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
            print(f"[timing] separação de vídeos: {format_seconds(time.time()-t0)}")
            
            # 3) Separação de áudios
            print("[info] Separando ÁUDIOS (copy, -vn, sem re-encoding)...")
            t0 = time.time()
            separated_audios = []
            
            for idx, f in enumerate(files):
                cut = cuts[idx]
                audio_dst = str(timestamp_dir / f"audio_{idx:03d}_{Path(f).stem}.mp4")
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
            print(f"[timing] separação de áudios: {format_seconds(time.time()-t0)}")
            
            # 4) Sincronização de durações (vídeo e áudio exatamente iguais)
            print("[info] Sincronizando durações (vídeo = áudio)...")
            t0 = time.time()
            synchronized_videos = []
            synchronized_audios = []
            
            for idx, (video_path, audio_path) in enumerate(zip(separated_videos, separated_audios)):
                video_file = Path(video_path)
                audio_file = Path(audio_path)
                
                # Obtém durações
                video_duration = get_video_duration(str(video_file))
                audio_duration = self._get_audio_duration(str(audio_file))
                
                if not video_duration or not audio_duration:
                    print(f"[warn] Não foi possível obter durações para {video_file.name}")
                    synchronized_videos.append(video_path)
                    synchronized_audios.append(audio_path)
                    continue
                
                # Determina qual é menor e ajusta o outro
                if abs(video_duration - audio_duration) < 0.001:  # Já são iguais
                    print(f"   ✅ {video_file.name}: Já sincronizado ({video_duration:.3f}s)")
                    synchronized_videos.append(video_path)
                    synchronized_audios.append(audio_path)
                elif video_duration > audio_duration:  # Vídeo maior, corta vídeo
                    print(f"   🔵 {video_file.name}: Cortando vídeo ({video_duration:.3f}s → {audio_duration:.3f}s)")
                    new_video_path = str(timestamp_dir / f"video_{idx:03d}_{Path(files[idx]).stem}_sync.mp4")
                    ok = self._trim_video_to_duration(video_path, audio_duration, new_video_path)
                    if ok:
                        synchronized_videos.append(new_video_path)
                        synchronized_audios.append(audio_path)
                    else:
                        print(f"[warn] Falha ao sincronizar vídeo {video_file.name}")
                        synchronized_videos.append(video_path)
                        synchronized_audios.append(audio_path)
                else:  # Áudio maior, corta áudio
                    print(f"   🔴 {audio_file.name}: Cortando áudio ({audio_duration:.3f}s → {video_duration:.3f}s)")
                    new_audio_path = str(timestamp_dir / f"audio_{idx:03d}_{Path(files[idx]).stem}_sync.mp4")
                    ok = self._trim_audio_to_duration(audio_path, video_duration, new_audio_path)
                    if ok:
                        synchronized_videos.append(video_path)
                        synchronized_audios.append(new_audio_path)
                    else:
                        print(f"[warn] Falha ao sincronizar áudio {audio_file.name}")
                        synchronized_videos.append(video_path)
                        synchronized_audios.append(audio_path)
            
            print(f"[done] {len(synchronized_videos)} pares sincronizados")
            print(f"[timing] sincronização: {format_seconds(time.time()-t0)}")
            print(f"[info] Diretório de trabalho: {timestamp_dir}")
            
            # Atualiza cut sheet com arquivos sincronizados
            cut_sheet.update({
                "separated_videos": synchronized_videos,
                "separated_audios": synchronized_audios,
                "step": 1,
                "status": "completed"
            })
            
            # Atualiza cut sheet na pasta status
            with open(status_dir / "cut_sheet.json", "w", encoding="utf-8") as f:
                json.dump(cut_sheet, f, ensure_ascii=False, indent=2)
            
            processing_time = time.time() - start_time
            print(f"[timing] total etapa 1: {format_seconds(processing_time)}")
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
        """Executa a etapa 7 - Modo Audio-Crossfade."""
        print("🎬 Etapa 7 - Modo Audio-Crossfade")
        print("   Etapa 1: Separação de áudios e vídeos")
        print("   Etapa 2: Cortes e separação de áudios em 3 partes")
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
        result1 = self._process_audio_crossfade_step1(video_files, output_dir)
        
        if result1.status != "completed":
            self.print_error(f"Falha na Etapa 1: {result1.error_message}")
            return False
        
        print("✅ Etapa 1 concluída com sucesso")
        print()
        
        # Processa vídeos - Etapa 2: Cortes e separação
        result2 = self._process_audio_crossfade_step2(video_files, output_dir)
        
        if result2.status != "completed":
            self.print_error(f"Falha na Etapa 2: {result2.error_message}")
            return False
        
        # Salva status
        status.update({
            "audio_crossfade_step1_available": result1.status == "completed",
            "audio_crossfade_step1_implemented": True,
            "audio_crossfade_step1_data": {
                "output_dir": result1.output_path,
                "status": result1.status,
                "processing_time": result1.processing_time,
                "videos_processed": result1.videos_processed,
                "videos_dropped": result1.videos_dropped,
                "error": result1.error_message
            },
            "audio_crossfade_step2_available": result2.status == "completed",
            "audio_crossfade_step2_implemented": True,
            "audio_crossfade_step2_data": {
                "output_dir": result2.output_path,
                "status": result2.status,
                "processing_time": result2.processing_time,
                "videos_processed": result2.videos_processed,
                "videos_dropped": result2.videos_dropped,
                "error": result2.error_message
            }
        })
        self.save_status(status)
        
        self.print_success("Etapa 7 concluída com sucesso!")
        print(f"   Diretório de trabalho: {result2.output_path}")
        print(f"   Vídeos processados: {result2.videos_processed}")
        print(f"   Vídeos descartados: {result2.videos_dropped}")
        print(f"   Estrutura: temp/(timestamp)/")
        print(f"   Arquivos temporários mantidos para acompanhamento")
        return True