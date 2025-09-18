# 📍 Bloco 8.C — Lower Third com Pin (Windows)
# - Extrai GPS, reverte para endereço (Nominatim), aplica lower third estilo referência
# - Corrigido: PNG do overlay agora usa -loop 1 para existir durante todo o intervalo
# - Cores: Azul do canal (#4285F4). Subtítulo em branco dentro do "pill".
#
# DEPENDÊNCIAS: ffmpeg no PATH, pip install requests pillow

import os, time, json, subprocess, requests
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ===================== Configurações =====================

SOURCES_DIR = Path(globals().get("SOURCES_DIR", Path.cwd() / "workspace" / "sources"))
OUTPUTS_DIR = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

OVERLAY_DURATION = 3.0   # duração na tela
OVERLAY_START   = 1.0    # atraso p/ começar
OVERLAY_FADE_IN = 0.5    # fade-in
OVERLAY_FADE_OUT= 0.8    # fade-out

# 🎨 Azul do canal (R=66, G=133, B=244) — mude aqui se quiser outra cor
ACCENT_RGBA = (66, 133, 244, 255)   # #4285F4
SUBTITLE_TEXT_RGBA = (255, 255, 255, 255)  # branco p/ contraste sobre o azul

# ===================== Utilitários =====================

def _human(n):
    for u in ("B","KB","MB","GB","TB"):
        if n < 1024: return f"{n:.1f} {u}"
        n /= 1024

def _get_file_size(file_path):
    try:
        return _human(os.path.getsize(file_path))
    except:
        return "N/A"

