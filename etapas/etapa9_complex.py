#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 9: Teaser Automático
============================================

Geração automática de teaser combinando os melhores trechos de todos os vídeos.
Refatorado para melhor estrutura e eficiência.
"""

import os
import time
import shutil
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
from enum import Enum

from core.base import BaseEtapa
from utils.video import (run_cmd, safe_remove, get_video_duration, extract_audio_segment, 
                        cut_video_segment, apply_crossfade, concat_videos, FF_BASE, FF_NOPROMPT)
from utils.audio import (extract_audio, load_audio, find_alignment_offset, 
                        mix_audio_with_crossfade, create_silent_audio)
from utils.file import human_size, format_seconds, log_space, purge_by_prefixes

# Configurações do teaser
@dataclass
class TeaserConfig:
    """Configurações para geração de teaser."""
    target_duration: float = 75.0
    segment_min: float = 3.0
    segment_max: float = 8.0
    silence_db: float = -30.0
    silence_min_duration: float = 0.50
    max_spans_per_file: int = 4
    per_file_max_seconds: float = 15.0
    crossfade_base: float = 0.30
    test_limit: int = 10

class TeaserStatus(Enum):
    """Status de processamento do teaser."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"

@dataclass
class TeaserSegment:
    """Segmento de vídeo para o teaser."""
    video_name: str
    video_path: str
    start_time: float
    duration: float
    end_time: float
    quality_score: float = 0.0
    has_speech: bool = False
    silence_intervals: List[Tuple[float, float]] = None
    
    @property
    def duration_str(self) -> str:
        """Duração formatada."""
        return format_seconds(self.duration)
    
    @property
    def time_range_str(self) -> str:
        """Intervalo de tempo formatado."""
        return f"{format_seconds(self.start_time)}-{format_seconds(self.end_time)}"

@dataclass
class TeaserResult:
    """Resultado da geração de teaser."""
    success: bool
    output_path: str
    total_duration: float
    segments_used: int
    processing_time: float
    error_message: Optional[str] = None
    file_size: int = 0
    
    @property
    def duration_str(self) -> str:
        """Duração formatada."""
        return format_seconds(self.total_duration)
    
    @property
    def size_str(self) -> str:
        """Tamanho formatado."""
        return human_size(self.file_size)

