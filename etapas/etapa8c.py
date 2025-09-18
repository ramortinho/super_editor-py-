#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
📍 Etapa 8C - Lower Third com Pin
=================================

Extrai GPS, reverte para endereço (Nominatim), aplica lower third estilo referência.
Cores: Azul do canal (#4285F4). Subtítulo em branco dentro do "pill".
"""

import os
import json
import time
import subprocess
import requests
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
from PIL import Image, ImageDraw, ImageFont

from core.base import BaseEtapa
from utils.general import run_cmd, safe_remove

@dataclass
class LowerThirdConfig:
    """Configurações para lower third."""
    test_limit: int = 10
    overlay_duration: float = 3.0
    overlay_start: float = 1.0
    overlay_fade_in: float = 0.5
    overlay_fade_out: float = 0.8
    accent_rgba: Tuple[int, int, int, int] = (66, 133, 244, 255)  # #4285F4
    subtitle_text_rgba: Tuple[int, int, int, int] = (255, 255, 255, 255)  # branco

class LowerThirdStatus(Enum):
    """Status do lower third."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class LowerThirdResult:
    """Resultado do lower third."""
    status: LowerThirdStatus
    processed_files: int
    output_files: List[str]
    processing_time: float
    error_message: str = ""

class LowerThirdProcessor:
    """Processador de lower third com pin."""
    
    def __init__(self, workspace_root: Path, config: LowerThirdConfig = None):
        self.workspace_root = workspace_root
        self.sources_dir = workspace_root / "sources"
        self.outputs_dir = workspace_root / "outputs"
        self.config = config or LowerThirdConfig()
        self.logs_dir = Path("logs")
        self.logs_dir.mkdir(exist_ok=True)
        
        # Cria diretório de saída
        self.output_dir = self.outputs_dir / "videos_with_location"
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def process_videos_with_location(self) -> LowerThirdResult:
        """Processa vídeos adicionando lower third com localização."""
        start_time = time.time()
        
        try:
            print("📍 Iniciando processamento de lower third...")
            
            # 1. Lista arquivos de vídeo
            video_files = self._get_video_files()
            if not video_files:
                return LowerThirdResult(
                    status=LowerThirdStatus.FAILED,
                    processed_files=0,
                    output_files=[],
                    processing_time=0.0,
                    error_message="Nenhum arquivo de vídeo encontrado"
                )
            
            # 2. Limita para teste
            if len(video_files) > self.config.test_limit:
                video_files = video_files[:self.config.test_limit]
                print(f"🔬 Modo teste: limitando a {self.config.test_limit} arquivos")
            
            print(f"📁 Diretório: {self.sources_dir}")
            print(f"🎬 Arquivos encontrados: {len(video_files)}")
            
            # 3. Encontra arquivo com GPS para teste
            test_file = self._find_file_with_gps(video_files)
            if not test_file:
                return LowerThirdResult(
                    status=LowerThirdStatus.FAILED,
                    processed_files=0,
                    output_files=[],
                    processing_time=0.0,
                    error_message="Nenhum arquivo com dados de GPS encontrado"
                )
            
            # 4. Processa o arquivo de teste
            output_files = []
            success = self._process_video_with_location(test_file)
            
            if success:
                output_path = self.output_dir / f"{test_file.stem}_with_location.mp4"
                output_files.append(str(output_path))
            
            processing_time = time.time() - start_time
            
            if success:
                return LowerThirdResult(
                    status=LowerThirdStatus.COMPLETED,
                    processed_files=1,
                    output_files=output_files,
                    processing_time=processing_time
                )
            else:
                return LowerThirdResult(
                    status=LowerThirdStatus.FAILED,
                    processed_files=0,
                    output_files=[],
                    processing_time=processing_time,
                    error_message="Falha no processamento do vídeo"
                )
                
        except Exception as e:
            processing_time = time.time() - start_time
            return LowerThirdResult(
                status=LowerThirdStatus.FAILED,
                processed_files=0,
                output_files=[],
                processing_time=processing_time,
                error_message=str(e)
            )
    
    def _get_video_files(self) -> List[Path]:
        """Lista arquivos de vídeo no diretório sources."""
        if not self.sources_dir.exists():
            return []
        
        video_extensions = {'.mp4', '.mov', '.avi', '.mkv', '.m4v', '.3gp', '.webm'}
        video_files = []
        
        for ext in video_extensions:
            files_lower = list(self.sources_dir.glob(f"*{ext}"))
            files_upper = list(self.sources_dir.glob(f"*{ext.upper()}"))
            video_files.extend(files_lower)
            video_files.extend(files_upper)
        
        # Remove duplicatas
        return list(set(video_files))
    
    def _find_file_with_gps(self, video_files: List[Path]) -> Optional[Path]:
        """Encontra um arquivo com dados de GPS."""
        for video_file in video_files:
            print(f"🔍 Checando GPS: {video_file.name}")
            
            metadata, error = self._run_ffprobe_gps(video_file)
            if metadata:
                gps_data = self._extract_gps_data(metadata)
                if gps_data and ('location' in gps_data or ('latitude' in gps_data and 'longitude' in gps_data)):
                    print(f"✅ GPS encontrado em {video_file.name}")
                    return video_file
                else:
                    print("  ↪️ Sem GPS")
            else:
                print(f"  ⚠️ {error or 'Erro ffprobe'}")
        
        return None
    
    def _process_video_with_location(self, video_path: Path) -> bool:
        """Processa um vídeo adicionando lower third com localização."""
        start_time = time.time()
        output_path = self.output_dir / f"{video_path.stem}_with_location.mp4"
        
        print(f"\n🎬 Processando: {video_path.stem}")
        print(f"📁 Entrada: {video_path}")
        print(f"📤 Saída: {output_path}")
        
        # 1. Obtém localização
        location = self._get_video_location(video_path)
        if not location:
            print("❌ Não foi possível obter localização")
            return False
        
        # 2. Cria overlay
        success = self._create_location_overlay_artistic(video_path, location, output_path)
        
        processing_time = time.time() - start_time
        print(f"⏱️ Tempo total: {processing_time:.2f}s")
        
        if success:
            print(f"✅ Vídeo processado: {output_path}")
            return True
        else:
            print("❌ Falha no processamento")
            return False
    
    def _get_video_location(self, video_path: Path) -> Optional[str]:
        """Obtém localização de um vídeo."""
        print(f"🔍 Extraindo localização de: {video_path.name}")
        
        metadata, error = self._run_ffprobe_gps(video_path)
        if error:
            print(f"❌ {error}")
            return None
        
        gps_data = self._extract_gps_data(metadata)
        if not gps_data:
            print("❌ Nenhum dado de GPS encontrado")
            return None
        
        lat = lon = None
        
        # Tenta obter coordenadas
        if 'latitude' in gps_data and 'longitude' in gps_data:
            try:
                lat, lon = float(gps_data['latitude']), float(gps_data['longitude'])
            except:
                pass
        elif 'location' in gps_data:
            lat, lon = self._parse_gopro_location(gps_data['location'])
        
        if lat is None or lon is None:
            print("❌ Coordenadas GPS não encontradas")
            return None
        
        print(f"🌍 Coordenadas: {lat:.4f}, {lon:.4f}")
        
        # Geocodificação reversa
        address = self._reverse_geocode(lat, lon)
        print(f"🏠 Endereço: {address}")
        
        return address
    
    def _run_ffprobe_gps(self, file_path: Path) -> Tuple[Optional[Dict], Optional[str]]:
        """Executa ffprobe para extrair dados de GPS."""
        try:
            cmd = [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", "-show_streams", str(file_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if result.returncode != 0:
                return None, f"Erro ffprobe: {result.stderr}"
            
            return json.loads(result.stdout), None
            
        except subprocess.TimeoutExpired:
            return None, "Timeout na execução do ffprobe"
        except json.JSONDecodeError:
            return None, "Erro ao decodificar JSON do ffprobe"
        except Exception as e:
            return None, f"Erro inesperado: {str(e)}"
    
    def _extract_gps_data(self, metadata: Dict) -> Dict:
        """Extrai dados de GPS dos metadados do ffprobe."""
        gps_data = {}
        
        if 'format' in metadata and 'tags' in metadata['format']:
            tags = metadata['format']['tags']
            gps_fields = {
                'location': ['location', 'com.apple.quicktime.location.ISO6709', 'GPS'],
                'latitude': ['latitude', 'com.apple.quicktime.location.latitude', 'GPS:Latitude'],
                'longitude': ['longitude', 'com.apple.quicktime.location.longitude', 'GPS:Longitude'],
                'timestamp': ['creation_time', 'com.apple.quicktime.creationdate', 'GPS:TimeStamp']
            }
            
            for field, possible_keys in gps_fields.items():
                for key in possible_keys:
                    if key in tags:
                        gps_data[field] = tags[key]
                        break
        
        if 'streams' in metadata:
            for stream in metadata['streams']:
                if stream.get('codec_type') == 'video' and 'tags' in stream:
                    tags = stream['tags']
                    gps_fields = {
                        'location': ['location', 'com.apple.quicktime.location.ISO6709', 'GPS'],
                        'latitude': ['latitude', 'com.apple.quicktime.location.latitude', 'GPS:Latitude'],
                        'longitude': ['longitude', 'com.apple.quicktime.location.longitude', 'GPS:Longitude'],
                        'timestamp': ['creation_time', 'com.apple.quicktime.creationdate', 'GPS:TimeStamp']
                    }
                    for field, possible_keys in gps_fields.items():
                        if field not in gps_data:
                            for key in possible_keys:
                                if key in tags:
                                    gps_data[field] = tags[key]
                                    break
        
        return gps_data
    
    def _parse_gopro_location(self, location_str: str) -> Tuple[Optional[float], Optional[float]]:
        """Converte string de localização GoPro para coordenadas."""
        try:
            if not location_str or '/' not in location_str:
                return None, None
            
            coords = location_str.rstrip('/')
            import re
            match = re.match(r'^(-?\d+\.\d+)(-?\d+\.\d+)$', coords)
            
            if match:
                lat = float(match.group(1))
                lon = float(match.group(2))
                return lat, lon
        except:
            pass
        
        return None, None
    
    def _reverse_geocode(self, lat: float, lon: float) -> str:
        """Converte coordenadas GPS em endereço legível usando Nominatim."""
        try:
            url = "https://nominatim.openstreetmap.org/reverse"
            params = {
                'lat': lat,
                'lon': lon,
                'format': 'json',
                'addressdetails': 1,
                'accept-language': 'pt-BR,pt,en'
            }
            
            headers = {
                'User-Agent': 'SuperEditor/1.0 (Video GPS Analysis)'
            }
            
            response = requests.get(url, params=params, headers=headers, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                return self._format_address(data.get('address', {}))
            else:
                return f"Erro na API: {response.status_code}"
                
        except requests.exceptions.Timeout:
            return "Timeout na consulta"
        except requests.exceptions.RequestException as e:
            return f"Erro de rede: {str(e)}"
        except Exception as e:
            return f"Erro: {str(e)}"
    
    def _format_address(self, address_data: Dict) -> str:
        """Formata dados de endereço em formato legível."""
        try:
            parts = []
            
            for key in ['suburb', 'neighbourhood', 'quarter']:
                if key in address_data:
                    parts.append(address_data[key])
                    break
            
            for key in ['city', 'town', 'village']:
                if key in address_data:
                    parts.append(address_data[key])
                    break
            
            for key in ['state', 'region']:
                if key in address_data:
                    parts.append(address_data[key])
                    break
            
            if 'country' in address_data:
                parts.append(address_data['country'])
            
            if parts:
                return ', '.join(parts)
            
            display = address_data.get('display_name', '')
            return display.split(',')[0].strip() if display else "Endereço não encontrado"
            
        except Exception as e:
            return f"Erro ao formatar endereço: {str(e)}"
    
    def _get_video_dimensions(self, video_path: Path) -> Tuple[int, int]:
        """Obtém dimensões do vídeo."""
        try:
            metadata, _ = self._run_ffprobe_gps(video_path)
            if metadata and 'streams' in metadata:
                for stream in metadata['streams']:
                    if stream.get('codec_type') == 'video':
                        width = int(stream.get('width', 1920))
                        height = int(stream.get('height', 1080))
                        return width, height
        except:
            pass
        
        return 1920, 1080
    
    def _get_video_bitrate(self, video_path: Path) -> int:
        """Obtém bitrate do vídeo."""
        try:
            metadata, _ = self._run_ffprobe_gps(video_path)
            if metadata and 'format' in metadata:
                return int(metadata['format'].get('bit_rate', 0)) or 0
        except:
            pass
        
        return 0
    
    def _create_reference_lower_third_png(self, location_text: str, output_path: Path, width: int, height: int) -> bool:
        """Cria PNG do lower third com pin."""
        try:
            img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            
            WHITE = (255, 255, 255, 255)
            ACCENT = self.config.accent_rgba
            TXT_SUB = self.config.subtitle_text_rgba
            
            cx = width // 2
            baseline_y = int(height * 0.82)
            
            # Fontes
            title_font = self._pick_font([
                "C:/Windows/Fonts/arialbd.ttf",
                "C:/Windows/Fonts/segoeuib.ttf",
                "C:/Windows/Fonts/calibrib.ttf"
            ], int(height * 0.055))
            
            subtitle_font = self._pick_font([
                "C:/Windows/Fonts/segoeui.ttf",
                "C:/Windows/Fonts/calibri.ttf",
                "C:/Windows/Fonts/arial.ttf"
            ], int(height * 0.035))
            
            title, subtitle = self._split_location_for_title_subtitle(location_text)
            
            # PIN
            pin_h = int(height * 0.07)
            pin_r = int(pin_h * 0.38)
            pin_cy = baseline_y - int(height * 0.13)
            pin_cx = cx
            
            # Círculo externo
            draw.ellipse([pin_cx-pin_r, pin_cy-pin_r, pin_cx+pin_r, pin_cy+pin_r], fill=WHITE)
            
            # Círculo interno (transparente)
            inner_r = int(pin_r * 0.45)
            draw.ellipse([pin_cx-inner_r, pin_cy-inner_r, pin_cx+inner_r, pin_cy+inner_r], fill=(0, 0, 0, 0))
            
            # Triângulo
            tri_h = int(pin_h * 0.55)
            tri_w = int(pin_r * 1.1)
            draw.polygon([
                (pin_cx, pin_cy+pin_r+tri_h),
                (pin_cx-tri_w, pin_cy),
                (pin_cx+tri_w, pin_cy)
            ], fill=WHITE)
            
            # Linhas de destaque (azuis)
            line_y = pin_cy + pin_r + int(tri_h * 0.35)
            long_w = int(width * 0.08)
            short_w = int(width * 0.05)
            h_line = max(6, int(height * 0.003))
            
            draw.rectangle([cx-long_w//2, line_y, cx+long_w//2, line_y+h_line], fill=ACCENT)
            line_y2 = line_y + int(h_line * 2.5)
            draw.rectangle([cx-short_w//2, line_y2, cx+short_w//2, line_y2+h_line], fill=ACCENT)
            
            # Título
            try:
                draw.text((cx, baseline_y - int(height*0.03)), title, font=title_font, fill=WHITE, anchor="mm")
            except TypeError:
                tw, th = draw.textsize(title, font=title_font)
                draw.text((cx - tw//2, baseline_y - int(height*0.03) - th//2), title, font=title_font, fill=WHITE)
            
            # Pill com subtítulo
            if subtitle:
                pad_x = int(width * 0.015)
                pad_y = int(height * 0.008)
                
                try:
                    sw = int(subtitle_font.getlength(subtitle))
                    sh = subtitle_font.getbbox(subtitle)[3] - subtitle_font.getbbox(subtitle)[1]
                except Exception:
                    sw, sh = draw.textsize(subtitle, font=subtitle_font)
                
                pill_w = sw + pad_x*2
                pill_h = sh + pad_y*2
                pill_r = pill_h // 2
                
                x1 = cx - pill_w//2
                y1 = baseline_y + int(height * 0.025)
                x2 = x1 + pill_w
                y2 = y1 + pill_h
                
                draw.rounded_rectangle([x1, y1, x2, y2], radius=pill_r, fill=ACCENT)
                
                try:
                    draw.text((cx, y1 + pill_h//2), subtitle, font=subtitle_font, fill=TXT_SUB, anchor="mm")
                except TypeError:
                    sww, shh = draw.textsize(subtitle, font=subtitle_font)
                    draw.text((cx - sww//2, y1 + (pill_h - shh)//2), subtitle, font=subtitle_font, fill=TXT_SUB)
            
            img.save(output_path, "PNG")
            return True
            
        except Exception as e:
            print(f"❌ Erro no PNG (ref style): {e}")
            return False
    
    def _pick_font(self, paths: List[str], size: int) -> ImageFont.ImageFont:
        """Seleciona fonte disponível."""
        for path in paths:
            try:
                return ImageFont.truetype(path, size=size)
            except:
                continue
        return ImageFont.load_default()
    
    def _split_location_for_title_subtitle(self, location_text: str) -> Tuple[str, str]:
        """Divide texto de localização em título e subtítulo."""
        parts = [p.strip() for p in location_text.split(",") if p.strip()]
        if len(parts) >= 2:
            return parts[0].upper(), ", ".join(parts[1:])
        return location_text.upper(), ""
    
    def _create_location_overlay_artistic(self, video_path: Path, location_text: str, output_path: Path) -> bool:
        """Aplica overlay com fade por alpha."""
        try:
            vw, vh = self._get_video_dimensions(video_path)
            png_path = output_path.parent / f"lowerthird_{hash((location_text, vw, vh))}.png"
            
            if not self._create_reference_lower_third_png(location_text, png_path, vw, vh):
                return False
            
            st = self.config.overlay_start
            ed = self.config.overlay_start + self.config.overlay_duration
            fad_in = self.config.overlay_fade_in
            fad_out = self.config.overlay_fade_out
            
            bitrate = self._get_video_bitrate(video_path)
            encode_args = ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]
            
            if bitrate > 0:
                encode_args = [
                    "-c:v", "libx264", "-preset", "fast",
                    "-b:v", f"{bitrate}", "-maxrate", f"{bitrate}",
                    "-bufsize", f"{bitrate*2}"
                ]
            
            # Comando FFmpeg
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-loop", "1", "-i", str(png_path),
                "-filter_complex",
                f"[1:v]format=rgba,fade=t=in:st={st}:d={fad_in}:alpha=1,"
                f"fade=t=out:st={ed - fad_out}:d={fad_out}:alpha=1[ov];"
                f"[0:v][ov]overlay=0:0:enable='between(t,{st},{ed})'",
                *encode_args,
                "-c:a", "copy",
                "-shortest",
                "-movflags", "+faststart",
                str(output_path)
            ]
            
            print("🎨 FFmpeg:", " ".join(cmd))
            
            # Salva log
            log_path = self.logs_dir / f"8c_lowerthird_{int(time.time())}.log"
            code, out, err = run_cmd(cmd, timeout=900)
            
            try:
                with open(log_path, 'w', encoding='utf-8') as f:
                    f.write(f"Comando: {' '.join(cmd)}\n\n")
                    f.write(f"Exit code: {code}\n")
                    f.write(f"STDOUT: {out}\n")
                    f.write(f"STDERR: {err}\n")
            except Exception:
                pass
            
            # Limpa PNG temporário
            try:
                if png_path.exists():
                    png_path.unlink()
            except:
                pass
            
            if code == 0:
                print("✅ Lower third aplicado (azul)!")
                print(f"📝 Log: {log_path}")
                return True
            else:
                print(f"❌ Erro FFmpeg: {err[:200] if err else 'Erro desconhecido'}")
                return False
                
        except Exception as e:
            print(f"❌ Erro overlay artístico: {e}")
            return False

class Etapa8C(BaseEtapa):
    """Etapa 8C: Lower Third com Pin."""
    
    def __init__(self):
        super().__init__(
            etapa_id=8.2,
            nome="Lower Third com Pin",
            descricao="Aplica lower third com pin de localização nos vídeos"
        )
        self.config = LowerThirdConfig()
    
    def execute(self) -> bool:
        """Executa a etapa 8C."""
        print("📍 Aplicando lower third com pin...")
        print()
        
        # Verifica dependências
        if not self._check_dependencies():
            return False
        
        # Obtém configurações
        status = self.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        
        # Cria processador
        processor = LowerThirdProcessor(workspace_root, self.config)
        
        # Processa vídeos
        result = processor.process_videos_with_location()
        
        # Salva status
        self._save_lower_third_status(status, result)
        
        if result.status == LowerThirdStatus.COMPLETED:
            self.print_success(f"Lower third aplicado: {result.processed_files} arquivo(s) processado(s)")
            self.print_success(f"Arquivos de saída: {len(result.output_files)}")
            self.print_success(f"Tempo de processamento: {result.processing_time:.1f}s")
            return True
        else:
            self.print_error(f"Falha no lower third: {result.error_message}")
            return False
    
    def _check_dependencies(self) -> bool:
        """Verifica dependências."""
        status = self.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        sources_dir = workspace_root / "sources"
        
        if not sources_dir.exists():
            self.print_error("Diretório sources não encontrado. Execute primeiro a etapa 0.")
            return False
        
        # Verifica se há arquivos de vídeo
        video_extensions = {'.mp4', '.mov', '.avi', '.mkv', '.m4v', '.3gp', '.webm'}
        video_files = []
        
        for ext in video_extensions:
            video_files.extend(list(sources_dir.glob(f"*{ext}")))
            video_files.extend(list(sources_dir.glob(f"*{ext.upper()}")))
        
        if not video_files:
            self.print_error("Nenhum arquivo de vídeo encontrado em sources/")
            return False
        
        print(f"✅ {len(video_files)} arquivos de vídeo encontrados")
        return True
    
    def _save_lower_third_status(self, status: Dict, result: LowerThirdResult) -> None:
        """Salva status do lower third."""
        lower_third_status = {
            "lower_third_available": result.status == LowerThirdStatus.COMPLETED,
            "lower_third_implemented": True,
            "lower_third_result": {
                "processed_files": result.processed_files,
                "output_files": result.output_files,
                "processing_time": result.processing_time,
                "status": result.status.value,
                "error": result.error_message
            }
        }
        
        status["lower_third"] = lower_third_status
        self.save_status(status)
