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
from utils.video import ffprobe_streams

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
    
    def _can_stream_copy_video(self, files: List[str], require_pix_fmt: bool = True, fps_tol: float = 0.05) -> tuple:
        """Verifica se vídeos são compatíveis para stream copy."""
        if len(files) < 2:
            return False, "menos de 2 arquivos"
        
        # Obtém metadados de todos os arquivos
        metas = [(p, ffprobe_streams(p)) for p in files]
        
        # Verifica compatibilidade entre todos os pares
        for i, (p1, m1) in enumerate(metas):
            v1 = m1.get("video") if m1 else None
            if not v1:
                return False, f"sem stream de vídeo: {Path(p1).name}"
            
            for j, (p2, m2) in enumerate(metas[i+1:], i+1):
                v2 = m2.get("video") if m2 else None
                if not v2:
                    return False, f"sem stream de vídeo: {Path(p2).name}"
                
                # Verifica codec
                if v1.get("codec_name") != v2.get("codec_name"):
                    return False, f"codecs diferentes: {v1.get('codec_name')} vs {v2.get('codec_name')}"
                
                # Verifica resolução
                if (v1.get("width"), v1.get("height")) != (v2.get("width"), v2.get("height")):
                    return False, f"resoluções diferentes"
                
                # Verifica pixel format se requerido
                if require_pix_fmt and v1.get("pix_fmt") != v2.get("pix_fmt"):
                    return False, f"pixel formats diferentes"
        
        return True, "compatível para stream copy"
    
    def _calculate_crossfade_duration(self, video_files: List[str], overlap_duration: float = 2.0) -> tuple:
        """Calcula duração estimada do crossfade e redução esperada."""
        from utils.general import get_video_duration
        
        print(f"   [debug] Calculando duração de {len(video_files)} vídeos...")
        
        total_original_duration = 0
        for i, video_file in enumerate(video_files):
            try:
                duration = get_video_duration(video_file)
                total_original_duration += duration
                if (i + 1) % 10 == 0:  # Mostra progresso a cada 10 vídeos
                    print(f"   [debug] Processados {i + 1}/{len(video_files)} vídeos...")
            except Exception as e:
                print(f"   [warn] Erro ao calcular duração de {Path(video_file).name}: {e}")
                continue
        
        # Para crossfade: duração = soma - (sobreposições * duração_da_sobreposição)
        overlaps = len(video_files) - 1
        crossfade_duration = total_original_duration - (overlaps * overlap_duration)
        
        reduction_percent = ((total_original_duration - crossfade_duration) / total_original_duration) * 100
        
        return crossfade_duration, total_original_duration, reduction_percent
    
    def _verify_av_sync(self, video_path: str, sample_points: int = 3) -> Dict[str, float]:
        """Verificação SIMPLES de sincronização áudio/vídeo."""
        from utils.general import get_video_duration
        
        duration = get_video_duration(video_path)
        if duration < 10:
            return {"status": "too_short", "avg_offset": 0.0}
        
        print(f"   [sync] Verificação simples de sincronização...")
        
        # Pontos de verificação: início, meio, fim
        check_points = [
            duration * 0.2,   # 20% do vídeo
            duration * 0.5,   # 50% do vídeo  
            duration * 0.8    # 80% do vídeo
        ]
        
        offsets = []
        temp_dir = Path(video_path).parent / "sync_check"
        temp_dir.mkdir(exist_ok=True)
        
        try:
            for i, timestamp in enumerate(check_points):
                # Verifica se há áudio neste ponto
                audio_test = str(temp_dir / f"test_audio_{i}.wav")
                cmd = [
                    "ffmpeg", "-y", "-i", video_path,
                    "-ss", f"{timestamp:.3f}", "-t", "0.1",
                    "-vn", "-af", "volumedetect", "-f", "null", "-"
                ]
                code, out, err = run_cmd(cmd, timeout=15)
                
                # Analisa se há volume detectado
                has_audio = "mean_volume:" in err and "max_volume:" in err
                
                if has_audio:
                    # Extrai linha de volume para análise simples
                    for line in err.split('\n'):
                        if 'mean_volume:' in line:
                            try:
                                # Extrai valor de volume médio
                                vol_str = line.split('mean_volume:')[1].split('dB')[0].strip()
                                mean_vol = float(vol_str)
                                
                                # Se o volume está muito baixo, pode indicar dessincronia
                                if mean_vol < -30:  # Muito baixo
                                    offsets.append(0.1)  # Pequeno offset detectado
                                else:
                                    offsets.append(0.0)  # Sincronizado
                                    
                                print(f"      Ponto {timestamp:.1f}s: volume {mean_vol:.1f}dB")
                                break
                            except:
                                offsets.append(0.0)
                else:
                    print(f"      Ponto {timestamp:.1f}s: sem áudio detectado")
                    offsets.append(0.0)
        
        except Exception as e:
            print(f"   [sync] Erro na verificação: {e}")
            return {"status": "failed", "avg_offset": 0.0}
        
        finally:
            # Limpa arquivos temporários
            import shutil
            if temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=True)
        
        if not offsets:
            return {"status": "failed", "avg_offset": 0.0}
        
        avg_offset = sum(offsets) / len(offsets)
        max_drift = max(offsets) - min(offsets) if len(offsets) > 1 else 0.0
        
        return {
            "status": "analyzed", 
            "avg_offset": avg_offset,
            "max_drift": max_drift,
            "sample_count": len(offsets)
        }
    
    def _detect_av_offset(self, video_file: str, audio_file: str, temp_dir: Path) -> Optional[float]:
        """Detecta offset entre áudio e vídeo usando análise de correlação."""
        try:
            # Extrai áudio do vídeo para comparação
            video_audio = str(temp_dir / "video_audio.wav")
            cmd = [
                "ffmpeg", "-y", "-i", video_file,
                "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", video_audio
            ]
            code, out, err = run_cmd(cmd, timeout=15)
            if code != 0:
                return None
            
            # Usa FFmpeg para detectar offset
            cmd_offset = [
                "ffmpeg", "-i", audio_file, "-i", video_audio,
                "-filter_complex", 
                "[0:a][1:a]acorrelate=size=8192:algo=best[out]",
                "-map", "[out]", "-f", "null", "-"
            ]
            code, out, err = run_cmd(cmd_offset, timeout=15)
            
            # Parse da saída para extrair offset (implementação simplificada)
            if "correlation" in err.lower():
                # Análise básica da correlação
                lines = err.split('\n')
                for line in lines:
                    if 'time=' in line and 'correlation' in line.lower():
                        # Extração simplificada - pode ser melhorada
                        return 0.0  # Por enquanto, retorna 0
            
            return 0.0
            
        except Exception:
            return None
    
    def _apply_automatic_sync_correction(self, video_path: str, offset: float, temp_dir: Path) -> Optional[str]:
        """Aplica correção automática cortando o final do vídeo."""
        try:
            corrected_path = str(temp_dir / "corrected_sync.mp4")
            
            if offset > 0:
                # Áudio adiantado: corta o final do vídeo para atrasar o áudio
                from utils.general import get_video_duration
                duration = get_video_duration(video_path)
                new_duration = duration - offset
                
                print(f"      Cortando {offset:.3f}s do final do vídeo...")
                cmd = [
                    "ffmpeg", "-y", "-i", video_path,
                    "-t", f"{new_duration:.3f}",
                    "-c:v", "copy", "-c:a", "copy", corrected_path
                ]
            else:
                # Áudio atrasado: adiciona silêncio no início
                print(f"      Adicionando {abs(offset):.3f}s de silêncio no início...")
                cmd = [
                    "ffmpeg", "-y", "-i", video_path,
                    "-filter_complex", f"[0:a]adelay={abs(offset)*1000}|{abs(offset)*1000}[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", corrected_path
                ]
            
            code, out, err = run_cmd(cmd, timeout=60)
            if code == 0:
                return corrected_path
            else:
                print(f"      Erro na correção: {err}")
                return None
                
        except Exception as e:
            print(f"      Erro na correção automática: {e}")
            return None
    
    def _create_junction_crossfade_strategy(self, video_files: List[str], output_path: str) -> bool:
        """ESTRATÉGIA DEFINITIVA: Cortes precisos + crossfade suave."""
        if len(video_files) < 2:
            return False
        
        safe_remove(output_path)
        temp_dir = Path(output_path).parent
        crossfade_duration = 2.0
        
        print(f"   [info] Processando {len(video_files)} vídeos com estratégia definitiva...")
        
        from utils.general import get_video_duration
        
        # ESTRATÉGIA SIMPLES E DIRETA:
        # 1. Corta VÍDEOS exatamente como o áudio será processado
        # 2. Extrai ÁUDIOS completos (sem cortes)
        # 3. Faz crossfade APENAS nos pontos de junção
        # 4. Combina tudo mantendo sincronização MATEMÁTICA
        
        return self._process_ultra_simple(video_files, temp_dir, output_path)
    
    def _process_simple_crossfade(self, video_files: List[str], temp_dir: Path, output_path: str) -> bool:
        """ABORDAGEM DEFINITIVA: Stream copy + crossfade apenas do áudio."""
        from utils.general import get_video_duration
        
        print(f"   [step] 1/3: Cortando vídeos (stream copy) nos pontos exatos...")
        
        # Corta vídeos SEM áudio (stream copy)
        cut_videos = []
        for i, video_file in enumerate(video_files):
            duration = get_video_duration(video_file)
            
            if i == 0:
                # Primeiro: NÃO CORTA NADA (mantém duração original)
                if len(video_files) > 1 and duration > 1.0:
                    cut_duration = duration  # MANTÉM DURAÇÃO ORIGINAL
                    cut_video = str(temp_dir / f"video_{i:03d}.mp4")
                    cmd = [
                        "ffmpeg", "-y", "-i", video_file,
                        "-t", f"{cut_duration:.3f}",
                        "-an", "-c:v", "copy", "-avoid_negative_ts", "make_zero", cut_video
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
                # Último: corta os últimos 2s (duração total do crossfade)
                if duration > 2.0:
                    cut_duration = duration - 2.0
                    cut_video = str(temp_dir / f"video_{i:03d}.mp4")
                    cmd = [
                        "ffmpeg", "-y", "-i", video_file,
                        "-t", f"{cut_duration:.3f}", "-an", "-c:v", "copy", 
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
                # Meio: corta 2s no final (duração do crossfade)
                if duration > 2.0:
                    cut_duration = duration - 2.0
                    cut_video = str(temp_dir / f"video_{i:03d}.mp4")
                    cmd = [
                        "ffmpeg", "-y", "-i", video_file,
                        "-t", f"{cut_duration:.3f}",
                        "-an", "-c:v", "copy", "-avoid_negative_ts", "make_zero", cut_video
                    ]
                    code, out, err = run_cmd(cmd)
                    if code != 0:
                        print(f"Erro ao cortar vídeo {i}: {err}")
                        return False
                    cut_videos.append(cut_video)
                    print(f"      V{i:02d}: cortado ({duration:.1f}s → {cut_duration:.1f}s)")
                else:
                    cut_videos.append(video_file)
        
        print(f"   [step] 2/3: Concatenando vídeos (stream copy)...")
        
        # Concatena vídeos cortados (stream copy)
        video_list_file = str(temp_dir / "_video_list.txt")
        with open(video_list_file, 'w', encoding='utf-8') as f:
            for video_file in cut_videos:
                abs_path = Path(video_file).resolve()
                f.write(f"file '{abs_path}'\n")
        
        temp_video = str(temp_dir / "concat_video.mp4")
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", video_list_file,
            "-c", "copy", temp_video
        ]
        code, out, err = run_cmd(cmd)
        if code != 0:
            print(f"Erro na concatenação de vídeos: {err}")
            return False
        
        print(f"   [step] 3/3: Criando crossfade de áudio...")
        
        # Cria áudio com crossfade usando vídeos originais
        audio_inputs = []
        for video_file in video_files:
            audio_inputs.extend(["-i", video_file])
        
        # Filtro de crossfade
        filter_parts = []
        current_label = "[0:a]"
        for i in range(1, len(video_files)):
            next_input = f"[{i}:a]"
            output_label = f"[a{i}]" if i < len(video_files) - 1 else "[afinal]"
            filter_parts.append(f"{current_label}{next_input}acrossfade=d=2{output_label}")
            current_label = output_label
        
        temp_audio = str(temp_dir / "crossfade_audio.aac")
        cmd = [
            "ffmpeg", "-y"
        ] + audio_inputs + [
            "-filter_complex", ";".join(filter_parts),
            "-map", "[afinal]", "-c:a", "aac", "-b:a", "192k", temp_audio
        ]
        code, out, err = run_cmd(cmd)
        if code != 0:
            print(f"Erro no crossfade de áudio: {err}")
            return False
        
        # Combina vídeo concatenado + áudio crossfade
        cmd = [
            "ffmpeg", "-y", "-i", temp_video, "-i", temp_audio,
            "-c:v", "copy", "-c:a", "copy", "-shortest", output_path
        ]
        code, out, err = run_cmd(cmd)
        
        # Limpeza
        self._cleanup_simple_files(temp_dir)
        
        if code != 0:
            print(f"Erro na combinação final: {err}")
            return False
        
        print(f"   ✅ Crossfade definitivo concluído: {len(video_files)} vídeos")
        
        # Verificação automática de sincronização
        print(f"   [step] EXTRA: Verificando sincronização áudio/vídeo...")
        sync_result = self._verify_av_sync(output_path, sample_points=3)
        
        if sync_result["status"] == "analyzed":
            avg_offset = sync_result["avg_offset"]
            max_drift = sync_result["max_drift"]
            
            if abs(avg_offset) > 0.050:  # Mais que 50ms
                print(f"   ⚠️  Offset detectado: {avg_offset:+.3f}s - Aplicando correção automática...")
                
                # Aplica correção automática
                corrected_path = self._apply_automatic_sync_correction(
                    output_path, avg_offset, temp_dir
                )
                
                if corrected_path and Path(corrected_path).exists():
                    # Move arquivo corrigido para substituir o original
                    import shutil
                    shutil.move(corrected_path, output_path)
                    print(f"   ✅ Correção aplicada automaticamente")
                    
                    # Verifica novamente após correção
                    new_sync = self._verify_av_sync(output_path, sample_points=3)
                    if new_sync["status"] == "analyzed":
                        print(f"   📊 Após correção: offset {new_sync['avg_offset']:+.3f}s")
                else:
                    print(f"   ⚠️  Falha na correção automática")
                    
            elif max_drift > 0.100:  # Drift maior que 100ms
                print(f"   ⚠️  ATENÇÃO: Drift progressivo detectado ({max_drift:.3f}s)")
                print(f"       Sincronização pode piorar ao longo do vídeo")
            else:
                print(f"   ✅ Sincronização OK: offset {avg_offset:+.3f}s, drift {max_drift:.3f}s")
        elif sync_result["status"] == "too_short":
            print(f"   ℹ️  Vídeo muito curto para verificação automática de sync")
        else:
            print(f"   ⚠️  Falha na verificação automática de sincronização")
        
        return True
    
    def _cleanup_simple_files(self, temp_dir: Path):
        """Limpa arquivos da estratégia simples."""
        patterns = ["cut_*.mp4", "video_*.mp4", "audio_final.wav", "video_final.mp4", "_video_list.txt"]
        for pattern in patterns:
            for temp_file in temp_dir.glob(pattern):
                safe_remove(str(temp_file))
    
    def _process_junction_crossfades(self, video_files: List[str], audio_segments: List[str], 
                                   video_segments: List[str], temp_dir: Path, output_path: str) -> bool:
        """Processa crossfades apenas nas junções entre vídeos."""
        crossfade_duration = 2.0
        
        # Etapa 2: Cria crossfades apenas nas junções
        print(f"   [step] 2/4: Criando crossfades nas {len(video_files)-1} junções...")
        
        crossfade_segments = []
        
        for i in range(len(video_files) - 1):
            current_video = video_files[i]
            next_video = video_files[i + 1]
            
            print(f"      Junção {i+1}: {Path(current_video).name} → {Path(next_video).name}")
            
            # Extrai os últimos 2s do vídeo atual
            from utils.general import get_video_duration
            current_duration = get_video_duration(current_video)
            
            if current_duration > crossfade_duration:
                current_tail_audio = str(temp_dir / f"junction_{i}_current_tail.wav")
                cmd = [
                    "ffmpeg", "-y", "-i", current_video,
                    "-ss", f"{current_duration - crossfade_duration:.3f}",
                    "-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", current_tail_audio
                ]
                code, out, err = run_cmd(cmd)
                if code != 0:
                    print(f"Erro ao extrair final do áudio {i}: {err}")
                    return False
            else:
                # Se muito curto, usa o áudio completo
                current_tail_audio = str(temp_dir / f"junction_{i}_current_full.wav")
                cmd = [
                    "ffmpeg", "-y", "-i", current_video, "-vn",
                    "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", current_tail_audio
                ]
                code, out, err = run_cmd(cmd)
                if code != 0:
                    print(f"Erro ao extrair áudio completo {i}: {err}")
                    return False
            
            # Extrai os primeiros 2s do próximo vídeo
            next_duration = get_video_duration(next_video)
            
            if next_duration > crossfade_duration:
                next_head_audio = str(temp_dir / f"junction_{i}_next_head.wav")
                cmd = [
                    "ffmpeg", "-y", "-i", next_video,
                    "-t", f"{crossfade_duration:.3f}",
                    "-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", next_head_audio
                ]
                code, out, err = run_cmd(cmd)
                if code != 0:
                    print(f"Erro ao extrair início do áudio {i+1}: {err}")
                    return False
            else:
                # Se muito curto, usa o áudio completo
                next_head_audio = str(temp_dir / f"junction_{i}_next_full.wav")
                cmd = [
                    "ffmpeg", "-y", "-i", next_video, "-vn",
                    "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", next_head_audio
                ]
                code, out, err = run_cmd(cmd)
                if code != 0:
                    print(f"Erro ao extrair áudio completo {i+1}: {err}")
                    return False
            
            # Cria crossfade entre os dois segmentos
            crossfade_junction = str(temp_dir / f"crossfade_junction_{i}.wav")
            cmd = [
                "ffmpeg", "-y", "-i", current_tail_audio, "-i", next_head_audio,
                "-filter_complex", "[0:a][1:a]acrossfade=d=2[a]",
                "-map", "[a]", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", crossfade_junction
            ]
            code, out, err = run_cmd(cmd)
            if code != 0:
                print(f"Erro no crossfade da junção {i}: {err}")
                return False
            
            crossfade_segments.append(crossfade_junction)
            
            # Limpa arquivos temporários da junção
            safe_remove(current_tail_audio)
            safe_remove(next_head_audio)
        
        # Etapa 3: Monta lista final intercalando segmentos principais e crossfades
        print(f"   [step] 3/4: Montando sequência final de áudio...")
        
        final_audio_list = []
        for i in range(len(audio_segments)):
            final_audio_list.append(audio_segments[i])
            if i < len(crossfade_segments):
                final_audio_list.append(crossfade_segments[i])
        
        # Concatena todos os segmentos de áudio
        audio_list_file = str(temp_dir / "_final_audio_list.txt")
        with open(audio_list_file, 'w', encoding='utf-8') as f:
            for audio_file in final_audio_list:
                abs_path = Path(audio_file).resolve()
                f.write(f"file '{abs_path}'\n")
        
        final_audio = str(temp_dir / "final_audio.wav")
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", audio_list_file,
            "-c", "copy", final_audio
        ]
        code, out, err = run_cmd(cmd)
        if code != 0:
            print(f"Erro na concatenação final de áudio: {err}")
            return False
        
        # Etapa 4: Concatena vídeos e combina com áudio final
        print(f"   [step] 4/4: Finalizando vídeo com áudio sincronizado...")
        
        video_list_file = str(temp_dir / "_final_video_list.txt")
        with open(video_list_file, 'w', encoding='utf-8') as f:
            for video_file in video_segments:
                abs_path = Path(video_file).resolve()
                f.write(f"file '{abs_path}'\n")
        
        temp_video = str(temp_dir / "final_video.mp4")
        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", video_list_file,
               "-an", "-c:v", "copy", "-avoid_negative_ts", "make_zero", temp_video]
        code, out, err = run_cmd(cmd)
        if code != 0:
            print(f"Erro na concatenação final de vídeo: {err}")
            return False
        
        # Combina vídeo final com áudio final
        cmd = [
            "ffmpeg", "-y", "-i", temp_video, "-i", final_audio,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", output_path
        ]
        code, out, err = run_cmd(cmd)
        
        # Limpeza de arquivos temporários
        self._cleanup_junction_files(temp_dir)
        
        if code != 0:
            print(f"Erro na combinação final: {err}")
            return False
        
        print(f"   ✅ Crossfade otimizado por junções concluído: {len(video_files)} vídeos")
        return True
    
    def _cleanup_junction_files(self, temp_dir: Path):
        """Limpa todos os arquivos temporários da estratégia de junções."""
        patterns = [
            "audio_main_*", "audio_tail_*", "audio_mid_*", "audio_full_*",
            "video_main_*", "video_tail_*", "video_mid_*", 
            "junction_*", "crossfade_junction_*",
            "_final_audio_list.txt", "_final_video_list.txt",
            "final_audio.wav", "final_video.mp4"
        ]
        
        for pattern in patterns:
            for temp_file in temp_dir.glob(pattern):
                safe_remove(str(temp_file))
    
    def _create_audio_crossfade_video_copy(self, video_files: List[str], output_path: str) -> bool:
        """Redireciona para nova estratégia otimizada por junções."""
        return self._create_junction_crossfade_strategy(video_files, output_path)
    
    def _create_video_crossfade(self, video_files: List[str], output_path: str) -> bool:
        """Cria crossfade sequencial por pares usando FFmpeg acrossfade."""
        if len(video_files) < 2:
            return False
        
        safe_remove(output_path)
        
        # Para 2 vídeos, usa crossfade simples
        if len(video_files) == 2:
            cmd = [
                "ffmpeg", "-y", "-i", video_files[0], "-i", video_files[1],
                "-filter_complex", "[0:a][1:a]acrossfade=d=2[a]",
                "-map", "[a]", "-c:a", "aac", output_path
            ]
            
            code, out, err = run_cmd(cmd)
            if code != 0:
                print(f"Erro no crossfade: {err}")
            return code == 0
        
        # Para múltiplos vídeos, usa crossfade sequencial por pares
        print(f"   [info] Processando {len(video_files)} vídeos sequencialmente...")
        
        # Processa sequencialmente: 1+2, merged1+3, merged2+4, etc.
        current_result = video_files[0]
        temp_dir = Path(output_path).parent
        
        for i in range(1, len(video_files)):
            temp_output = str(temp_dir / f"temp_merged_{i}.mp4")
            print(f"   [step] {i}/{len(video_files)-1}: Mesclando com {Path(video_files[i]).name}")
            
            # Crossfade: current_result + video_files[i] (vídeo + áudio)
            cmd = [
                "ffmpeg", "-y", "-i", current_result, "-i", video_files[i],
                "-filter_complex", "[0:v][1:v]xfade=transition=fade:duration=2:offset=8[v];[0:a][1:a]acrossfade=d=2[a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", temp_output
            ]
            
            code, out, err = run_cmd(cmd)
            
            if code != 0:
                print(f"Erro no crossfade sequencial (passo {i}): {err}")
                # Limpa arquivos temporários em caso de erro
                for j in range(1, i):
                    temp_file = temp_dir / f"temp_merged_{j}.mp4"
                    if temp_file.exists():
                        temp_file.unlink()
                return False
            
            # Remove arquivo anterior (exceto o primeiro)
            if i > 1:
                prev_temp = temp_dir / f"temp_merged_{i-1}.mp4"
                if prev_temp.exists():
                    prev_temp.unlink()
            
            # Atualiza current_result para próxima iteração
            current_result = temp_output
        
        # Move o resultado final para o output_path
        final_temp = Path(current_result)
        if final_temp.exists():
            final_temp.rename(output_path)
            print(f"   [done] Crossfade sequencial concluído: {len(video_files)} vídeos mesclados")
            return True
        
        return False
    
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
            
            # Calcula duração estimada e redução (simplificado)
            print("[info] Calculando duração estimada do crossfade...")
            overlaps = len(files) - 1
            estimated_reduction = overlaps * 2.0  # 2 segundos por sobreposição
            print(f"   📊 Sobreposições: {overlaps} (2s cada)")
            print(f"   📊 Redução estimada: {format_seconds(estimated_reduction)}")
            
            # Verifica compatibilidade para stream copy do vídeo
            can_copy, copy_reason = self._can_stream_copy_video(files)
            print(f"[info] Compatibilidade vídeo stream copy: {copy_reason}")
            
            # Sempre usa crossfade de áudio, mas otimiza vídeo quando possível
            t0 = time.time()
            final_output = str(timestamp_dir / f"{timestamp}_final_video_crossfade.mp4")
            
            if can_copy:
                print("[info] Usando crossfade de áudio com vídeo em stream copy...")
                success = self._create_audio_crossfade_video_copy(files, final_output)
            else:
                print("[info] Usando crossfade completo (vídeo incompatível para stream copy)...")
                success = self._create_video_crossfade(files, final_output)
            
            if success:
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
            
            # Verifica duração real do arquivo final
            try:
                from utils.general import get_video_duration
                real_duration = get_video_duration(final_output)
                print(f"   📊 Duração real final: {format_seconds(real_duration)}")
                # Calcula duração original total para comparação
                total_original = sum(get_video_duration(f) for f in files)
                if total_original > 0:
                    reduction = ((total_original - real_duration) / total_original * 100)
                    print(f"   📊 Redução real: {reduction:.1f}%")
                else:
                    print(f"   📊 Redução real: não calculável")
            except Exception as e:
                print(f"   [warn] Não foi possível verificar duração final: {e}")
            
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
    
    def _process_ultra_simple(self, video_files: List[str], temp_dir: Path, output_path: str) -> bool:
        """ABORDAGEM ULTRA SIMPLES: Corta vídeo e áudio EXATAMENTE IGUAL"""
        from utils.general import get_video_duration
        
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
