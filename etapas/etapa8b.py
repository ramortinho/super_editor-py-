#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🗺️ Etapa 8B - Extração de Dados de GPS/Localização
=================================================

Analisa arquivos de vídeo para extrair metadados de GPS.
Verifica se os arquivos têm dados de localização (latitude, longitude, altitude).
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

from core.base import BaseEtapa
from utils.general import run_cmd, safe_remove

@dataclass
class GPSConfig:
    """Configurações para extração de GPS."""
    test_limit: int = 10
    timeout_seconds: int = 30
    geocoding_timeout: int = 10

class GPSStatus(Enum):
    """Status da extração de GPS."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class GPSResult:
    """Resultado da extração de GPS."""
    status: GPSStatus
    total_files: int
    files_with_gps: int
    gps_data: Dict[str, Dict]
    processing_time: float
    error_message: str = ""

class GPSExtractor:
    """Extrator de dados de GPS de vídeos."""
    
    def __init__(self, workspace_root: Path, config: GPSConfig = None):
        self.workspace_root = workspace_root
        self.sources_dir = workspace_root / "sources"
        self.config = config or GPSConfig()
        self.logs_dir = Path("logs")
        self.logs_dir.mkdir(exist_ok=True)
    
    def extract_gps_data(self) -> GPSResult:
        """Extrai dados de GPS de todos os vídeos."""
        start_time = time.time()
        
        try:
            print("🗺️ Iniciando extração de dados de GPS...")
            
            # 1. Lista arquivos de vídeo
            video_files = self._get_video_files()
            if not video_files:
                return GPSResult(
                    status=GPSStatus.FAILED,
                    total_files=0,
                    files_with_gps=0,
                    gps_data={},
                    processing_time=0.0,
                    error_message="Nenhum arquivo de vídeo encontrado"
                )
            
            # 2. Limita para teste
            if len(video_files) > self.config.test_limit:
                video_files = video_files[:self.config.test_limit]
                print(f"🔬 Modo teste: limitando a {self.config.test_limit} arquivos")
            
            print(f"📁 Diretório: {self.sources_dir}")
            print(f"🎬 Arquivos encontrados: {len(video_files)}")
            
            # 3. Analisa cada arquivo
            gps_data = {}
            files_with_gps = 0
            
            for i, video_file in enumerate(video_files, 1):
                print(f"\n📊 Progresso: {i}/{len(video_files)}")
                
                file_gps = self._analyze_video_gps(video_file)
                if file_gps:
                    gps_data[str(video_file)] = file_gps
                    files_with_gps += 1
            
            processing_time = time.time() - start_time
            
            # 4. Resumo final
            print(f"\n📈 RESUMO FINAL:")
            print(f"🎬 Total de arquivos analisados: {len(video_files)}")
            print(f"✅ Arquivos com dados de GPS: {files_with_gps}")
            print(f"❌ Arquivos sem dados de GPS: {len(video_files) - files_with_gps}")
            
            if files_with_gps > 0:
                success_rate = (files_with_gps / len(video_files)) * 100
                print(f"🎯 Taxa de sucesso: {success_rate:.1f}%")
                print("✅ Dados de GPS disponíveis para análise!")
                
                return GPSResult(
                    status=GPSStatus.COMPLETED,
                    total_files=len(video_files),
                    files_with_gps=files_with_gps,
                    gps_data=gps_data,
                    processing_time=processing_time
                )
            else:
                print("❌ Nenhum arquivo contém dados de GPS")
                print("💡 Dica: Verifique se os vídeos foram gravados com GPS ativado")
                
                return GPSResult(
                    status=GPSStatus.COMPLETED,
                    total_files=len(video_files),
                    files_with_gps=0,
                    gps_data={},
                    processing_time=processing_time,
                    error_message="Nenhum arquivo contém dados de GPS"
                )
                
        except Exception as e:
            processing_time = time.time() - start_time
            return GPSResult(
                status=GPSStatus.FAILED,
                total_files=0,
                files_with_gps=0,
                gps_data={},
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
    
    def _analyze_video_gps(self, video_path: Path) -> Optional[Dict]:
        """Analisa um arquivo de vídeo e extrai dados de GPS."""
        print(f"🔍 Analisando: {video_path.name}")
        
        # Executa ffprobe
        metadata, error = self._run_ffprobe_gps(video_path)
        if error:
            print(f"❌ Erro: {error}")
            return None
        
        # Extrai dados de GPS
        gps_data = self._extract_gps_data(metadata)
        if not gps_data:
            print("❌ Nenhum dado de GPS encontrado")
            return None
        
        print("✅ Dados de GPS encontrados:")
        
        # Exibe dados de localização
        if 'location' in gps_data:
            print(f"📍 Localização: {gps_data['location']}")
        
        # Exibe coordenadas
        if 'latitude' in gps_data and 'longitude' in gps_data:
            coords = self._format_gps_coordinates(gps_data['latitude'], gps_data['longitude'])
            print(f"🌍 Coordenadas: {coords}")
            print(f"   Latitude: {gps_data['latitude']}")
            print(f"   Longitude: {gps_data['longitude']}")
            
            # Geocodificação reversa para obter endereço
            try:
                lat = float(gps_data['latitude'])
                lon = float(gps_data['longitude'])
                address = self._reverse_geocode(lat, lon)
                print(f"🏠 Endereço: {address}")
                gps_data['address'] = address
            except Exception as e:
                print(f"❌ Erro ao obter endereço: {str(e)}")
        
        # Tenta geocodificar usando o campo 'location' do GoPro
        elif 'location' in gps_data:
            lat, lon = self._parse_gopro_location(gps_data['location'])
            if lat is not None and lon is not None:
                coords = self._format_gps_coordinates(str(lat), str(lon))
                print(f"🌍 Coordenadas (GoPro): {coords}")
                print(f"   Latitude: {lat}")
                print(f"   Longitude: {lon}")
                
                gps_data['latitude'] = str(lat)
                gps_data['longitude'] = str(lon)
                
                # Geocodificação reversa para obter endereço
                try:
                    address = self._reverse_geocode(lat, lon)
                    print(f"🏠 Endereço: {address}")
                    gps_data['address'] = address
                except Exception as e:
                    print(f"❌ Erro ao obter endereço: {str(e)}")
            else:
                print(f"📍 Localização (formato não reconhecido): {gps_data['location']}")
        
        # Exibe outros dados
        for key in ['altitude', 'speed', 'direction', 'timestamp']:
            if key in gps_data:
                print(f"📊 {key.title()}: {gps_data[key]}")
        
        return gps_data
    
    def _run_ffprobe_gps(self, file_path: Path) -> Tuple[Optional[Dict], Optional[str]]:
        """Executa ffprobe para extrair dados de GPS."""
        try:
            cmd = [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", "-show_streams", str(file_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.config.timeout_seconds)
            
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
        
        # Verifica metadados do formato
        if 'format' in metadata and 'tags' in metadata['format']:
            tags = metadata['format']['tags']
            
            gps_fields = {
                'location': ['location', 'com.apple.quicktime.location.ISO6709', 'GPS'],
                'latitude': ['latitude', 'com.apple.quicktime.location.latitude', 'GPS:Latitude'],
                'longitude': ['longitude', 'com.apple.quicktime.location.longitude', 'GPS:Longitude'],
                'altitude': ['altitude', 'com.apple.quicktime.location.altitude', 'GPS:Altitude'],
                'speed': ['speed', 'com.apple.quicktime.location.speed', 'GPS:Speed'],
                'direction': ['direction', 'com.apple.quicktime.location.direction', 'GPS:Direction'],
                'timestamp': ['creation_time', 'com.apple.quicktime.creationdate', 'GPS:TimeStamp']
            }
            
            for field, possible_keys in gps_fields.items():
                for key in possible_keys:
                    if key in tags:
                        gps_data[field] = tags[key]
                        break
        
        # Verifica streams de vídeo para metadados adicionais
        if 'streams' in metadata:
            for stream in metadata['streams']:
                if stream.get('codec_type') == 'video' and 'tags' in stream:
                    tags = stream['tags']
                    gps_fields = {
                        'location': ['location', 'com.apple.quicktime.location.ISO6709', 'GPS'],
                        'latitude': ['latitude', 'com.apple.quicktime.location.latitude', 'GPS:Latitude'],
                        'longitude': ['longitude', 'com.apple.quicktime.location.longitude', 'GPS:Longitude'],
                        'altitude': ['altitude', 'com.apple.quicktime.location.altitude', 'GPS:Altitude'],
                        'speed': ['speed', 'com.apple.quicktime.location.speed', 'GPS:Speed'],
                        'direction': ['direction', 'com.apple.quicktime.location.direction', 'GPS:Direction'],
                        'timestamp': ['creation_time', 'com.apple.quicktime.creationdate', 'GPS:TimeStamp']
                    }
                    for field, possible_keys in gps_fields.items():
                        if field not in gps_data:  # Só adiciona se não foi encontrado no formato
                            for key in possible_keys:
                                if key in tags:
                                    gps_data[field] = tags[key]
                                    break
        
        return gps_data
    
    def _format_gps_coordinates(self, lat_str: str, lon_str: str) -> str:
        """Formata coordenadas GPS em formato legível."""
        try:
            if lat_str and lon_str:
                lat = float(lat_str)
                lon = float(lon_str)
                
                # Determina direção
                lat_dir = "N" if lat >= 0 else "S"
                lon_dir = "E" if lon >= 0 else "W"
                
                # Converte para graus, minutos, segundos
                lat_abs = abs(lat)
                lat_deg = int(lat_abs)
                lat_min = int((lat_abs - lat_deg) * 60)
                lat_sec = ((lat_abs - lat_deg) * 60 - lat_min) * 60
                
                lon_abs = abs(lon)
                lon_deg = int(lon_abs)
                lon_min = int((lon_abs - lon_deg) * 60)
                lon_sec = ((lon_abs - lon_deg) * 60 - lon_min) * 60
                
                return f"{lat_deg}°{lat_min}'{lat_sec:.2f}\"{lat_dir}, {lon_deg}°{lon_min}'{lon_sec:.2f}\"{lon_dir}"
        except:
            pass
        
        return f"{lat_str}, {lon_str}"
    
    def _parse_gopro_location(self, location_str: str) -> Tuple[Optional[float], Optional[float]]:
        """Converte string de localização GoPro para coordenadas."""
        try:
            if not location_str or '/' not in location_str:
                return None, None
            
            # Formato GoPro: -22.7177-045.5712/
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
            
            response = requests.get(url, params=params, headers=headers, timeout=self.config.geocoding_timeout)
            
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
            components = []
            
            # Bairro/Neighborhood
            for key in ['suburb', 'neighbourhood', 'quarter']:
                if key in address_data:
                    components.append(address_data[key])
                    break
            
            # Cidade
            for key in ['city', 'town', 'village']:
                if key in address_data:
                    components.append(address_data[key])
                    break
            
            # Estado/Região
            for key in ['state', 'region']:
                if key in address_data:
                    components.append(address_data[key])
                    break
            
            # País
            if 'country' in address_data:
                components.append(address_data['country'])
            
            # Se não encontrou componentes específicos, usa display_name
            if not components:
                display_name = address_data.get('display_name', '')
                if display_name:
                    parts = display_name.split(',')
                    return parts[0].strip()
            
            if components:
                return ', '.join(components)
            else:
                return "Endereço não encontrado"
                
        except Exception as e:
            return f"Erro ao formatar endereço: {str(e)}"

class Etapa8B(BaseEtapa):
    """Etapa 8B: Extração de Dados de GPS/Localização."""
    
    def __init__(self):
        super().__init__(
            etapa_id=8.1,
            nome="Extração de Dados de GPS",
            descricao="Analisa vídeos para extrair metadados de GPS e localização"
        )
        self.config = GPSConfig()
    
    def execute(self) -> bool:
        """Executa a etapa 8B."""
        print("🗺️ Extraindo dados de GPS dos vídeos...")
        print()
        
        # Verifica dependências
        if not self._check_dependencies():
            return False
        
        # Obtém configurações
        status = self.load_status()
        workspace_root = Path(status.get("WORKSPACE_ROOT", "workspace"))
        
        # Cria extrator
        extractor = GPSExtractor(workspace_root, self.config)
        
        # Extrai dados de GPS
        result = extractor.extract_gps_data()
        
        # Salva status
        self._save_gps_status(status, result)
        
        if result.status == GPSStatus.COMPLETED:
            if result.files_with_gps > 0:
                self.print_success(f"Extração de GPS concluída: {result.files_with_gps}/{result.total_files} arquivos com GPS")
                self.print_success(f"Taxa de sucesso: {(result.files_with_gps/result.total_files)*100:.1f}%")
                self.print_success(f"Tempo de processamento: {result.processing_time:.1f}s")
                return True
            else:
                self.print_warning("Nenhum arquivo contém dados de GPS")
                self.print_info("Verifique se os vídeos foram gravados com GPS ativado")
                return True
        else:
            self.print_error(f"Falha na extração de GPS: {result.error_message}")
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
    
    def _save_gps_status(self, status: Dict, result: GPSResult) -> None:
        """Salva status da extração de GPS."""
        gps_status = {
            "gps_extraction_available": result.status == GPSStatus.COMPLETED,
            "gps_extraction_implemented": True,
            "gps_extraction_result": {
                "total_files": result.total_files,
                "files_with_gps": result.files_with_gps,
                "success_rate": (result.files_with_gps / result.total_files * 100) if result.total_files > 0 else 0,
                "processing_time": result.processing_time,
                "gps_data": result.gps_data,
                "status": result.status.value,
                "error": result.error_message
            }
        }
        
        status["gps_extraction"] = gps_status
        self.save_status(status)
