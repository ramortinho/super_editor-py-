#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 5: Alinhamento por Texto
================================================

Transcrição e alinhamento usando Whisper.
Refatorado para melhor estrutura e preparação para implementação futura.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import time

from core.base import BaseEtapa

class TranscriptionStatus(Enum):
    """Status da transcrição de um vídeo."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"
    SKIPPED = "skipped"

@dataclass
class TranscriptionResult:
    """Resultado da transcrição de um vídeo."""
    video_name: str
    text: str
    segments: List[Dict[str, Any]]
    language: str
    confidence: float
    status: TranscriptionStatus
    processing_time: Optional[float] = None
    error_message: Optional[str] = None
    
    @property
    def is_successful(self) -> bool:
        """Verifica se a transcrição foi bem-sucedida."""
        return self.status == TranscriptionStatus.COMPLETED
    
    @property
    def word_count(self) -> int:
        """Conta o número de palavras na transcrição."""
        return len(self.text.split()) if self.text else 0
    
    @property
    def duration(self) -> float:
        """Duração total dos segmentos."""
        if not self.segments:
            return 0.0
        return max(seg.get('end', 0) for seg in self.segments)

@dataclass
class TextAlignmentConfig:
    """Configuração do alinhamento por texto."""
    model_size: str = "large-v3"  # Modelo mais robusto por padrão
    language: Optional[str] = "pt"  # Português como idioma base
    beam_size: int = 5
    best_of: int = 5
    temperature: float = 0.2  # Ligeiramente mais criativo para áudios com ruído
    condition_on_previous_text: bool = True
    initial_prompt: Optional[str] = None  # Removido para evitar interferência
    word_timestamps: bool = True
    prepend_punctuations: str = "\"'([{-"
    append_punctuations: str = "\"'.!?:;)]}、"
    use_processed_audio: bool = True  # Usar áudios processados da Etapa 4

@dataclass
class TextAlignmentSummary:
    """Resumo do alinhamento por texto."""
    total_videos: int
    successful_transcriptions: int
    failed_transcriptions: int
    total_words: int
    average_confidence: float
    processing_time: float
    languages_detected: List[str]

class Etapa5(BaseEtapa):
    """Etapa 5: Alinhamento por Texto."""
    
    def __init__(self, model_size: str = "large-v3"):
        super().__init__(
            etapa_id=5,
            nome="Alinhamento por Texto",
            descricao="Transcrição e alinhamento usando Whisper"
        )
        self.config = TextAlignmentConfig()
        self.config.model_size = model_size
    
    def _check_whisper_availability(self) -> bool:
        """Verifica se o Whisper está disponível."""
        try:
            import faster_whisper
            print("✅ faster-whisper disponível")
            return True
        except ImportError:
            try:
                import whisper
                print("✅ whisper disponível")
                return True
            except ImportError:
                print("❌ Whisper não disponível")
                print("   Execute a etapa 1 primeiro para instalar dependências")
                return False
    
    def _check_whisper_model(self) -> bool:
        """Verifica se o modelo Whisper está disponível."""
        try:
            import faster_whisper
            from faster_whisper import WhisperModel
            
            # Tenta carregar o modelo
            model = WhisperModel(self.config.model_size, device="cpu", compute_type="int8")
            print(f"✅ Modelo Whisper '{self.config.model_size}' disponível")
            return True
        except Exception as e:
            print(f"❌ Erro ao carregar modelo Whisper: {e}")
            return False
    
    def _estimate_remaining_time(self, video_index: int, total_videos: int, processing_times: List[float]) -> str:
        """Calcula tempo estimado restante baseado no histórico."""
        if video_index <= 1 or not processing_times:
            return "Calculando..."
        
        # Calcula tempo médio por vídeo
        avg_time = sum(processing_times) / len(processing_times)
        
        # Calcula vídeos restantes
        remaining_videos = total_videos - video_index + 1
        
        # Estima tempo restante
        estimated_remaining = avg_time * remaining_videos
        
        if estimated_remaining < 60:
            return f"{estimated_remaining:.0f}s"
        else:
            minutes = int(estimated_remaining // 60)
            seconds = int(estimated_remaining % 60)
            return f"{minutes}m {seconds}s"
    
    def _format_time(self, seconds: float) -> str:
        """Formata tempo em segundos para string legível."""
        if seconds < 60:
            return f"{seconds:.0f}s"
        else:
            minutes = int(seconds // 60)
            seconds = int(seconds % 60)
            return f"{minutes}m {seconds}s"
    
    def _get_audio_path(self, video_path: str, video_name: str, video_index: int) -> str:
        """Obtém o caminho do áudio (processado ou original)."""
        if self.config.use_processed_audio:
            # Tenta usar áudio processado da Etapa 4
            processed_audio_path = f"workspace/audio/video_{video_index}_{video_name}.wav"
            if Path(processed_audio_path).exists():
                return processed_audio_path
        
        # Usa áudio original se processado não estiver disponível
        return video_path
    
    def _transcribe_video(self, video_path: str, video_name: str, video_index: int, total_videos: int, processing_times: List[float] = None) -> TranscriptionResult:
        """Transcreve um único vídeo."""
        start_time = time.time()
        
        print(f"🎤 Transcrevendo Vídeo {video_index}/{total_videos}: {video_name}...")
        
        # Mostra tempo estimado para o vídeo atual (desde o primeiro vídeo)
        if processing_times:
            avg_time = sum(processing_times) / len(processing_times)
            estimated_video = self._format_time(avg_time)
            print(f"   Tempo estimado para este vídeo: {estimated_video}")
            
            # Mostra tempo estimado restante total
            estimated_total = self._estimate_remaining_time(video_index, total_videos, processing_times)
            print(f"   Tempo estimado restante total: {estimated_total}")
        
        try:
            import faster_whisper
            from faster_whisper import WhisperModel
            
            # Obtém caminho do áudio (processado ou original)
            audio_path = self._get_audio_path(video_path, video_name, video_index)
            
            # Carrega modelo (com int8 para compatibilidade CPU)
            model = WhisperModel(self.config.model_size, device="cpu", compute_type="int8")
            
            # Transcreve
            segments, info = model.transcribe(
                audio_path,
                language=self.config.language,
                beam_size=self.config.beam_size,
                best_of=self.config.best_of,
                temperature=self.config.temperature,
                condition_on_previous_text=self.config.condition_on_previous_text,
                initial_prompt=self.config.initial_prompt,
                word_timestamps=self.config.word_timestamps,
                prepend_punctuations=self.config.prepend_punctuations,
                append_punctuations=self.config.append_punctuations
            )
            
            # Processa segmentos
            segment_list = []
            full_text = ""
            
            for segment in segments:
                segment_data = {
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text.strip(),
                    "words": []
                }
                
                if hasattr(segment, 'words') and segment.words:
                    segment_data["words"] = [
                        {
                            "start": word.start,
                            "end": word.end,
                            "word": word.word,
                            "probability": word.probability
                        }
                        for word in segment.words
                    ]
                
                segment_list.append(segment_data)
                full_text += segment.text + " "
            
            processing_time = time.time() - start_time
            
            # Mostra tempo executado
            print(f"   Tempo executado: {self._format_time(processing_time)}")
            
            result = TranscriptionResult(
                video_name=video_name,
                text=full_text.strip(),
                segments=segment_list,
                language=info.language,
                confidence=info.language_probability,
                status=TranscriptionStatus.COMPLETED,
                processing_time=processing_time
            )
            
            print(f"   ✅ Transcrito: {result.word_count} palavras, {result.duration:.1f}s")
            return result
            
        except Exception as e:
            processing_time = time.time() - start_time
            print(f"   ❌ Erro na transcrição: {e}")
            return TranscriptionResult(
                video_name=video_name,
                text="",
                segments=[],
                language="",
                confidence=0.0,
                status=TranscriptionStatus.ERROR,
                processing_time=processing_time,
                error_message=str(e)
            )
    
    def _calculate_transcription_summary(self, results: List[TranscriptionResult], total_time: float) -> TextAlignmentSummary:
        """Calcula resumo das transcrições."""
        successful = [r for r in results if r.is_successful]
        failed = [r for r in results if not r.is_successful]
        
        total_words = sum(r.word_count for r in successful)
        languages = list(set(r.language for r in successful if r.language))
        
        if successful:
            avg_confidence = sum(r.confidence for r in successful) / len(successful)
        else:
            avg_confidence = 0.0
        
        return TextAlignmentSummary(
            total_videos=len(results),
            successful_transcriptions=len(successful),
            failed_transcriptions=len(failed),
            total_words=total_words,
            average_confidence=avg_confidence,
            processing_time=total_time,
            languages_detected=languages
        )
    
    def _print_transcription_summary(self, results: List[TranscriptionResult], summary: TextAlignmentSummary) -> None:
        """Imprime resumo das transcrições."""
        print(f"\n📊 Resumo das Transcrições:")
        print(f"   📹 Total de vídeos: {summary.total_videos}")
        print(f"   ✅ Transcritos com sucesso: {summary.successful_transcriptions}")
        print(f"   ❌ Falharam: {summary.failed_transcriptions}")
        print(f"   📈 Taxa de sucesso: {summary.successful_transcriptions/summary.total_videos:.1%}")
        print(f"   📝 Total de palavras: {summary.total_words}")
        print(f"   🎯 Confiança média: {summary.average_confidence:.3f}")
        # Formata tempo como HH:MM:SS
        total_seconds = int(summary.processing_time)
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        time_str = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        print(f"   ⏱️ Tempo total: {time_str}")
        
        if summary.languages_detected:
            print(f"   🌍 Idiomas detectados: {', '.join(summary.languages_detected)}")
        
        print(f"\n📋 Detalhes por vídeo:")
        for result in results:
            if result.is_successful:
                print(f"   ✅ {result.video_name}: {result.word_count} palavras, {result.language} ({result.confidence:.3f})")
            else:
                print(f"   ❌ {result.video_name}: {result.error_message}")
    
    def _save_transcription_status(self, results: List[TranscriptionResult], summary: TextAlignmentSummary) -> None:
        """Salva status das transcrições."""
        status = self.load_status()
        
        # Cria diretório de transcrições se não existir
        transcriptions_dir = Path("workspace/transcriptions")
        transcriptions_dir.mkdir(exist_ok=True)
        
        # Converte resultados para formato compatível
        transcription_data = {}
        for result in results:
            transcription_data[result.video_name] = {
                "text": result.text,
                "segments": result.segments,
                "language": result.language,
                "confidence": result.confidence,
                "status": result.status.value,
                "word_count": result.word_count,
                "duration": result.duration,
                "error": result.error_message,
                "processing_time": result.processing_time
            }
        
        # Salva dados de transcrição na pasta transcriptions
        import json
        transcription_file = transcriptions_dir / "transcription.json"
        with open(transcription_file, 'w', encoding='utf-8') as f:
            json.dump(transcription_data, f, ensure_ascii=False, indent=2)
        
        print(f"📁 Transcrições salvas em: {transcription_file}")
        
        status.update({
            "text_alignment_available": summary.successful_transcriptions > 0,
            "text_alignment_implemented": True,
            "text_aligned": summary.successful_transcriptions > 0,
            "transcription_data": transcription_data,
            "transcription_file": str(transcription_file),
            "transcription_summary": {
                "total_videos": summary.total_videos,
                "successful_transcriptions": summary.successful_transcriptions,
                "failed_transcriptions": summary.failed_transcriptions,
                "total_words": summary.total_words,
                "average_confidence": summary.average_confidence,
                "processing_time": summary.processing_time,
                "languages_detected": summary.languages_detected
            }
        })
        
        self.save_status(status)
    
    def execute(self) -> bool:
        """Executa a etapa 5."""
        print("🎤 Configurando alinhamento por texto...")
        print()
        
        # Verifica dependências
        if not self.check_dependencies(["utilities_configured"]):
            return False
        
        # Verifica disponibilidade do Whisper
        if not self._check_whisper_availability():
            status = self.load_status()
            status.update({
                "text_alignment_available": False,
                "text_alignment_implemented": True,
                "text_aligned": False
            })
            self.save_status(status)
            return False
        
        # Verifica modelo
        if not self._check_whisper_model():
            status = self.load_status()
            status.update({
                "text_alignment_available": False,
                "text_alignment_implemented": True,
                "text_aligned": False
            })
            self.save_status(status)
            return False
        
        # Obtém configurações
        status = self.load_status()
        videos_status = status.get("videos", {})
        video_files = videos_status.get("video_files", [])
        
        if not video_files:
            self.print_error("Nenhum vídeo encontrado. Execute primeiro a etapa 3.")
            return False
        
        print(f"🎥 Processando {len(video_files)} vídeos para transcrição...")
        
        # Executa transcrições
        start_time = time.time()
        results = []
        processing_times = []
        
        for i, video in enumerate(video_files, 1):
            result = self._transcribe_video(video["path"], video["name"], i, len(video_files), processing_times)
            results.append(result)
            
            # Adiciona tempo de processamento ao histórico
            if result.processing_time:
                processing_times.append(result.processing_time)
        
        total_time = time.time() - start_time
        
        # Calcula resumo
        summary = self._calculate_transcription_summary(results, total_time)
        
        # Mostra resumo
        self._print_transcription_summary(results, summary)
        
        # Salva status
        self._save_transcription_status(results, summary)
        
        if summary.successful_transcriptions > 0:
            self.print_success("Alinhamento por texto concluído com sucesso")
            return True
        else:
            self.print_error("Nenhuma transcrição foi bem-sucedida")
            return False
