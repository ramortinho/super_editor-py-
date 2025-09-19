#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Super Editor - Etapa 3: Configuração de Utilitários
======================================================

Configura utilitários e detecta vídeos para processamento.
Refatorado para melhor estrutura e eficiência.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from core.base import BaseEtapa
from utils.file import list_video_files, format_seconds, human_size, log_space
from utils.video import get_video_info, run_cmd, FF_BASE, FF_NOPROMPT

class VideoStatus(Enum):
    """Status de processamento do vídeo."""
    READY = "ready"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"
    SKIPPED = "skipped"

@dataclass
class VideoInfo:
    """Informações detalhadas de um vídeo."""
    name: str
    path: str
    duration: float
    size: int
    resolution: str
    status: VideoStatus = VideoStatus.READY
    error_message: Optional[str] = None
    processing_time: Optional[float] = None
    
    @property
    def duration_str(self) -> str:
        """Duração formatada."""
        return format_seconds(self.duration)
    
    @property
    def size_str(self) -> str:
        """Tamanho formatado."""
        return human_size(self.size)
    
    @property
    def is_valid(self) -> bool:
        """Verifica se o vídeo é válido para processamento."""
        return self.status != VideoStatus.ERROR and self.duration > 0

@dataclass
class VideoCollection:
    """Coleção de vídeos para processamento."""
    videos: List[VideoInfo]
    total_count: int
    test_mode: bool
    test_limit: int
    
    @property
    def valid_videos(self) -> List[VideoInfo]:
        """Vídeos válidos para processamento."""
        return [v for v in self.videos if v.is_valid]
    
    @property
    def total_duration(self) -> float:
        """Duração total dos vídeos."""
        return sum(v.duration for v in self.valid_videos)
    
    @property
    def total_size(self) -> int:
        """Tamanho total dos vídeos."""
        return sum(v.size for v in self.valid_videos)

@dataclass
class VideoCharacteristics:
    """Características dos vídeos."""
    resolutions: Dict[str, int]
    duration_stats: Dict[str, float]
    size_stats: Dict[str, int]
    codec_info: Dict[str, Any]
    quality_metrics: Dict[str, Any]