class TeaserGenerator:
    """Gerador de teaser com análise inteligente de segmentos."""
    
    def __init__(self, workspace_root: Path, config: TeaserConfig = None):
        self.workspace_root = workspace_root
        self.outputs_dir = workspace_root / "outputs"
        self.config = config or TeaserConfig()
        self._audio_cache = {}
        self._transcript_cache = {}
    
    def detect_silence_intervals(self, video_path: str) -> List[Tuple[float, float]]:
        """Detecta intervalos de silêncio no vídeo."""
        try:
            # Processa apenas primeiros 60s para acelerar
            cmd = ["ffmpeg", *FF_BASE, *FF_NOPROMPT, "-i", video_path,
                   "-t", "60", "-af", f"silencedetect=noise={self.config.silence_db}dB:d={self.config.silence_min_duration}",
                   "-f", "null", "-"]
            
            code, out, err = run_cmd(cmd, timeout=15)
            
            if code != 0:
                # Fallback: divide em segmentos iguais
                duration = get_video_duration(video_path)
                if duration <= 0:
                    return [(0.0, 10.0)]
                
                segments = []
                seg_len = min(self.config.segment_max, max(self.config.segment_min, duration / 3))
                for i in range(int(duration / seg_len) + 1):
                    start = i * seg_len
                    end = min(duration, start + seg_len)
                    if end - start >= self.config.segment_min:
                        segments.append((start, end))
                return segments if segments else [(0.0, min(duration, 10.0))]
            
            # Processa saída do silencedetect
            duration = get_video_duration(video_path)
            sil_starts, sil_ends = [], []
            
            for line in (err or "").splitlines():
                if "silence_start:" in line:
                    try:
                        sil_starts.append(float(line.split("silence_start:")[1]))
                    except:
                        pass
                if "silence_end:" in line:
                    try:
                        sil_ends.append(float(line.split("silence_end:")[1].split()[0]))
                    except:
                        pass
            
            # Converte silêncios em intervalos de fala
            non_silent = []
            cur = 0.0
            for s, e in zip(sil_starts, sil_ends):
                if s > cur:
                    non_silent.append((cur, s))
                cur = max(cur, e)
            if cur < duration:
                non_silent.append((cur, duration))
            
            # Filtra segmentos válidos
            result = [(max(0.0, float(a)), max(0.0, float(b))) 
                     for a, b in non_silent if (b-a) >= self.config.segment_min]
            
            if not result:
                # Fallback final
                seg_len = min(self.config.segment_max, max(self.config.segment_min, duration / 3))
                for i in range(int(duration / seg_len) + 1):
                    start = i * seg_len
                    end = min(duration, start + seg_len)
                    if end - start >= self.config.segment_min:
                        result.append((start, end))
                if not result:
                    result = [(0.0, min(duration, 10.0))]
            
            return result
            
        except Exception as e:
            print(f"⚠️ Erro na detecção de silêncio: {e}")
            duration = get_video_duration(video_path) or 10.0
            return [(0.0, min(duration, 10.0))]
    
    def split_long_intervals(self, intervals: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        """Divide intervalos longos em segmentos menores."""
        out = []
        for a, b in intervals:
            d = b - a
            if d <= self.config.segment_max:
                if d >= self.config.segment_min:
                    out.append((a, b))
                continue
            t = a
            while t < b - self.config.segment_min:
                e = min(b, t + self.config.segment_max)
                if e - t >= self.config.segment_min:
                    out.append((t, e))
                t += self.config.segment_max
        return out
    
    def analyze_audio_segment(self, video_path: str, start: float, end: float) -> float:
        """Analisa qualidade de áudio de um segmento."""
        try:
            # Extrai áudio do segmento
            temp_audio = str(self.outputs_dir / f"_temp_audio_{hash(video_path) % 10000}.wav")
            safe_remove(temp_audio)
            
            if extract_audio_segment(video_path, temp_audio, start, end - start, 16000):
                # Carrega e analisa áudio
                audio, sr = load_audio(Path(temp_audio), 16000)
                if len(audio) > 0:
                    # Calcula RMS (energia do áudio)
                    rms = float(abs(audio).mean())
                    safe_remove(temp_audio)
                    return rms
            
            safe_remove(temp_audio)
            return 0.0
            
        except Exception:
            return 0.0
    
    def select_best_segments(self, video_files: List[Dict], target_duration: float) -> List[Dict]:
        """Seleciona os melhores segmentos de todos os vídeos."""
        print(f"🎯 Selecionando trechos para {target_duration:.0f}s...")
        
        all_candidates = []
        
        for i, video in enumerate(video_files, 1):
            video_path = video["path"]
            print(f"   📹 Analisando {video['name']} ({i}/{len(video_files)})...")
            
            try:
                # Detecta intervalos de fala
                intervals = self.detect_silence_intervals(video_path)
                segments = self.split_long_intervals(intervals)
                segments = segments[:self.config.max_spans_per_file]  # Limita candidatos
                
                # Analisa cada segmento
                for start, end in segments:
                    duration = end - start
                    
                    # Analisa qualidade do áudio
                    audio_quality = self.analyze_audio_segment(video_path, start, end)
                    
                    # Calcula score (baseado na duração e qualidade do áudio)
                    score = 0.5 * min(1.0, duration / 10.0) + 0.5 * min(1.0, audio_quality * 10)
                    
                    all_candidates.append({
                        "file": video_path,
                        "name": video["name"],
                        "start": start,
                        "end": end,
                        "duration": duration,
                        "score": score
                    })
                
            except Exception as e:
                print(f"   ⚠️ Erro ao analisar {video['name']}: {e}")
                # Fallback: segmento simples
                duration = video.get("duration", 0.0)
                if duration > 0:
                    start = max(0.0, duration * 0.3)
                    end = min(duration, start + self.config.segment_max)
                    all_candidates.append({
                        "file": video_path,
                        "name": video["name"],
                        "start": start,
                        "end": end,
                        "duration": end - start,
                        "score": 0.5
                    })
        
        # Ordena por score
        all_candidates.sort(key=lambda x: x["score"], reverse=True)
        
        # Seleção gulosa
        selected = []
        total_duration = 0.0
        used_per_file = {}
        
        for candidate in all_candidates:
            if total_duration >= target_duration:
                break
            
            file_name = candidate["name"]
            used_time = used_per_file.get(file_name, 0.0)
            
            if used_time + candidate["duration"] > self.config.per_file_max_seconds:
                continue
            
            selected.append(candidate)
            used_per_file[file_name] = used_time + candidate["duration"]
            total_duration += candidate["duration"]
        
        # Ordena cronologicamente
        file_order = {v["name"]: i for i, v in enumerate(video_files)}
        selected.sort(key=lambda x: (file_order.get(x["name"], 999), x["start"]))
        
        print(f"✅ Selecionados {len(selected)} trechos (total: {total_duration:.1f}s)")
        return selected
    
    def create_video_segments(self, segments: List[Dict]) -> List[str]:
        """Cria segmentos de vídeo cortados."""
        video_segments = []
        
        for i, segment in enumerate(segments):
            output_path = str(self.outputs_dir / f"_teaser_v_{i:03d}.mp4")
            safe_remove(output_path)
            
            # Valida duração
            file_duration = get_video_duration(segment["file"])
            start = segment["start"]
            duration = segment["duration"]
            
            if start >= file_duration:
                print(f"⚠️ Pulando segmento {i}: start >= duração do arquivo")
                continue
            
            if start + duration > file_duration:
                duration = file_duration - start
                print(f"⚠️ Ajustando duração do segmento {i} para {duration:.2f}s")
            
            # Corta vídeo
            if cut_video_segment(segment["file"], output_path, start, duration):
                video_segments.append(output_path)
            else:
                print(f"⚠️ Erro ao cortar segmento {i}")
        
        return video_segments
    
    def create_audio_track(self, segments: List[Dict], crossfade_durations: List[float]) -> str:
        """Cria trilha de áudio sincronizada."""
        audio_path = str(self.outputs_dir / "_teaser_audio.m4a")
        safe_remove(audio_path)
        
        try:
            # Extrai áudios dos segmentos
            audio_files = []
            for i, segment in enumerate(segments):
                temp_audio = str(self.outputs_dir / f"_temp_audio_{i:03d}.wav")
                safe_remove(temp_audio)
                
                if extract_audio_segment(segment["file"], temp_audio, 
                                       segment["start"], segment["duration"], 48000):
                    audio_files.append(temp_audio)
                else:
                    # Cria áudio silencioso se falhar
                    create_silent_audio(segment["duration"], temp_audio)
                    audio_files.append(temp_audio)
            
            # Mistura áudios com crossfade
            if len(audio_files) > 1:
                success = mix_audio_with_crossfade(audio_files, audio_path, self.config.crossfade_base)
            else:
                # Apenas um arquivo
                success = run_cmd(["ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                                 "-i", audio_files[0], "-c:a", "aac", "-b:a", "192k", audio_path])[0] == 0
            
            # Limpa arquivos temporários
            for temp_file in audio_files:
                safe_remove(temp_file)
            
            return audio_path if success else None
            
        except Exception as e:
            print(f"⚠️ Erro ao criar áudio: {e}")
            return None
    
    def generate_teaser(self, video_files: List[Dict], output_path: str) -> bool:
        """Gera o teaser completo."""
        print("🎬 Gerando teaser...")
        
        try:
            # 1. Seleciona melhores segmentos
            segments = self.select_best_segments(video_files, self.config.target_duration)
            if not segments:
                print("❌ Nenhum segmento selecionado")
                return False
            
            # 2. Cria segmentos de vídeo
            print("✂️ Cortando segmentos de vídeo...")
            video_segments = self.create_video_segments(segments)
            if not video_segments:
                print("❌ Falha ao criar segmentos de vídeo")
                return False
            
            # 3. Aplica crossfade no vídeo
            print("🎭 Aplicando crossfade...")
            video_output = str(self.outputs_dir / "_teaser_video.mp4")
            safe_remove(video_output)
            
            if len(video_segments) > 1:
                # Para múltiplos vídeos, usa concatenação simples por enquanto
                # (crossfade complexo pode ser problemático com muitos vídeos)
                print(f"🔗 Concatenando {len(video_segments)} segmentos...")
                video_success = concat_videos(video_segments, video_output)
            else:
                # Apenas um segmento
                import shutil
                shutil.copy2(video_segments[0], video_output)
                video_success = True
            
            if not video_success:
                print("❌ Falha ao processar vídeo")
                return False
            
            # 4. Cria trilha de áudio
            print("🎵 Criando trilha de áudio...")
            audio_output = self.create_audio_track(segments, [self.config.crossfade_base] * (len(segments) - 1))
            
            # 5. Mux final
            print("🔗 Combinando vídeo e áudio...")
            safe_remove(output_path)
            
            if audio_output and os.path.exists(audio_output):
                # Mux vídeo + áudio
                cmd = ["ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                       "-i", video_output, "-i", audio_output,
                       "-map", "0:v:0", "-map", "1:a:0",
                       "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                       "-movflags", "+faststart", output_path]
            else:
                # Apenas vídeo
                cmd = ["ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                       "-i", video_output, "-c:v", "copy", "-an",
                       "-movflags", "+faststart", output_path]
            
            code, out, err = run_cmd(cmd, timeout=300)
            success = code == 0
            
            # Limpeza
            safe_remove(video_output)
            if audio_output:
                safe_remove(audio_output)
            for seg in video_segments:
                safe_remove(seg)
            
            return success
            
        except Exception as e:
            print(f"❌ Erro na geração do teaser: {e}")
            return False

class Etapa9(BaseEtapa):
    """Etapa 9: Teaser Automático."""
    
    def __init__(self):
        super().__init__(
            etapa_id=9,
            nome="Teaser Automático",
            descricao="Geração automática de teaser combinando melhores trechos"
        )
        self.config = TeaserConfig()
    
    def execute(self) -> bool:
        """Executa a etapa 9."""
        # Verifica dependências
        if not self.check_dependencies(["utilities_configured", "audio_aligned"]):
            return False
        
        # Obtém configurações
        status = self.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        videos_status = status.get("videos", {})
        video_files = videos_status.get("video_files", [])
        
        if not video_files:
            self.print_error("Nenhum vídeo encontrado. Execute primeiro a etapa 3.")
            return False
        
        # Aplica limitação de vídeos para testes
        if len(video_files) > self.config.test_limit:
            print(f"⚠️ Modo teste: limitando a {self.config.test_limit} vídeos para análise mais rápida")
            video_files = video_files[:self.config.test_limit]
            print(f"   ... e mais {len(videos_status.get('video_files', [])) - self.config.test_limit} vídeos não processados")
        
        print(f"🎥 Gerando teaser a partir de {len(video_files)} vídeos...")
        
        # Cria diretório de teasers
        teasers_dir = workspace_root / "outputs" / "teasers"
        teasers_dir.mkdir(parents=True, exist_ok=True)
        
        # Gera teaser
        teaser_path = str(teasers_dir / "teaser_final.mp4")
        print(f"🎬 Criando teaser final: {teaser_path}")
        
        generator = TeaserGenerator(workspace_root, self.config)
        success = generator.generate_teaser(video_files, teaser_path)
        
        if success:
            # Remove teasers individuais antigos
            for file_path in teasers_dir.iterdir():
                if file_path.is_file() and file_path.name != "teaser_final.mp4":
                    safe_remove(str(file_path))
                    print(f"[clean] removido teaser individual: {file_path.name}")
            
            # Atualiza status
            status.update({
                "teaser_generated": True,
                "teaser_path": teaser_path,
                "teaser_duration": get_video_duration(teaser_path) or 0.0
            })
            self.save_status(status)
            
            # Mostra informações do teaser
            if os.path.exists(teaser_path):
                size = os.path.getsize(teaser_path)
                duration = get_video_duration(teaser_path) or 0.0
                print(f"📊 Teaser final: {human_size(size)}, {format_seconds(duration)}")
            
            self.print_success("Teaser gerado com sucesso!")
            return True
        else:
            self.print_error("Erro na geração do teaser")
            return False