def _run_ffprobe_gps(file_path):
    try:
        cmd = [
            "ffprobe", "-v", "quiet", "-print_format", "json",
            "-show_format", "-show_streams", str(file_path)
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return None, f"Erro ffprobe: {r.stderr}"
        return json.loads(r.stdout), None
    except subprocess.TimeoutExpired:
        return None, "Timeout na execução do ffprobe"
    except json.JSONDecodeError:
        return None, "Erro ao decodificar JSON do ffprobe"
    except Exception as e:
        return None, f"Erro inesperado: {e}"

def _get_video_bitrate(video_path: Path) -> int:
    try:
        data, _ = _run_ffprobe_gps(video_path)
        return int(data.get("format", {}).get("bit_rate", 0)) or 0
    except:
        return 0

def _get_video_dimensions(video_path: Path):
    try:
        data, _ = _run_ffprobe_gps(video_path)
        for st in data.get("streams", []):
            if st.get("codec_type") == "video":
                return int(st.get("width", 1920)), int(st.get("height", 1080))
    except:
        pass
    return 1920, 1080

def _extract_gps_data(metadata):
    gps_data = {}
    if 'format' in metadata and 'tags' in metadata['format']:
        tags = metadata['format']['tags']
        gps_fields = {
            'location': ['location', 'com.apple.quicktime.location.ISO6709', 'GPS'],
            'latitude': ['latitude', 'com.apple.quicktime.location.latitude', 'GPS:Latitude'],
            'longitude': ['longitude', 'com.apple.quicktime.location.longitude', 'GPS:Longitude'],
            'timestamp': ['creation_time', 'com.apple.quicktime.creationdate', 'GPS:TimeStamp']
        }
        for f, keys in gps_fields.items():
            for k in keys:
                if k in tags:
                    gps_data[f] = tags[k]; break

    if 'streams' in metadata:
        for st in metadata['streams']:
            if st.get('codec_type') == 'video' and 'tags' in st:
                tags = st['tags']
                gps_fields = {
                    'location': ['location', 'com.apple.quicktime.location.ISO6709', 'GPS'],
                    'latitude': ['latitude', 'com.apple.quicktime.location.latitude', 'GPS:Latitude'],
                    'longitude': ['longitude', 'com.apple.quicktime.location.longitude', 'GPS:Longitude'],
                    'timestamp': ['creation_time', 'com.apple.quicktime.creationdate', 'GPS:TimeStamp']
                }
                for f, keys in gps_fields.items():
                    if f not in gps_data:
                        for k in keys:
                            if k in tags: gps_data[f] = tags[k]; break
    return gps_data

def _parse_gopro_location(location_str):
    try:
        if not location_str or '/' not in location_str: return None, None
        coords = location_str.rstrip('/')
        import re
        m = re.match(r'^(-?\d+\.\d+)(-?\d+\.\d+)$', coords)
        if m: return float(m.group(1)), float(m.group(2))
    except:
        pass
    return None, None

def _reverse_geocode(lat, lon):
    try:
        url = "https://nominatim.openstreetmap.org/reverse"
        params = {'lat':lat,'lon':lon,'format':'json','addressdetails':1,'accept-language':'pt-BR,pt,en'}
        headers = {'User-Agent':'SuperEditor/1.0 (Video GPS Analysis)'}
        r = requests.get(url, params=params, headers=headers, timeout=10)
        if r.status_code == 200:
            return _format_address(r.json().get('address', {}))
        return f"Erro na API: {r.status_code}"
    except requests.exceptions.Timeout:
        return "Timeout na consulta"
    except requests.exceptions.RequestException as e:
        return f"Erro de rede: {e}"
    except Exception as e:
        return f"Erro: {e}"

def _format_address(address_data):
    try:
        parts = []
        for k in ('suburb','neighbourhood','quarter'):
            if k in address_data: parts.append(address_data[k]); break
        for k in ('city','town','village'):
            if k in address_data: parts.append(address_data[k]); break
        for k in ('state','region'):
            if k in address_data: parts.append(address_data[k]); break
        if 'country' in address_data: parts.append(address_data['country'])
        if parts: return ', '.join(parts)
        display = address_data.get('display_name', '')
        return display.split(',')[0].strip() if display else "Endereço não encontrado"
    except Exception as e:
        return f"Erro ao formatar endereço: {e}"

def _get_video_location(file_path):
    print(f"🔍 Extraindo localização de: {Path(file_path).name}")
    meta, err = _run_ffprobe_gps(file_path)
    if err: print(f"❌ {err}"); return None
    gps = _extract_gps_data(meta)
    if not gps: print("❌ Nenhum dado de GPS encontrado"); return None
    lat = lon = None
    if 'latitude' in gps and 'longitude' in gps:
        try:
            lat, lon = float(gps['latitude']), float(gps['longitude'])
        except: pass
    elif 'location' in gps:
        lat, lon = _parse_gopro_location(gps['location'])
    if lat is None or lon is None:
        print("❌ Coordenadas GPS não encontradas"); return None
    print(f"🌍 Coordenadas: {lat:.4f}, {lon:.4f}")
    addr = _reverse_geocode(lat, lon)
    print(f"🏠 Endereço: {addr}")
    return addr

# ===================== Desenho do overlay =====================

def _pick_font(paths, size: int):
    for p in paths:
        try: return ImageFont.truetype(p, size=size)
        except: continue
    return ImageFont.load_default()

def _split_location_for_title_subtitle(location_text: str):
    parts = [p.strip() for p in location_text.split(",") if p.strip()]
    if len(parts) >= 2:
        return parts[0].upper(), ", ".join(parts[1:])
    return location_text.upper(), ""

def _create_reference_lower_third_png(location_text: str, output_path: Path, width: int, height: int) -> bool:
    try:
        img = Image.new("RGBA", (width, height), (0,0,0,0))
        draw = ImageDraw.Draw(img)

        WHITE  = (255,255,255,255)
        ACCENT = ACCENT_RGBA
        TXT_SUB= SUBTITLE_TEXT_RGBA

        cx = width // 2
        baseline_y = int(height * 0.82)

        title_font = _pick_font(
            ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/calibrib.ttf"],
            size=int(height * 0.055),
        )
        subtitle_font = _pick_font(
            ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/arial.ttf"],
            size=int(height * 0.035),
        )

        title, subtitle = _split_location_for_title_subtitle(location_text)

        # PIN
        pin_h = int(height * 0.07)
        pin_r = int(pin_h * 0.38)
        pin_cy = baseline_y - int(height * 0.13)
        pin_cx = cx
        draw.ellipse([pin_cx-pin_r, pin_cy-pin_r, pin_cx+pin_r, pin_cy+pin_r], fill=WHITE)
        inner_r = int(pin_r * 0.45)
        draw.ellipse([pin_cx-inner_r, pin_cy-inner_r, pin_cx+inner_r, pin_cy+inner_r], fill=(0,0,0,0))
        tri_h = int(pin_h * 0.55)
        tri_w = int(pin_r * 1.1)
        draw.polygon([(pin_cx, pin_cy+pin_r+tri_h), (pin_cx-tri_w, pin_cy), (pin_cx+tri_w, pin_cy)], fill=WHITE)

        # Linhas de destaque (azuis)
        line_y  = pin_cy + pin_r + int(tri_h * 0.35)
        long_w  = int(width * 0.08)
        short_w = int(width * 0.05)
        h_line  = max(6, int(height * 0.003))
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
            draw.rounded_rectangle([x1,y1,x2,y2], radius=pill_r, fill=ACCENT)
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

# ===================== Aplicação do overlay =====================

def _create_location_overlay_artistic(video_path: Path, location_text: str, output_path: Path) -> bool:
    """Aplica overlay com fade por alpha; PNG é loopado (-loop 1) para existir no intervalo."""
    try:
        vw, vh = _get_video_dimensions(video_path)
        png_path = output_path.parent / f"lowerthird_{hash((location_text, vw, vh))}.png"
        if not _create_reference_lower_third_png(location_text, png_path, vw, vh):
            return False

        st = OVERLAY_START
        ed = OVERLAY_START + OVERLAY_DURATION
        fad_in  = OVERLAY_FADE_IN
        fad_out = OVERLAY_FADE_OUT

        bitrate = _get_video_bitrate(video_path)
        encode_args = ["-c:v","libx264","-preset","fast","-crf","18"]
        if bitrate > 0:
            encode_args = ["-c:v","libx264","-preset","fast","-b:v",f"{bitrate}","-maxrate",f"{bitrate}","-bufsize",f"{bitrate*2}"]

        # 🔑 O pulo do gato: -loop 1 antes do PNG para o frame persistir durante o intervalo
        cmd = [
            "ffmpeg","-y",
            "-i", str(video_path),
            "-loop","1","-i", str(png_path),
            "-filter_complex",
            # fade por alpha no overlay para aparecer/desaparecer suavemente
            f"[1:v]format=rgba,fade=t=in:st={st}:d={fad_in}:alpha=1,"
            f"fade=t=out:st={ed - fad_out}:d={fad_out}:alpha=1[ov];"
            f"[0:v][ov]overlay=0:0:enable='between(t,{st},{ed})'",
            *encode_args,
            "-c:a","copy",
            "-shortest",              # garante que o output termina com o vídeo
            "-movflags","+faststart",
            str(output_path)
        ]
        print("🎨 FFmpeg:", " ".join(cmd))
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)

        try:
            if png_path.exists(): png_path.unlink()
        except: pass

        if r.returncode == 0:
            print("✅ Lower third aplicado (azul)!")
            return True
        print("❌ Erro FFmpeg:", r.stderr)
        return False
    except Exception as e:
        print(f"❌ Erro overlay artístico: {e}")
        return False

