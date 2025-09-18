# 🗺️ Bloco 8.B — Extração de Dados de GPS/Localização dos Vídeos — WINDOWS
# - Analisa arquivos de vídeo para extrair metadados de GPS
# - Verifica se os arquivos têm dados de localização (latitude, longitude, altitude)
# - Exibe informações de GPS em formato legível
# - Testa com diferentes formatos de vídeo (GoPro, smartphones, etc.)
# 
# DEPENDÊNCIAS: FFmpeg com suporte a metadados GPS
# Execute este bloco para verificar se os sources têm dados de localização

import os, time, json
from pathlib import Path
import subprocess
import requests

# Respeita diretórios globais definidos antes - WINDOWS
SOURCES_DIR = Path(globals().get("SOURCES_DIR", Path.cwd() / "workspace" / "sources"))
OUTPUTS_DIR = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

def _human(n):
    for u in ("B","KB","MB","GB","TB"):
        if n < 1024: return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} PB"

def _get_file_size(file_path):
    """Retorna o tamanho do arquivo em formato legível"""
    try:
        size = os.path.getsize(file_path)
        return _human(size)
    except:
        return "N/A"

def _run_ffprobe_gps(file_path):
    """Executa ffprobe para extrair dados de GPS de um arquivo de vídeo"""
    try:
        # Comando para extrair metadados de GPS
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(file_path)
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        
        if result.returncode != 0:
            return None, f"Erro ffprobe: {result.stderr}"
        
        data = json.loads(result.stdout)
        return data, None
        
    except subprocess.TimeoutExpired:
        return None, "Timeout na execução do ffprobe"
    except json.JSONDecodeError:
        return None, "Erro ao decodificar JSON do ffprobe"
    except Exception as e:
        return None, f"Erro inesperado: {str(e)}"

def _extract_gps_data(metadata):
    """Extrai dados de GPS dos metadados do ffprobe"""
    gps_data = {}
    
    # Verifica metadados do formato
    if 'format' in metadata and 'tags' in metadata['format']:
        tags = metadata['format']['tags']
        
        # Campos de GPS comuns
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
                for field, possible_keys in gps_fields.items():
                    if field not in gps_data:  # Só adiciona se não foi encontrado no formato
                        for key in possible_keys:
                            if key in tags:
                                gps_data[field] = tags[key]
                                break
    
    return gps_data

def _format_gps_coordinates(lat_str, lon_str):
    """Formata coordenadas GPS em formato legível"""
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

def _parse_gopro_location(location_str):
    """Converte string de localização GoPro para coordenadas"""
    try:
        if not location_str or '/' not in location_str:
            return None, None
        
        # Formato GoPro: -22.7177-045.5712/
        # Remove a barra final
        coords = location_str.rstrip('/')
        
        # Encontra o ponto de separação (onde muda de lat para lon)
        # Procura por padrão: -XX.XXXX-XXX.XXXX
        import re
        match = re.match(r'^(-?\d+\.\d+)(-?\d+\.\d+)$', coords)
        
        if match:
            lat = float(match.group(1))
            lon = float(match.group(2))
            return lat, lon
    except:
        pass
    
    return None, None

def _reverse_geocode(lat, lon):
    """Converte coordenadas GPS em endereço legível usando Nominatim (OpenStreetMap)"""
    try:
        # Usa Nominatim (gratuito, sem API key)
        url = f"https://nominatim.openstreetmap.org/reverse"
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
            return _format_address(data.get('address', {}))
        else:
            return f"Erro na API: {response.status_code}"
            
    except requests.exceptions.Timeout:
        return "Timeout na consulta"
    except requests.exceptions.RequestException as e:
        return f"Erro de rede: {str(e)}"
    except Exception as e:
        return f"Erro: {str(e)}"

def _format_address(address_data):
    """Formata dados de endereço em formato legível"""
    try:
        # Componentes do endereço
        components = []
        
        # Bairro/Neighborhood
        if 'suburb' in address_data:
            components.append(address_data['suburb'])
        elif 'neighbourhood' in address_data:
            components.append(address_data['neighbourhood'])
        elif 'quarter' in address_data:
            components.append(address_data['quarter'])
        
        # Cidade
        if 'city' in address_data:
            components.append(address_data['city'])
        elif 'town' in address_data:
            components.append(address_data['town'])
        elif 'village' in address_data:
            components.append(address_data['village'])
        
        # Estado/Região
        if 'state' in address_data:
            components.append(address_data['state'])
        elif 'region' in address_data:
            components.append(address_data['region'])
        
        # País
        if 'country' in address_data:
            components.append(address_data['country'])
        
        # Se não encontrou componentes específicos, usa display_name
        if not components:
            display_name = address_data.get('display_name', '')
            if display_name:
                # Pega apenas a primeira parte (mais específica)
                parts = display_name.split(',')
                return parts[0].strip()
        
        # Junta os componentes
        if components:
            return ', '.join(components)
        else:
            return "Endereço não encontrado"
            
    except Exception as e:
        return f"Erro ao formatar endereço: {str(e)}"

