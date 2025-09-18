# 🎬 Bloco 9.D — Mesclar final_turbo com teaser_llm_with_bgm — WINDOWS
# - Mescla o vídeo final_turbo com o teaser que já tem BGM
# - Cria uma versão final completa com teaser + conteúdo principal
# 
# DEPENDÊNCIAS: Este bloco depende das funções dos Blocos 3, 7, 8 e 9C:
# - Bloco 3: run_cmd, safe_remove, get_duration, ffprobe_streams, _FF_BASE, _FF_NOPROMPT
# - Bloco 7: merge_all_sources_turbo (funções de processamento)
# - Bloco 8: (funções de filtro por resolução)
# - Bloco 9C: teaser_llm_with_bgm.mp4 (teaser com BGM)
# 
# Execute os Blocos 3, 7, 8 e 9C antes de usar este bloco!

import os, sys, json, time, shutil, subprocess
from pathlib import Path
from typing import List, Tuple, Optional

# ==== CONFIGS BÁSICAS ====
OUTPUTS_DIR        = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
WORKSPACE_DIR      = Path(globals().get("WORKSPACE_ROOT", Path.cwd() / "workspace"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

# Configurações de áudio
AUDIO_SR           = 48000
AUDIO_CH           = 2
AUDIO_BR           = "192k"

# Configurações de vídeo (não usadas com -c copy)
# V_PRESET           = "fast"
# V_CRF              = 23
# V_PIX              = "yuv420p"

# Nomes dos arquivos
FINAL_TURBO_NAME   = "final_turbo.mp4"
TEASER_BGM_NAME    = "teaser_llm_with_bgm.mp4"
OUTPUT_NAME        = "final_complete_with_teaser.mp4"

def _human(size_bytes):
    """Converte bytes para formato legível."""
    if size_bytes == 0:
        return "0 B"
    size_names = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    return f"{size_bytes:.1f} {size_names[i]}"

def _fmt_hms(seconds):
    """Formata segundos como HH:MM:SS."""
    if seconds < 0:
        return "00:00:00"
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

def get_duration(path: str) -> Optional[float]:
    """Obtém duração de arquivo de mídia."""
    try:
        result = subprocess.run([
            "ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path
        ], capture_output=True, text=True, timeout=30)
        
        if result.returncode == 0:
            data = json.loads(result.stdout)
            return float(data["format"]["duration"])
    except Exception:
        pass
    return None

def ffprobe_streams(path: str) -> Optional[dict]:
    """Obtém informações dos streams de um arquivo."""
    try:
        result = subprocess.run([
            "ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", path
        ], capture_output=True, text=True, timeout=30)
        
        if result.returncode == 0:
            data = json.loads(result.stdout)
            streams = data.get("streams", [])
            
            # Analisa streams
            video_streams = [s for s in streams if s.get("codec_type") == "video"]
            audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
            
            return {
                "video": len(video_streams) > 0,
                "audio": len(audio_streams) > 0,
                "video_streams": video_streams,
                "audio_streams": audio_streams
            }
    except Exception:
        pass
    return None

def run_ffmpeg_with_progress(cmd: List[str], total_duration: float, step_label: str, log_path: Path) -> int:
    """Executa FFmpeg com progresso visual."""
    print(f"🚧 {step_label}...")
    
    # Adiciona flags de progresso
    cmd.extend(["-progress", "pipe:1"])
    
    try:
        with open(log_path, 'w') as log_file:
            log_file.write(f"Comando: {' '.join(cmd)}\n\n")
            
            process = subprocess.Popen(
                cmd, 
                stdout=subprocess.PIPE, 
                stderr=subprocess.STDOUT,
                text=True,
                universal_newlines=True
            )
            
            start_time = time.time()
            last_progress = 0
            
            while True:
                line = process.stdout.readline()
                if not line:
                    # Se não há mais linhas, verifica se o processo terminou
                    if process.poll() is not None:
                        break
                    continue
                    
                log_file.write(line)
                log_file.flush()
                
                # Parse progresso
                if "out_time_ms=" in line:
                    try:
                        time_ms = int(line.split("out_time_ms=")[1].strip())
                        current_sec = time_ms / 1000000.0
                        progress = min(100, (current_sec / total_duration) * 100)
                        
                        if progress - last_progress >= 5:  # Atualiza a cada 5%
                            elapsed = time.time() - start_time
                            eta = (elapsed / progress * 100) - elapsed if progress > 0 else 0
                            print(f"   📊 {progress:.0f}% | {_fmt_hms(current_sec)}/{_fmt_hms(total_duration)} | ETA: {_fmt_hms(eta)}")
                            last_progress = progress
                    except:
                        pass
                        
                # Verifica se o processo terminou
                if process.poll() is not None:
                    break
            
            # Aguarda o processo terminar completamente
            print("   ⏳ Aguardando finalização do FFmpeg...")
            return_code = process.wait()
            
            if return_code == 0:
                print("   ✅ FFmpeg finalizado com sucesso!")
            else:
                print(f"   ⚠️ FFmpeg finalizado com código: {return_code}")
                
            return return_code
            
    except Exception as e:
        print(f"❌ Erro no FFmpeg: {e}")
        return 1

def merge_final_with_teaser(final_turbo_path: Path, teaser_bgm_path: Path, output_path: Path) -> Path:
    """Mescla final_turbo com teaser_llm_with_bgm usando concat demuxer (super rápido)."""
    
    print(f"🎬 Concatenando teaser + final_turbo (modo super rápido)...")
    print(f"   🎬 Teaser BGM: {teaser_bgm_path.name} (primeiro)")
    print(f"   📁 Final Turbo: {final_turbo_path.name} (segundo)")
    print(f"   📤 Saída: {output_path.name}")
    print(f"   ⚡ Modo: Filtros + Re-encoding (normaliza parâmetros H.265)")
    
    # Obtém durações
    final_duration = get_duration(str(final_turbo_path))
    teaser_duration = get_duration(str(teaser_bgm_path))
    
    if not final_duration or not teaser_duration:
        raise RuntimeError("Não foi possível obter durações dos arquivos")
    
    print(f"⏱️ Durações:")
    print(f"   - Final Turbo: {_fmt_hms(final_duration)}")
    print(f"   - Teaser BGM: {_fmt_hms(teaser_duration)}")
    
    # Monta comando FFmpeg usando filtros (normaliza parâmetros H.265 diferentes)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(teaser_bgm_path),
        "-i", str(final_turbo_path),
        "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[outv][outa]",
        "-map", "[outv]",
        "-map", "[outa]",
        "-c:v", "libx265", "-preset", "fast", "-crf", "23",  # Re-encoding para normalizar
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(output_path)
    ]
    
    # Executa com progresso
    log_path = output_path.parent / "9d_merge.log"
    total_duration = final_duration + teaser_duration
    
    rc = run_ffmpeg_with_progress(cmd, total_duration, "Concatenando teaser + final", log_path)
    if rc != 0:
        raise RuntimeError(f"FFmpeg falhou na concatenação. Consulte o log: {log_path}")
    
    print(f"✅ Pronto: {output_path.name} ({_human(output_path.stat().st_size)})")
    print(f"📝 Log detalhado: {log_path}")
    print(f"🎬 Vídeo final completo criado com sucesso!")
    
    return output_path

def main():
    """Função principal."""
    print("🎬 Bloco 9.D — Mesclando final_turbo com teaser_llm_with_bgm")
    print("=" * 60)
    
    # Verifica se os arquivos existem
    final_turbo_path = OUTPUTS_DIR / FINAL_TURBO_NAME
    teaser_bgm_path = OUTPUTS_DIR / TEASER_BGM_NAME
    
    if not final_turbo_path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {FINAL_TURBO_NAME}")
    
    if not teaser_bgm_path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {TEASER_BGM_NAME}")
    
    print(f"✅ Arquivos encontrados:")
    print(f"   - {final_turbo_path.name} ({_human(final_turbo_path.stat().st_size)})")
    print(f"   - {teaser_bgm_path.name} ({_human(teaser_bgm_path.stat().st_size)})")
    
    # Cria arquivo de saída
    output_path = OUTPUTS_DIR / OUTPUT_NAME
    
    # Mescla os arquivos
    try:
        result_path = merge_final_with_teaser(final_turbo_path, teaser_bgm_path, output_path)
        print(f"\n🎉 Sucesso! Arquivo criado: {result_path}")
        return result_path
    except Exception as e:
        print(f"\n❌ Erro: {e}")
        raise

# === Execute ===
if __name__ == "__main__":
    try:
        result = main()
        print(f"\n📁 Resultado: {result}")
    except Exception as e:
        print(f"\n❌ Falha: {e}")
        sys.exit(1)