class Etapa3(BaseEtapa):
    """Etapa 3: Configuração de Utilitários."""
    
    # Configurações
    TEST_LIMIT = 0  # 0 = todos os vídeos
    MIN_DURATION = 1.0  # segundos
    MAX_DURATION = 3600.0  # 1 hora
    SUPPORTED_FORMATS = {'.mp4', '.mov', '.m4v', '.mkv', '.avi', '.wmv', '.flv', '.webm'}
    
    def __init__(self):
        super().__init__(
            etapa_id=3,
            nome="Configuração de Utilitários",
            descricao="Detecta vídeos e configura utilitários de processamento"
        )
    
    def test_ffmpeg(self) -> bool:
        """Testa se FFmpeg está funcionando corretamente."""
        try:
            print("🔧 Testando FFmpeg...")
            cmd = ["ffmpeg", *FF_BASE, *FF_NOPROMPT, "-f", "lavfi", "-i", "testsrc=duration=1:size=320x240:rate=1", 
                   "-f", "null", "-"]
            code, out, err = run_cmd(cmd, timeout=30)
            
            if code == 0:
                print("✅ FFmpeg funcionando corretamente")
                return True
            else:
                print(f"❌ FFmpeg com problemas: {err}")
                return False
        except Exception as e:
            print(f"❌ Erro ao testar FFmpeg: {e}")
            return False
    
    def _validate_video(self, video_data: Dict[str, Any]) -> VideoInfo:
        """Valida e cria VideoInfo a partir dos dados do vídeo."""
        video_info = VideoInfo(
            name=video_data["name"],
            path=video_data["path"],
            duration=video_data["duration"],
            size=video_data["size"],
            resolution=video_data["resolution"]
        )
        
        # Validações
        if video_info.duration < self.MIN_DURATION:
            video_info.status = VideoStatus.ERROR
            video_info.error_message = f"Duração muito curta: {video_info.duration_str}"
        elif video_info.duration > self.MAX_DURATION:
            video_info.status = VideoStatus.ERROR
            video_info.error_message = f"Duração muito longa: {video_info.duration_str}"
        elif video_info.resolution == "Unknown":
            video_info.status = VideoStatus.ERROR
            video_info.error_message = "Resolução não detectada"
        
        return video_info
    
    def _detect_videos(self, sources_dir: Path) -> VideoCollection:
        """Detecta e valida vídeos no diretório sources."""
        print(f"📁 Verificando vídeos em: {sources_dir}")
        
        # Lista todos os vídeos
        all_video_data = list_video_files(sources_dir)
        all_videos = [self._validate_video(video_data) for video_data in all_video_data]
        
        # Aplica limitação para testes
        test_mode = self.TEST_LIMIT > 0 and len(all_videos) > self.TEST_LIMIT
        if test_mode:
            print(f"⚠️ Modo teste: limitando a {self.TEST_LIMIT} vídeos para análise mais rápida")
            videos = all_videos[:self.TEST_LIMIT]
        else:
            videos = all_videos
        
        # Mostra resultados
        if videos:
            valid_count = len([v for v in videos if v.is_valid])
            print(f"✅ Encontrados {len(videos)} vídeos para processamento ({valid_count} válidos):")
            
            for video in videos:
                status_icon = "✅" if video.is_valid else "❌"
                error_info = f" - {video.error_message}" if video.error_message else ""
                print(f"   {status_icon} {video.name} ({video.resolution}, {video.duration_str}, {video.size_str}){error_info}")
            
            if test_mode:
                print(f"   ... e mais {len(all_videos) - self.TEST_LIMIT} vídeos não processados")
        else:
            print("⚠️ Nenhum vídeo encontrado em sources/")
            print("   Coloque seus vídeos na pasta sources/ para processar")
        
        return VideoCollection(
            videos=videos,
            total_count=len(all_videos),
            test_mode=test_mode,
            test_limit=self.TEST_LIMIT
        )
    
    def _analyze_video_characteristics(self, video_collection: VideoCollection) -> VideoCharacteristics:
        """Analisa características detalhadas dos vídeos."""
        if not video_collection.valid_videos:
            return VideoCharacteristics(
                resolutions={},
                duration_stats={},
                size_stats={},
                codec_info={},
                quality_metrics={}
            )
        
        videos = video_collection.valid_videos
        
        # Análise de resoluções
        resolutions = {}
        for video in videos:
            res = video.resolution
            resolutions[res] = resolutions.get(res, 0) + 1
        
        # Análise de durações
        durations = [v.duration for v in videos]
        duration_stats = {
            "total": sum(durations),
            "average": sum(durations) / len(durations),
            "min": min(durations),
            "max": max(durations),
            "median": sorted(durations)[len(durations) // 2]
        }
        
        # Análise de tamanhos
        sizes = [v.size for v in videos]
        size_stats = {
            "total": sum(sizes),
            "average": sum(sizes) / len(sizes),
            "min": min(sizes),
            "max": max(sizes)
        }
        
        # Análise de codecs (simplificada)
        codec_info = {
            "supported_formats": len(self.SUPPORTED_FORMATS),
            "detected_formats": len(set(Path(v.path).suffix.lower() for v in videos))
        }
        
        # Métricas de qualidade
        quality_metrics = {
            "valid_videos": len(videos),
            "invalid_videos": len(video_collection.videos) - len(videos),
            "validity_rate": len(videos) / len(video_collection.videos) if video_collection.videos else 0,
            "test_mode": video_collection.test_mode
        }
        
        return VideoCharacteristics(
            resolutions=resolutions,
            duration_stats=duration_stats,
            size_stats=size_stats,
            codec_info=codec_info,
            quality_metrics=quality_metrics
        )
    
    def _configure_utilities(self) -> bool:
        """Configura utilitários de processamento."""
        print("🔧 Configurando utilitários...")
        
        # Testa FFmpeg
        ffmpeg_ok = self.test_ffmpeg()
        if not ffmpeg_ok:
            self.print_error("FFmpeg não está funcionando corretamente")
            return False
        
        print("✅ Utilitários configurados com sucesso")
        return True
    
    def _print_video_analysis(self, video_collection: VideoCollection, characteristics: VideoCharacteristics) -> None:
        """Imprime análise detalhada dos vídeos."""
        print("📊 Análise dos Vídeos:")
        print(f"   📹 Total processados: {len(video_collection.videos)}")
        print(f"   ✅ Válidos: {characteristics.quality_metrics['valid_videos']}")
        print(f"   ❌ Inválidos: {characteristics.quality_metrics['invalid_videos']}")
        print(f"   📈 Taxa de validade: {characteristics.quality_metrics['validity_rate']:.1%}")
        print(f"   ⏱️ Duração total: {format_seconds(characteristics.duration_stats['total'])}")
        print(f"   📏 Duração média: {format_seconds(characteristics.duration_stats['average'])}")
        print(f"   💾 Tamanho total: {human_size(characteristics.size_stats['total'])}")
        print(f"   📐 Resoluções: {', '.join(characteristics.resolutions.keys())}")
        
        if video_collection.test_mode:
            print(f"   ⚠️ Modo teste ativo (limite: {video_collection.test_limit})")
    
    def _save_utilities_status(self, video_collection: VideoCollection, characteristics: VideoCharacteristics, ffmpeg_ok: bool) -> None:
        """Salva status dos utilitários e vídeos."""
        status = self.load_status()
        status.update({
            "utilities_configured": True,
            "ffmpeg_available": ffmpeg_ok,
            "video_files_count": len(video_collection.videos),
            "total_video_files": video_collection.total_count,
            "test_mode": video_collection.test_mode,
            "test_limit": video_collection.test_limit,
            "video_files": [
                {
                    "name": v.name,
                    "path": v.path,
                    "status": v.status.value,
                    "error": v.error_message
                } for v in video_collection.videos
            ],
            "video_characteristics": {
                "resolutions": characteristics.resolutions,
                "duration_stats": characteristics.duration_stats,
                "size_stats": characteristics.size_stats,
                "codec_info": characteristics.codec_info,
                "quality_metrics": characteristics.quality_metrics
            }
        })
        self.save_status(status)
    
    def execute(self) -> bool:
        """Executa a etapa 3."""
        print("🔧 Configurando utilitários e detectando vídeos...")
        print()
        
        # Carrega status
        status = self.load_status()
        
        # Verifica dependências
        environment_status = status.get("environment", {})
        if not environment_status.get("environment_checked", False):
            self.print_error("Execute primeiro a etapa 0 (Verificação do Ambiente)")
            return False
        
        # Configura utilitários
        if not self._configure_utilities():
            return False
        
        print()
        
        # Obtém diretórios
        sources_dir = Path(status.get("SOURCES_DIR", "workspace/sources"))
        
        # Detecta vídeos
        video_collection = self._detect_videos(sources_dir)
        print()
        
        # Analisa características
        characteristics = self._analyze_video_characteristics(video_collection)
        
        # Mostra análise
        if video_collection.videos:
            self._print_video_analysis(video_collection, characteristics)
            print()
        
        # Salva status
        self._save_utilities_status(video_collection, characteristics, True)
        
        # Mostra espaço em disco
        log_space("(após detecção de vídeos)")
        
        self.print_success("Utilitários configurados e vídeos detectados")
        return True
