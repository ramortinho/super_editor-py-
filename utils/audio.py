#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎵 Super Editor - Utilitários de Áudio
======================================

Funções utilitárias para processamento de áudio.
"""

import subprocess
from pathlib import Path
from typing import Tuple, Optional
import numpy as np

from .video import run_cmd, FF_BASE, FF_NOPROMPT

def extract_audio(video_path: str, output_path: str, sample_rate: int = 44100) -> bool:
    """Extrai áudio de um vídeo."""
    try:
        cmd = ["ffmpeg"] + FF_BASE + FF_NOPROMPT + ["-y",
            "-i", video_path,
            "-vn", "-ac", "2", "-ar", str(sample_rate),
            "-c:a", "pcm_s16le", output_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=60)
        return code == 0
    except Exception:
        return False

def load_audio(audio_path: Path, sr: int = 44100) -> Tuple[np.ndarray, int]:
    """Carrega áudio de um arquivo."""
    try:
        import librosa
        y, sr = librosa.load(str(audio_path), sr=sr, mono=False)
        return y, sr
    except ImportError:
        # Fallback sem librosa
        return np.array([]), sr
    except Exception:
        return np.array([]), sr

def load_mono(audio_path: str, sr: int = 44100) -> np.ndarray:
    """Carrega áudio em mono."""
    try:
        import librosa
        y, _ = librosa.load(audio_path, sr=sr, mono=True)
        return y
    except ImportError:
        # Fallback sem librosa
        return np.array([])
    except Exception:
        return np.array([])

def gcc_phat(sig1: np.ndarray, sig2: np.ndarray) -> Tuple[float, int]:
    """Calcula correlação cruzada generalizada (GCC-PHAT)."""
    try:
        from scipy import signal
        
        # Garante que os sinais têm o mesmo tamanho
        min_len = min(len(sig1), len(sig2))
        sig1 = sig1[:min_len]
        sig2 = sig2[:min_len]
        
        # Aplica FFT
        fft1 = np.fft.fft(sig1)
        fft2 = np.fft.fft(sig2)
        
        # GCC-PHAT
        cross_spectrum = fft1 * np.conj(fft2)
        cross_spectrum = cross_spectrum / (np.abs(cross_spectrum) + 1e-10)
        
        # IFFT
        correlation = np.fft.ifft(cross_spectrum)
        correlation = np.real(correlation)
        
        # Encontra o pico
        peak_idx = np.argmax(correlation)
        
        # Calcula offset em segundos
        offset = peak_idx - len(correlation) // 2
        offset_seconds = offset / 44100.0  # Assumindo 44.1kHz
        
        return offset_seconds, peak_idx
        
    except ImportError:
        # Fallback sem scipy
        return 0.0, 0
    except Exception:
        return 0.0, 0

def find_alignment_offset(audio1: np.ndarray, audio2: np.ndarray, sr: int) -> Tuple[float, float]:
    """Encontra o offset de alinhamento entre dois áudios."""
    try:
        # Usa apenas os primeiros 10 segundos para acelerar
        max_samples = min(len(audio1), len(audio2), sr * 10)
        audio1 = audio1[:max_samples]
        audio2 = audio2[:max_samples]
        
        # Calcula correlação
        offset, peak_idx = gcc_phat(audio1, audio2)
        
        # Calcula correlação normalizada
        correlation = 0.0
        if len(audio1) > 0 and len(audio2) > 0:
            correlation = np.corrcoef(audio1, audio2)[0, 1]
            if np.isnan(correlation):
                correlation = 0.0
        
        return offset, abs(correlation)
        
    except Exception:
        return 0.0, 0.0

def mix_audio_with_crossfade(audio_files: list, output_path: str, 
                           crossfade_duration: float = 0.5) -> bool:
    """Mistura áudios com crossfade."""
    try:
        if len(audio_files) < 2:
            # Se só tem um arquivo, copia
            if len(audio_files) == 1:
                cmd = ["ffmpeg"] + FF_BASE + FF_NOPROMPT + ["-y",
                    "-i", audio_files[0],
                    "-c:a", "aac", "-b:a", "192k",
                    output_path
                ]
                code, out, err = run_cmd(cmd, timeout=60)
                return code == 0
            return False
        
        cmd = ["ffmpeg"] + FF_BASE + FF_NOPROMPT + ["-y"]
        for file_path in audio_files:
            cmd += ["-i", file_path]
        
        # Cria filtro de crossfade de áudio
        filters = []
        for i in range(len(audio_files)):
            filters.append(f"[{i}:a]atrim=start=0,asetpts=PTS-STARTPTS[a{i}]")
        
        # Aplica crossfade em cadeia
        for i in range(1, len(audio_files)):
            if i == 1:
                filters.append(f"[a0][a1]acrossfade=d={crossfade_duration:.3f}:c1=tri:c2=tri[ax1]")
            else:
                filters.append(f"[ax{i-1}][a{i}]acrossfade=d={crossfade_duration:.3f}:c1=tri:c2=tri[ax{i}]")
        
        filter_complex = ";".join(filters)
        final_output = f"[ax{len(audio_files)-1}]"
        
        cmd += [
            "-filter_complex", filter_complex,
            "-map", final_output,
            "-ar", "48000", "-ac", "2",
            "-c:a", "aac", "-b:a", "192k",
            output_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=300)
        return code == 0
        
    except Exception:
        return False

def create_silent_audio(duration: float, output_path: str, 
                       sample_rate: int = 48000, channels: int = 2) -> bool:
    """Cria áudio silencioso."""
    try:
        cmd = ["ffmpeg"] + FF_BASE + FF_NOPROMPT + ["-y",
            "-f", "lavfi", "-i", f"anullsrc=duration={duration:.3f}",
            "-ac", str(channels), "-ar", str(sample_rate),
            "-c:a", "aac", "-b:a", "192k",
            output_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=30)
        return code == 0
        
    except Exception:
        return False