# (fallback opcional com drawtext mantido se precisar)
def _create_location_overlay(*args, **kwargs):
    print("ℹ️ Usando versão artística; fallback drawtext desativado.")
    return _create_location_overlay_artistic(*args, **kwargs)

# ===================== Pipeline =====================

def _process_video_with_location(video_path, output_dir):
    start_time = time.time()
    video_name = Path(video_path).stem
    output_path = output_dir / f"{video_name}_with_location.mp4"

    print(f"\n🎬 Processando: {video_name}")
    print(f"📁 Entrada: {video_path}")
    print(f"📤 Saída:   {output_path}")
    print(f"📏 Tamanho original: {_get_file_size(video_path)}")

    addr = _get_video_location(video_path)
    if not addr:
        print("❌ Não foi possível obter localização"); return False

    ok = _create_location_overlay_artistic(Path(video_path), addr, output_path)
    print(f"⏱️ Tempo total: {time.time()-start_time:.2f}s")
    if ok:
        print(f"✅ Vídeo processado: {output_path} | Final: {_get_file_size(output_path)}")
    return ok

def main():
    print("📍 Bloco 8.C — Lower Third com Pin")
    if not SOURCES_DIR.exists():
        print(f"❌ Sources não encontrado: {SOURCES_DIR}"); return False

    outdir = OUTPUTS_DIR / "videos_with_location"
    outdir.mkdir(parents=True, exist_ok=True)

    exts = {'.mp4','.mov','.avi','.mkv','.m4v','.3gp','.webm'}
    files = []
    for e in exts:
        files += list(SOURCES_DIR.glob(f"*{e}"))
        files += list(SOURCES_DIR.glob(f"*{e.upper()}"))
    files = list(set(files))
    if not files:
        print("❌ Nenhum vídeo encontrado."); return False

    test = None
    for f in files[:10]:
        print(f"🔍 Checando GPS: {f.name}")
        meta, err = _run_ffprobe_gps(f)
        if meta:
            gps = _extract_gps_data(meta)
            if gps and ('location' in gps or ('latitude' in gps and 'longitude' in gps)):
                test = f; print(f"✅ GPS encontrado em {f.name}"); break
            else:
                print("  ↪️ Sem GPS")
        else:
            print(f"  ⚠️ {err or 'Erro ffprobe'}")
    if not test:
        print("❌ Nenhum arquivo com GPS para teste."); return False

    return _process_video_with_location(test, outdir)

if __name__ == "__main__":
    ok = main()
    print("\n✅ Concluído!" if ok else "\n❌ Falhou")
