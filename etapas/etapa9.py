#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 9: Teaser Automático (Versão Simplificada)
================================================================

Geração automática de teaser combinando os melhores trechos de todos os vídeos.
Versão simplificada que funciona.
"""

import os
import time
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass

from core.base import BaseEtapa
from utils.video import run_cmd, safe_remove, FF_BASE, FF_NOPROMPT
from utils.file import human_size, format_seconds

@dataclass
class TeaserConfig:
    """Configurações para geração de teaser."""
    target_duration: float = 75.0
    segment_duration: float = 3.0
    test_limit: int = 10

class TeaserGenerator:
    """Gerador de teaser simplificado."""
    
    def __init__(self, workspace_root: Path, config: TeaserConfig = None):
        self.workspace_root = workspace_root
        self.outputs_dir = workspace_root / "outputs"
        self.config = config or TeaserConfig()
    
    def generate_teaser(self, video_files: List[Dict], output_path: str) -> bool:
        """Gera o teaser completo com boas práticas do bloco9.py."""
        print("🎬 Gerando teaser...")
        
        try:
            # Limpeza proativa
            self._cleanup_temp_files()
            
            # 1. Seleciona segmentos inteligentes
            print("🎯 Selecionando segmentos...")
            segments = self._select_teaser_segments(video_files)
            
            if not segments:
                print("❌ Nenhum segmento selecionado")
                return False
            
            print(f"✅ Selecionados {len(segments)} segmentos")
            
            # 2. Cria segmentos de vídeo com sincronização perfeita
            print("✂️ Cortando segmentos de vídeo...")
            video_segments = self._create_video_segments(segments)
            
            if not video_segments:
                print("❌ Falha ao criar segmentos de vídeo")
                return False
            
            # 3. Concatena vídeos com fallback
            print("🔗 Concatenando vídeos...")
            video_output = str(Path(output_path).parent / "_teaser_video.mp4")
            video_success = self._concat_videos_with_fallback(video_segments, video_output)
            
            if not video_success:
                print("❌ Falha na concatenação de vídeos")
                return False
            
            # 4. Cria áudio sincronizado
            print("🎵 Criando áudio...")
            audio_output = str(Path(output_path).parent / "_teaser_audio.m4a")
            audio_success = self._create_audio_track(segments, audio_output)
            
            if not audio_success:
                print("⚠️ Falha na criação de áudio, tentando método alternativo...")
                audio_success = self._create_audio_track_alternative(segments, audio_output)
            
            # 5. Mux final com fallback
            print("🔗 Combinando vídeo e áudio...")
            final_success = self._mux_final_video(video_output, audio_output, output_path)
            
            # Limpeza final
            self._cleanup_temp_files()
            
            if final_success:
                print("✅ Teaser gerado com sucesso!")
                return True
            else:
                print("❌ Falha no mux final")
                return False
            
        except Exception as e:
            print(f"❌ Erro na geração do teaser: {e}")
            self._cleanup_temp_files()
            return False
    
    def _select_teaser_segments(self, video_files: List[Dict]) -> List[Dict]:
        """Seleciona segmentos inteligentes para o teaser."""
        segments = []
        total_duration = 0.0
        
        print(f"📊 Analisando {len(video_files)} vídeos...")
        
        for i, video in enumerate(video_files[:self.config.test_limit]):
            video_path = video['path']
            duration = video.get('duration', 0.0)
            
            # Se não tem duração no status, obtém diretamente do arquivo
            if duration <= 0:
                duration = self._get_video_duration(video_path)
            
            print(f"   📹 {Path(video_path).name}: {duration:.1f}s")
            
            if duration <= 0:
                print(f"   ⚠️ Duração inválida, pulando")
                continue
            
            # Pega segmento do meio do vídeo (mais interessante)
            start_time = max(0.0, duration * 0.3)  # 30% do início
            end_time = min(duration, start_time + self.config.segment_duration)
            
            segment_duration = end_time - start_time
            print(f"   ✅ Segmento: {start_time:.1f}s-{end_time:.1f}s ({segment_duration:.1f}s)")
            
            if segment_duration >= 1.0:  # Mínimo 1 segundo
                segments.append({
                    'file': video_path,
                    'start': start_time,
                    'end': end_time,
                    'duration': segment_duration
                })
                total_duration += segment_duration
                
                if total_duration >= self.config.target_duration:
                    print(f"   🎯 Meta atingida: {total_duration:.1f}s")
                    break
        
        print(f"📊 Total selecionado: {len(segments)} segmentos, {total_duration:.1f}s")
        return segments
    
    def _create_video_segments(self, segments: List[Dict]) -> List[str]:
        """Cria segmentos de vídeo com sincronização perfeita."""
        video_segments = []
        
        for i, segment in enumerate(segments):
            output_path = str(self.outputs_dir / f"_teaser_v_{i:03d}.mp4")
            safe_remove(output_path)
            
            # Validação de duração
            file_duration = self._get_video_duration(segment['file'])
            start = segment['start']
            duration = segment['duration']
            
            if start >= file_duration:
                print(f"⚠️ Pulando segmento {i}: start >= duração do arquivo")
                continue
            
            if start + duration > file_duration:
                duration = file_duration - start
                print(f"⚠️ Ajustando duração do segmento {i} para {duration:.2f}s")
            
            # CORRIGIDO: -ss DEPOIS do -i para sincronização perfeita
            cmd = [
                "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                "-i", segment['file'],
                "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
                "-an",  # Remove áudio
                "-map", "0:v:0",
                "-c:v", "libx265", "-preset", "fast", "-crf", "23",  # Codec otimizado
                "-pix_fmt", "yuv420p",
                "-r", "30",  # Força 30fps
                "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black",
                "-movflags", "+faststart",
                output_path
            ]
            
            code, out, err = run_cmd(cmd, timeout=300)
            
            if code == 0:
                video_segments.append(output_path)
            else:
                print(f"⚠️ Erro ao cortar segmento {i}: {err[:200] if err else 'Erro desconhecido'}")
                # Fallback: tenta com -c copy
                cmd_fallback = [
                    "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                    "-i", segment['file'],
                    "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
                    "-an", "-c:v", "copy",
                    output_path
                ]
                
                code, out, err = run_cmd(cmd_fallback, timeout=60)
                if code == 0:
                    video_segments.append(output_path)
                else:
                    print(f"❌ Falha total no segmento {i}")
        
        return video_segments
    
    def _concat_videos_with_fallback(self, video_segments: List[str], output_path: str) -> bool:
        """Concatena vídeos com fallback robusto."""
        if not video_segments:
            return False
        
        if len(video_segments) == 1:
            # Apenas um segmento
            import shutil
            shutil.copy2(video_segments[0], output_path)
            return True
        
        # Tenta concatenação com re-encoding
        list_file = str(Path(output_path).parent / "_concat_list.txt")
        with open(list_file, 'w') as f:
            for segment in video_segments:
                # Usa caminho absoluto para evitar problemas de concat
                abs_path = Path(segment).resolve()
                f.write(f"file '{abs_path}'\n")
        
        cmd = [
            "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
            "-f", "concat", "-safe", "0", "-i", list_file,
            "-c:v", "libx265", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            output_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=600)
        
        if code == 0:
            safe_remove(list_file)
            return True
        
        print(f"⚠️ Re-encoding falhou (código {code}): {err[:200] if err else 'Erro desconhecido'}")
        
        # Fallback: concatenação simples
        print("⚠️ Tentando concatenação simples...")
        with open(list_file, 'w') as f:
            for segment in video_segments:
                # Usa caminho absoluto para evitar problemas de concat
                abs_path = Path(segment).resolve()
                f.write(f"file '{abs_path}'\n")
        
        cmd_fallback = [
            "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
            "-f", "concat", "-safe", "0", "-i", list_file,
            "-c", "copy",
            output_path
        ]
        
        code, out, err = run_cmd(cmd_fallback, timeout=300)
        safe_remove(list_file)
        
        if code == 0:
            return True
        else:
            print(f"❌ Concatenação simples também falhou (código {code}): {err[:200] if err else 'Erro desconhecido'}")
            return False
    
    def _create_audio_track(self, segments: List[Dict], output_path: str) -> bool:
        """Cria trilha de áudio sincronizada."""
        safe_remove(output_path)
        
        try:
            # Cria arquivos de áudio temporários
            temp_audios = []
            
            for i, segment in enumerate(segments):
                temp_audio = str(self.outputs_dir / f"_temp_audio_{i:03d}.wav")
                safe_remove(temp_audio)
                
                # Validação de duração
                file_duration = self._get_video_duration(segment['file'])
                if segment['start'] >= file_duration:
                    continue
                
                if segment['end'] > file_duration:
                    segment['end'] = file_duration
                
                # CORRIGIDO: -ss DEPOIS do -i para sincronização
                cmd = [
                    "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                    "-i", segment['file'],
                    "-ss", f"{segment['start']:.3f}", "-t", f"{segment['duration']:.3f}",
                    "-vn", "-ac", "2", "-ar", "48000",
                    "-c:a", "pcm_s16le",
                    temp_audio
                ]
                
                code, out, err = run_cmd(cmd, timeout=120)
                
                if code == 0:
                    temp_audios.append(temp_audio)
                else:
                    # Cria áudio silencioso se falhar
                    cmd_silent = [
                        "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                        "-f", "lavfi", "-i", f"anullsrc=duration={segment['duration']:.3f}",
                        "-ac", "2", "-ar", "48000",
                        temp_audio
                    ]
                    code, out, err = run_cmd(cmd_silent, timeout=30)
                    if code == 0:
                        temp_audios.append(temp_audio)
            
            if not temp_audios:
                return False
            
            # Concatena áudios
            if len(temp_audios) == 1:
                import shutil
                shutil.copy2(temp_audios[0], output_path)
            else:
                list_file = str(Path(output_path).parent / "_audio_list.txt")
                with open(list_file, 'w') as f:
                    for temp in temp_audios:
                        f.write(f"file '{temp}'\n")
                
                cmd = [
                    "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                    "-f", "concat", "-safe", "0", "-i", list_file,
                    "-c:a", "aac", "-b:a", "128k",
                    output_path
                ]
                
                code, out, err = run_cmd(cmd, timeout=300)
                safe_remove(list_file)
                
                if code != 0:
                    return False
            
            # Limpa arquivos temporários
            for temp in temp_audios:
                safe_remove(temp)
            
            return True
            
        except Exception as e:
            print(f"⚠️ Erro na criação de áudio: {e}")
            return False
    
    def _create_audio_track_alternative(self, segments: List[Dict], output_path: str) -> bool:
        """Método alternativo para criação de áudio."""
        safe_remove(output_path)
        
        try:
            print("🎵 Usando método alternativo de criação de áudio...")
            
            # Cria lista de arquivos de áudio temporários
            temp_audios = []
            
            for i, segment in enumerate(segments):
                temp_audio = str(self.outputs_dir / f"_temp_audio_alt_{i:03d}.wav")
                safe_remove(temp_audio)
                
                # Extrai áudio diretamente do vídeo original
                cmd = [
                    "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                    "-i", segment['file'],
                    "-ss", f"{segment['start']:.3f}", "-t", f"{segment['duration']:.3f}",
                    "-vn", "-ac", "2", "-ar", "48000",
                    "-c:a", "pcm_s16le",
                    temp_audio
                ]
                
                code, out, err = run_cmd(cmd, timeout=120)
                
                if code == 0:
                    temp_audios.append(temp_audio)
                else:
                    print(f"⚠️ Erro ao extrair áudio do segmento {i}, criando silêncio...")
                    # Cria áudio silencioso
                    cmd_silent = [
                        "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                        "-f", "lavfi", "-i", f"anullsrc=duration={segment['duration']:.3f}",
                        "-ac", "2", "-ar", "48000",
                        temp_audio
                    ]
                    code, out, err = run_cmd(cmd_silent, timeout=30)
                    if code == 0:
                        temp_audios.append(temp_audio)
            
            if not temp_audios:
                print("❌ Nenhum áudio extraído")
                return False
            
            # Concatena áudios usando método mais simples
            if len(temp_audios) == 1:
                import shutil
                shutil.copy2(temp_audios[0], output_path)
            else:
                # Usa concat demuxer mais robusto
                list_file = str(Path(output_path).parent / "_audio_alt_list.txt")
                with open(list_file, 'w') as f:
                    for temp in temp_audios:
                        abs_path = Path(temp).resolve()
                        f.write(f"file '{abs_path}'\n")
                
                cmd = [
                    "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                    "-f", "concat", "-safe", "0", "-i", list_file,
                    "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
                    output_path
                ]
                
                code, out, err = run_cmd(cmd, timeout=300)
                safe_remove(list_file)
                
                if code != 0:
                    print(f"❌ Concatenação de áudio falhou: {err[:200] if err else 'Erro desconhecido'}")
                    return False
            
            # Limpa arquivos temporários
            for temp in temp_audios:
                safe_remove(temp)
            
            print("✅ Áudio alternativo criado com sucesso!")
            return True
            
        except Exception as e:
            print(f"⚠️ Erro no método alternativo de áudio: {e}")
            return False
    
    def _mux_final_video(self, video_path: str, audio_path: str, output_path: str) -> bool:
        """Mux final com fallback robusto para áudio."""
        safe_remove(output_path)
        
        try:
            # Tenta mux com áudio se o arquivo existe
            if Path(audio_path).exists():
                print("🎵 Tentando mux com áudio...")
                
                # Primeira tentativa: mux direto
                cmd = [
                    "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                    "-i", video_path, "-i", audio_path,
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart",
                    output_path
                ]
                
                code, out, err = run_cmd(cmd, timeout=300)
                
                if code == 0:
                    print("✅ Mux com áudio bem-sucedido!")
                    return True
                else:
                    print(f"⚠️ Mux direto falhou: {err[:200] if err else 'Erro desconhecido'}")
                    
                    # Segunda tentativa: re-encoding de áudio
                    print("🎵 Tentando re-encoding de áudio...")
                    cmd_reencode = [
                        "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                        "-i", video_path, "-i", audio_path,
                        "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "libx265", "-preset", "fast", "-crf", "23",
                        "-c:a", "aac", "-b:a", "128k",
                        "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart",
                        output_path
                    ]
                    
                    code, out, err = run_cmd(cmd_reencode, timeout=600)
                    
                    if code == 0:
                        print("✅ Mux com re-encoding de áudio bem-sucedido!")
                        return True
                    else:
                        print(f"⚠️ Re-encoding de áudio falhou: {err[:200] if err else 'Erro desconhecido'}")
                        
                        # Terceira tentativa: sincronização manual
                        print("🎵 Tentando sincronização manual...")
                        cmd_sync = [
                            "ffmpeg", *FF_BASE, *FF_NOPROMPT, "-y",
                            "-i", video_path, "-i", audio_path,
                            "-filter_complex", "[0:v][1:a]concat=n=1:v=1:a=1[outv][outa]",
                            "-map", "[outv]", "-map", "[outa]",
                            "-c:v", "libx265", "-preset", "fast", "-crf", "23",
                            "-c:a", "aac", "-b:a", "128k",
                            "-pix_fmt", "yuv420p",
                            "-movflags", "+faststart",
                            output_path
                        ]
                        
                        code, out, err = run_cmd(cmd_sync, timeout=600)
                        
                        if code == 0:
                            print("✅ Mux com sincronização manual bem-sucedido!")
                            return True
                        else:
                            print(f"⚠️ Sincronização manual falhou: {err[:200] if err else 'Erro desconhecido'}")
            else:
                print("⚠️ Arquivo de áudio não encontrado")
            
            # Fallback final: apenas vídeo
            print("⚠️ Usando fallback final: apenas vídeo")
            import shutil
            shutil.copy2(video_path, output_path)
            return True
            
        except Exception as e:
            print(f"⚠️ Erro no mux final: {e}")
            return False
    
    def _get_video_duration(self, video_path: str) -> float:
        """Obtém duração do vídeo."""
        try:
            cmd = ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", 
                   "-of", "csv=p=0", video_path]
            code, out, err = run_cmd(cmd, timeout=30)
            if code == 0 and out:
                return float(out.strip())
        except Exception:
            pass
        return 0.0
    
    def _cleanup_temp_files(self) -> None:
        """Limpa arquivos temporários."""
        patterns = ["_teaser_v_*.mp4", "_temp_audio_*.wav", "_concat_list.txt", "_audio_list.txt"]
        for pattern in patterns:
            for file_path in self.outputs_dir.glob(pattern):
                try:
                    if file_path.is_file():
                        file_path.unlink()
                except Exception:
                    pass

class Etapa9(BaseEtapa):
    """Etapa 9: Teaser Automático (Versão Simplificada)."""
    
    def __init__(self):
        super().__init__(
            etapa_id=9,
            nome="Teaser Automático",
            descricao="Geração automática de teaser combinando melhores trechos"
        )
        self.config = TeaserConfig()
    
    def execute(self) -> bool:
        """Executa a etapa 9."""
        print("🎬 Gerando teaser automático...")
        print()
        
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
        
        # Cria diretório de outputs
        outputs_dir = workspace_root / "outputs"
        outputs_dir.mkdir(parents=True, exist_ok=True)
        
        # Caminho do teaser final (diretamente na pasta outputs)
        teaser_path = outputs_dir / "teaser_final.mp4"
        print(f"🎬 Criando teaser final: {teaser_path}")
        
        # Cria gerador de teaser
        generator = TeaserGenerator(workspace_root, self.config)
        
        # Gera teaser
        success = generator.generate_teaser(video_files, str(teaser_path))
        
        if success:
            # Limpa arquivos temporários
            print("🧹 Limpando arquivos temporários...")
            cleaned = self.cleanup_temp_files()
            if cleaned > 0:
                print(f"   Removidos {cleaned} arquivos temporários")
            
            # Salva status de sucesso
            self._save_teaser_status(status, str(teaser_path))
            self.print_success(f"Teaser gerado com sucesso: {teaser_path}")
            return True
        else:
            # Limpa arquivos temporários mesmo em caso de erro
            print("🧹 Limpando arquivos temporários...")
            cleaned = self.cleanup_temp_files()
            if cleaned > 0:
                print(f"   Removidos {cleaned} arquivos temporários")
            
            # Salva status de erro
            self._save_teaser_error(status, "Falha na geração do teaser")
            self.print_error("Falha na geração do teaser")
            return False
    
    def _save_teaser_status(self, status: Dict, teaser_path: str) -> None:
        """Salva status de sucesso do teaser."""
        teaser_status = {
            "teaser_available": True,
            "teaser_implemented": True,
            "teaser_generated": True,
            "teaser_path": teaser_path,
            "teaser_duration": self.config.target_duration,
            "teaser_size": Path(teaser_path).stat().st_size if Path(teaser_path).exists() else 0
        }
        
        # Salva no módulo de processamento
        processing_status = status.get("processing", {})
        processing_status.update(teaser_status)
        self.status_manager.save_processing(processing_status)
    
    def _save_teaser_error(self, status: Dict, error_message: str) -> None:
        """Salva status de erro do teaser."""
        teaser_status = {
            "teaser_available": False,
            "teaser_implemented": True,
            "teaser_generated": False,
            "teaser_error": error_message
        }
        
        # Salva no módulo de processamento
        processing_status = status.get("processing", {})
        processing_status.update(teaser_status)
        self.status_manager.save_processing(processing_status)
