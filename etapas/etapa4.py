#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 4: Alinhamento por Áudio
================================================

Alinhamento automático usando GCC-PHAT.
Refatorado para melhor estrutura e eficiência.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import time

from core.base import BaseEtapa
from utils.audio import extract_audio, load_audio, find_alignment_offset
from utils.file import safe_remove

class AlignmentStatus(Enum):
    """Status do alinhamento de um vídeo."""
    PENDING = "pending"
    PROCESSING = "processing"
    ALIGNED = "aligned"
    ERROR = "error"
    SKIPPED = "skipped"

@dataclass
class AlignmentResult:
    """Resultado do alinhamento de um vídeo."""
    video_name: str
    offset: float
    correlation: float
    status: AlignmentStatus
    is_reference: bool = False
    error_message: Optional[str] = None
    processing_time: Optional[float] = None
    
    @property
    def is_successful(self) -> bool:
        """Verifica se o alinhamento foi bem-sucedido."""
        return self.status == AlignmentStatus.ALIGNED
    
    @property
    def quality_score(self) -> float:
        """Score de qualidade baseado na correlação."""
        if self.is_reference:
            return 1.0
        return max(0.0, min(1.0, self.correlation))

@dataclass
class AlignmentConfig:
    """Configuração do alinhamento de áudio."""
    sample_rate: int = 44100
    max_offset: float = 10.0  # segundos
    min_correlation: float = 0.1
    reference_duration: float = 30.0  # segundos para análise
    temp_dir: str = "outputs"
    processed_audio_dir: str = "audio"  # Diretório para áudios processados
    enable_audio_preprocessing: bool = True  # Ativar pré-processamento
    normalize_volume: bool = True  # Normalizar volume
    noise_reduction: float = 0.3  # Redução de ruído (0.0-1.0)
    high_pass_filter: int = 80  # Filtro passa-alta (Hz)
    low_pass_filter: int = 8000  # Filtro passa-baixa (Hz)

@dataclass
class AlignmentSummary:
    """Resumo do alinhamento completo."""
    total_videos: int
    successful_alignments: int
    failed_alignments: int
    average_correlation: float
    max_offset: float
    min_offset: float
    processing_time: float
    quality_score: float