def _analyze_video_gps(file_path):
    """Analisa um arquivo de vídeo e extrai dados de GPS"""
    print(f"\n🔍 Analisando: {Path(file_path).name}")
    print(f"📁 Caminho: {file_path}")
    print(f"📏 Tamanho: {_get_file_size(file_path)}")
    
    # Executa ffprobe
    metadata, error = _run_ffprobe_gps(file_path)
    
    if error:
        print(f"❌ Erro: {error}")
        return False
    
    # Extrai dados de GPS
    gps_data = _extract_gps_data(metadata)
    
    if not gps_data:
        print("❌ Nenhum dado de GPS encontrado")
        return False
    
    print("✅ Dados de GPS encontrados:")
    
    # Exibe dados de localização
    if 'location' in gps_data:
        print(f"📍 Localização: {gps_data['location']}")
    
    # Exibe coordenadas
    if 'latitude' in gps_data and 'longitude' in gps_data:
        coords = _format_gps_coordinates(gps_data['latitude'], gps_data['longitude'])
        print(f"🌍 Coordenadas: {coords}")
        print(f"   Latitude: {gps_data['latitude']}")
        print(f"   Longitude: {gps_data['longitude']}")
        
        # Geocodificação reversa para obter endereço
        try:
            lat = float(gps_data['latitude'])
            lon = float(gps_data['longitude'])
            address = _reverse_geocode(lat, lon)
            print(f"🏠 Endereço: {address}")
        except Exception as e:
            print(f"❌ Erro ao obter endereço: {str(e)}")
    
    # Tenta geocodificar usando o campo 'location' do GoPro
    elif 'location' in gps_data:
        lat, lon = _parse_gopro_location(gps_data['location'])
        if lat is not None and lon is not None:
            coords = _format_gps_coordinates(str(lat), str(lon))
            print(f"🌍 Coordenadas (GoPro): {coords}")
            print(f"   Latitude: {lat}")
            print(f"   Longitude: {lon}")
            
            # Geocodificação reversa para obter endereço
            try:
                address = _reverse_geocode(lat, lon)
                print(f"🏠 Endereço: {address}")
            except Exception as e:
                print(f"❌ Erro ao obter endereço: {str(e)}")
        else:
            print(f"📍 Localização (formato não reconhecido): {gps_data['location']}")
    
    # Exibe altitude
    if 'altitude' in gps_data:
        print(f"⛰️ Altitude: {gps_data['altitude']} m")
    
    # Exibe velocidade
    if 'speed' in gps_data:
        print(f"🚗 Velocidade: {gps_data['speed']} km/h")
    
    # Exibe direção
    if 'direction' in gps_data:
        print(f"🧭 Direção: {gps_data['direction']}°")
    
    # Exibe timestamp
    if 'timestamp' in gps_data:
        print(f"⏰ Timestamp: {gps_data['timestamp']}")
    
    # Exibe todos os metadados encontrados (para debug)
    print(f"📋 Todos os metadados GPS: {gps_data}")
    
    return True

def main():
    """Função principal do Bloco 8.B"""
    print("🗺️ Bloco 8.B — Extração de Dados de GPS/Localização")
    print("=" * 60)
    
    # Verifica se o diretório de sources existe
    if not SOURCES_DIR.exists():
        print(f"❌ Diretório de sources não encontrado: {SOURCES_DIR}")
        return False
    
    # Lista arquivos de vídeo
    video_extensions = {'.mp4', '.mov', '.avi', '.mkv', '.m4v', '.3gp', '.webm'}
    video_files = []
    
    for ext in video_extensions:
        # Busca tanto minúsculo quanto maiúsculo, mas evita duplicatas
        files_lower = list(SOURCES_DIR.glob(f"*{ext}"))
        files_upper = list(SOURCES_DIR.glob(f"*{ext.upper()}"))
        video_files.extend(files_lower)
        video_files.extend(files_upper)
    
    # Remove duplicatas (caso existam)
    video_files = list(set(video_files))
    
    if not video_files:
        print(f"❌ Nenhum arquivo de vídeo encontrado em: {SOURCES_DIR}")
        return False
    
    print(f"📁 Diretório: {SOURCES_DIR}")
    print(f"🎬 Arquivos encontrados: {len(video_files)}")
    
    # Analisa cada arquivo
    gps_found = 0
    total_files = len(video_files)
    
    for i, video_file in enumerate(video_files, 1):
        print(f"\n📊 Progresso: {i}/{total_files}")
        
        if _analyze_video_gps(video_file):
            gps_found += 1
    
    # Resumo final
    print(f"\n📈 RESUMO FINAL:")
    print(f"🎬 Total de arquivos analisados: {total_files}")
    print(f"✅ Arquivos com dados de GPS: {gps_found}")
    print(f"❌ Arquivos sem dados de GPS: {total_files - gps_found}")
    
    if gps_found > 0:
        print(f"🎯 Taxa de sucesso: {(gps_found/total_files)*100:.1f}%")
        print("✅ Dados de GPS disponíveis para análise!")
    else:
        print("❌ Nenhum arquivo contém dados de GPS")
        print("💡 Dica: Verifique se os vídeos foram gravados com GPS ativado")
    
    return gps_found > 0

if __name__ == "__main__":
    success = main()
    if success:
        print("\n✅ Bloco 8.B executado com sucesso!")
    else:
        print("\n❌ Bloco 8.B falhou ou não encontrou dados de GPS")