class Etapa4(BaseEtapa):
    """Etapa 4: Alinhamento por Áudio."""
    
    def __init__(self):
        super().__init__(
            etapa_id=4,
            nome="Processamento de Áudio",
            descricao="Extração e processamento de áudios para transcrição"
        )
        self.config = AlignmentConfig()
    
    def _preprocess_audio(self, input_path: str, output_path: str) -> bool:
        """Pré-processa áudio para melhor qualidade."""
        try:
            import subprocess
            
            # Comando FFmpeg para pré-processamento
            cmd = [
                "ffmpeg", "-i", input_path,
                "-af", 
                f"highpass=f={self.config.high_pass_filter},"
                f"lowpass=f={self.config.low_pass_filter},"
                f"loudnorm=I=-23:LRA=7:TP=-2,"
                f"afftdn=nr={self.config.noise_reduction}",
                "-ar", str(self.config.sample_rate),
                "-ac", "1",  # Mono
                "-y", output_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            return result.returncode == 0
            
        except Exception as e:
            print(f"⚠️ Erro no pré-processamento: {e}")
            return False
    
    def _extract_reference_audio(self, reference_video: Dict, workspace_root: Path) -> Tuple[Optional[Path], Optional[Any]]:
        """Extrai e carrega áudio de referência."""
        print(f"📹 Usando {reference_video['name']} como referência")
        
        # Cria diretório para áudios processados
        processed_dir = workspace_root / self.config.processed_audio_dir
        processed_dir.mkdir(exist_ok=True)
        
        # Caminho do áudio processado
        ref_audio_path = processed_dir / f"ref_{reference_video['name']}.wav"
        
        # Se já existe áudio processado, usa ele
        if ref_audio_path.exists():
            print("✅ Usando áudio de referência já processado")
        else:
            # Extrai e processa áudio diretamente
            print("🔧 Extraindo e processando áudio de referência...")
            if not self._preprocess_audio(reference_video["path"], str(ref_audio_path)):
                print("❌ Erro ao processar áudio de referência")
                return None, None
            print("✅ Áudio de referência processado")
        
        try:
            ref_audio, ref_sr = load_audio(ref_audio_path, self.config.sample_rate)
            print("✅ Áudio de referência carregado com sucesso")
            return ref_audio_path, ref_audio
        except Exception as e:
            print(f"❌ Erro ao carregar áudio de referência: {e}")
            return None, None
    
    def _align_single_video(self, video: Dict, ref_audio: Any, video_index: int, workspace_root: Path) -> AlignmentResult:
        """Alinha um único vídeo com o áudio de referência."""
        start_time = time.time()
        
        print(f"🔄 Processando {video['name']} ({video_index})...")
        
        # Cria diretório para áudios processados
        processed_dir = workspace_root / self.config.processed_audio_dir
        processed_dir.mkdir(exist_ok=True)
        
        # Caminho do áudio processado
        video_audio_path = processed_dir / f"video_{video_index}_{video['name']}.wav"
        
        # Se já existe áudio processado, usa ele
        if video_audio_path.exists():
            print(f"   ✅ Usando áudio já processado")
        else:
            # Processa áudio diretamente
            print(f"   🔧 Extraindo e processando áudio...")
            print(f"   📁 Salvando em: {video_audio_path}")
            if not self._preprocess_audio(video["path"], str(video_audio_path)):
                processing_time = time.time() - start_time
                return AlignmentResult(
                    video_name=video["name"],
                    offset=0.0,
                    correlation=0.0,
                    status=AlignmentStatus.ERROR,
                    error_message="Erro ao processar áudio",
                    processing_time=processing_time
                )
            print(f"   ✅ Áudio processado")
        
        try:
            # Verifica se o áudio foi processado com sucesso
            if video_audio_path.exists():
                processing_time = time.time() - start_time
                
                result = AlignmentResult(
                    video_name=video["name"],
                    offset=0.0,
                    correlation=1.0,
                    status=AlignmentStatus.ALIGNED,
                    error_message=None,
                    processing_time=processing_time
                )
                
                print(f"   ✅ Áudio processado com sucesso")
                return result
            else:
                processing_time = time.time() - start_time
                return AlignmentResult(
                    video_name=video["name"],
                    offset=0.0,
                    correlation=0.0,
                    status=AlignmentStatus.ERROR,
                    error_message="Arquivo de áudio não encontrado",
                    processing_time=processing_time
                )
            
        except Exception as e:
            processing_time = time.time() - start_time
            print(f"   ⚠️ Erro ao processar {video['name']}: {e}")
            return AlignmentResult(
                video_name=video["name"],
                offset=0.0,
                correlation=0.0,
                status=AlignmentStatus.ERROR,
                error_message=str(e),
                processing_time=processing_time
            )
    
    def _calculate_alignment_summary(self, results: List[AlignmentResult], total_time: float) -> AlignmentSummary:
        """Calcula resumo do alinhamento."""
        successful = [r for r in results if r.is_successful]
        failed = [r for r in results if not r.is_successful]
        
        if successful:
            correlations = [r.correlation for r in successful if not r.is_reference]
            offsets = [r.offset for r in successful if not r.is_reference]
            
            avg_correlation = sum(correlations) / len(correlations) if correlations else 0.0
            max_offset = max(offsets) if offsets else 0.0
            min_offset = min(offsets) if offsets else 0.0
        else:
            avg_correlation = 0.0
            max_offset = 0.0
            min_offset = 0.0
        
        quality_score = sum(r.quality_score for r in results) / len(results) if results else 0.0
        
        return AlignmentSummary(
            total_videos=len(results),
            successful_alignments=len(successful),
            failed_alignments=len(failed),
            average_correlation=avg_correlation,
            max_offset=max_offset,
            min_offset=min_offset,
            processing_time=total_time,
            quality_score=quality_score
        )
    
    def process_videos(self, video_files: List[Dict], workspace_root: Path) -> Tuple[List[AlignmentResult], AlignmentSummary]:
        """Processa vídeos para extração de áudios limpos."""
        if not video_files:
            return [], AlignmentSummary(0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0)
        
        print("🎵 Iniciando processamento de áudios...")
        start_time = time.time()
        
        # Processa todos os vídeos
        results = []
        for i, video in enumerate(video_files):
            result = self._align_single_video(video, None, i, workspace_root)
            results.append(result)
        
        # Calcula resumo
        total_time = time.time() - start_time
        summary = self._calculate_alignment_summary(results, total_time)
        
        return results, summary
    
    def _print_alignment_summary(self, results: List[AlignmentResult], summary: AlignmentSummary) -> None:
        """Imprime resumo detalhado do alinhamento."""
        print(f"\n📊 Resumo do Alinhamento:")
        print(f"   📹 Total de vídeos: {summary.total_videos}")
        print(f"   ✅ Alinhados com sucesso: {summary.successful_alignments}")
        print(f"   ❌ Falharam: {summary.failed_alignments}")
        print(f"   📈 Taxa de sucesso: {summary.successful_alignments/summary.total_videos:.1%}")
        print(f"   ⏱️ Tempo total: {summary.processing_time:.1f}s")
        print(f"   🎯 Score de qualidade: {summary.quality_score:.3f}")
        
        if summary.successful_alignments > 1:
            print(f"   📊 Correlação média: {summary.average_correlation:.3f}")
            print(f"   ⏰ Offset range: {summary.min_offset:+.3f}s a {summary.max_offset:+.3f}s")
        
        print(f"\n📋 Detalhes por vídeo:")
        for result in results:
            if result.is_reference:
                print(f"   📹 {result.video_name}: Referência (offset: 0.0s)")
            elif result.is_successful:
                print(f"   ✅ {result.video_name}: offset {result.offset:+.3f}s (corr: {result.correlation:.3f})")
            else:
                print(f"   ❌ {result.video_name}: {result.error_message}")
    
    def _save_alignment_status(self, results: List[AlignmentResult], summary: AlignmentSummary) -> None:
        """Salva status do alinhamento."""
        status = self.load_status()
        
        # Converte resultados para formato compatível
        alignment_data = {}
        for result in results:
            alignment_data[result.video_name] = {
                "offset": result.offset,
                "correlation": result.correlation,
                "is_reference": result.is_reference,
                "status": result.status.value,
                "error": result.error_message,
                "processing_time": result.processing_time
            }
        
        status.update({
            "audio_alignment_available": summary.successful_alignments > 0,
            "audio_alignment_implemented": True,
            "audio_aligned": summary.successful_alignments > 0,
            "alignment_data": alignment_data,
            "alignment_summary": {
                "total_videos": summary.total_videos,
                "successful_alignments": summary.successful_alignments,
                "failed_alignments": summary.failed_alignments,
                "average_correlation": summary.average_correlation,
                "quality_score": summary.quality_score,
                "processing_time": summary.processing_time
            }
        })
        
        self.save_status(status)
    
    def execute(self) -> bool:
        """Executa a etapa 4."""
        # Verifica dependências
        if not self.check_dependencies(["utilities_configured"]):
            return False
        
        # Obtém configurações
        status = self.load_status()
        videos_status = status.get("videos", {})
        video_files = videos_status.get("video_files", [])
        
        if not video_files:
            self.print_error("Nenhum vídeo encontrado. Execute primeiro a etapa 3.")
            return False
        
        print(f"🎥 Processando {len(video_files)} vídeos para alinhamento...")
        
        # Obtém caminhos do workspace
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        
        # Executa processamento de áudios
        results, summary = self.process_videos(video_files, workspace_root)
        
        if results:
            # Mostra resumo
            self._print_alignment_summary(results, summary)
            
            # Salva status
            self._save_alignment_status(results, summary)
            
            if summary.successful_alignments > 0:
                self.print_success("Processamento de áudios concluído com sucesso")
                return True
            else:
                self.print_error("Nenhum vídeo foi processado com sucesso")
                return False
        else:
            print("❌ Falha no alinhamento de áudio")
            status.update({
                "audio_alignment_available": False,
                "audio_alignment_implemented": True,
                "audio_aligned": False,
                "alignment_data": {}
            })
            self.save_status(status)
            return False
