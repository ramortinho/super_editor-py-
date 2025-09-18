# 🧱 Bloco 3 — Utilitários (ffprobe, verificação, listagem, helpers) — WINDOWS

import os, re, time, json, subprocess
from pathlib import Path
from functools import lru_cache

# ──────────────────────────────────────────────────────────────────────────────
# Extensões aceitas
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv"}

# Flags padrão (FFMPEG) — silencioso e não interativo
_FF_BASE     = ["-hide_banner", "-loglevel", "error"]
_FF_NOPROMPT = ["-nostdin"]

# Flags p/ FFPROBE (⚠️ não usar -nostdin no ffprobe!)
_FFPROBE_BASE = ["-hide_banner", "-loglevel", "error"]

# Diretórios padrão (compatível com Blocos 0 e 2) - WINDOWS
WORKSPACE_ROOT = Path(globals().get("WORKSPACE_ROOT", Path.cwd() / "workspace"))
OUTPUTS_DIR    = Path(globals().get("OUTPUTS_DIR",    WORKSPACE_ROOT / "outputs"))
SOURCES_DIR    = Path(globals().get("SOURCES_DIR",    WORKSPACE_ROOT / "sources"))

# ──────────────────────────────────────────────────────────────────────────────
# Helpers de shell / arquivos

def run_cmd(cmd, check=False, capture=True, timeout=None):
    """
    Executa um comando.
    - capture=True  -> retorna (code, stdout, stderr)
    - capture=False -> retorna (code, "", ""), deixando a saída ir para o console (útil p/ FFmpeg com -stats)
    - timeout=None  -> sem limite (recomendado para encodes longos)
    """
    try:
        if capture:
            r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, timeout=timeout, shell=False)
            return r.returncode, r.stdout, r.stderr
        else:
            r = subprocess.run(cmd, check=check, text=True, timeout=timeout, shell=False)
            return r.returncode, "", ""
    except subprocess.TimeoutExpired:
        return 124, "", "TIMEOUT"
    except Exception as e:
        return 1, "", str(e)

def format_seconds(total_seconds: float) -> str:
    total_seconds = max(0, int(total_seconds))
    h = total_seconds // 3600
    m = (total_seconds % 3600) // 60
    s = total_seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"

def safe_remove(p):
    try:
        os.remove(p)
    except FileNotFoundError:
        pass

def _is_video(p: Path) -> bool:
    return p.is_file() and p.suffix.lower() in VIDEO_EXTS and not p.name.startswith("._")

def list_video_files_by_mtime(sources_dir: str):
    """
    Lista vídeos em ordem de modificação (do mais antigo p/ o mais recente).
    Estável em caso de empate (ordena por nome).
    """
    items = []
    for entry in os.scandir(sources_dir):
        if entry.is_file():
            pp = Path(entry.path)
            if _is_video(pp):
                items.append((entry.stat().st_mtime, pp.name, pp.as_posix()))
    items.sort(key=lambda x: (x[0], x[1]))
    return [p for _, __, p in items]

# ──────────────────────────────────────────────────────────────────────────────
# ffprobe & metadados (com cache por fingerprint mtime+tamanho)

def _stat_fingerprint(path: str):
    st = os.stat(path)
    return (st.st_mtime, st.st_size)

@lru_cache(maxsize=256)
def _ffprobe_json_cached(path: str, fp: tuple):
    code, out, err = run_cmd([
        "ffprobe", *_FFPROBE_BASE,
        "-show_streams", "-show_format", "-print_format", "json", path
    ])
    if code != 0:
        return None
    try:
        return json.loads(out)
    except Exception:
        return None

def ffprobe_json(p):
    try:
        fp = _stat_fingerprint(p)
        return _ffprobe_json_cached(p, fp)
    except FileNotFoundError:
        return None

def _fps_to_float(r):
    if not r: return None
    if isinstance(r, (int, float)): return float(r)
    if isinstance(r, str) and "/" in r:
        a, b = r.split("/", 1)
        try: return float(a)/float(b)
        except Exception: return None
    try: return float(r)
    except Exception: return None

def ffprobe_streams(p):
    """
    Retorna dicionário com:
      { "video": {..., "fps_float": float}, "audio": {...}, "format": {...} }
    ou None em caso de falha.
    """
    j = ffprobe_json(p)
    if not j: return None
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = j.get("format", {})
    if v:
        fps = _fps_to_float(v.get("avg_frame_rate")) or _fps_to_float(v.get("r_frame_rate"))
        v = {**v, "fps_float": fps}
    return {"video": v, "audio": a, "format": fmt}

def ensure_same_params(metaA, metaB, require_pix_fmt=False, fps_tol=0.05):
    """
    Verifica se A e B são compatíveis p/ concat (stream-copy).
    - require_pix_fmt=True → exige pix_fmt idêntico (recomendado p/ demuxer)
    - fps_tol → tolerância de FPS
    Retorna (ok: bool, reason: str)
    """
    vA, aA = metaA.get("video"), metaA.get("audio")
    vB, aB = metaB.get("video"), metaB.get("audio")

    if vA and vB:
        for k in ("codec_name", "width", "height"):
            if vA.get(k) != vB.get(k):
                return False, f"Vídeo {k} difere: {vA.get(k)} vs {vB.get(k)}"
        fpsA, fpsB = vA.get("fps_float"), vB.get("fps_float")
        if fpsA and fpsB and abs(fpsA - fpsB) > fps_tol:
            return False, f"FPS difere: {fpsA:.3f} vs {fpsB:.3f}"
        if require_pix_fmt and (vA.get("pix_fmt") != vB.get("pix_fmt")):
            return False, f"pix_fmt difere: {vA.get('pix_fmt')} vs {vB.get('pix_fmt')}"

    if aA and aB:
        for k in ("codec_name", "sample_rate", "channels"):
            if aA.get(k) != aB.get(k):
                return False, f"Áudio {k} difere: {aA.get(k)} vs {aB.get(k)}"

    return True, "ok"

def get_duration(p):
    j = ffprobe_json(p)
    try:
        return float(j["format"]["duration"])
    except Exception:
        return None

# ──────────────────────────────────────────────────────────────────────────────
# 🔹 NOVO: Ordenação por DATA DE CAPTURA (metadata), não por mtime do arquivo

from datetime import datetime, timezone

def _parse_creation_string(s: str):
    if not s:
        return None
    s = s.strip().replace("Z", "+00:00")
    # ISO 8601 (com/sem fração/offset) ou "YYYY-MM-DD HH:MM:SS"
    try:
        return datetime.fromisoformat(s)
    except Exception:
        pass
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except Exception:
        return None

def media_created_epoch(path: str) -> float:
    """
    Epoch (segundos) da data de CAPTURA da mídia.
    Procura em: format.tags e video.tags -> creation_time / com.apple.quicktime.creationdate.
    Fallback: mtime do arquivo.
    """
    j = ffprobe_json(path)
    if j:
        fmt_tags = (j.get("format", {}).get("tags") or {})
        vtags = next((s.get("tags") or {} for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
        for tags in (fmt_tags, vtags):
            for key in ("com.apple.quicktime.creationdate", "creation_time", "creation_time-eng", "date"):
                val = tags.get(key)
                if val:
                    dt = _parse_creation_string(val)
                    if dt:
                        try:
                            return dt.timestamp()
                        except Exception:
                            pass
    try:
        return float(os.stat(path).st_mtime)
    except Exception:
        return 0.0

def list_video_files_by_capture_time(sources_dir: str):
    """
    Lista vídeos ordenados pela DATA DE CAPTURA (metadata), com tie-break por nome.
    Evita embaralhamento causado pelo mtime do Drive/SSD.
    """
    src = Path(sources_dir)
    items = []
    for entry in os.scandir(src):
        if entry.is_file():
            p = Path(entry.path)
            if _is_video(p):
                ts = media_created_epoch(entry.path)
                items.append((ts, p.name, p.as_posix()))
    items.sort(key=lambda t: (t[0], t[1]))
    return [p for _, __, p in items]

def debug_print_capture_order(files, limit=12):
    """Log rápido das primeiras datas de captura (para conferência)."""
    print("[order] primeiros arquivos por data de CAPTURA:")
    for p in files[:limit]:
        ts = media_created_epoch(p)
        try:
            loc = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            loc = f"epoch={ts:.0f}"
        print(f" - {Path(p).name}  {loc}")

# ──────────────────────────────────────────────────────────────────────────────
# Áudio/Vídeo: extrações e transcodes (helpers gerais)

def extract_audio_segment(src, out_wav, start=None, dur=None, sr=16000):
    """
    Extrai trecho de áudio mono WAV, com seek rápido (-ss antes do -i).
    Retorna True/False.
    """
    safe_remove(out_wav)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y"]
    if start is not None:
        cmd += ["-ss", f"{start}"]
    cmd += ["-i", src]
    if dur is not None:
        cmd += ["-t", f"{dur}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), out_wav]
    code, out, err = run_cmd(cmd)
    return code == 0

def transcode_uniform(src, dst, v_bitrate="6M", crf=18, preset="veryfast",
                      fps=None, w=None, h=None, pix_fmt="yuv420p"):
    """
    Transcode para padrão comum (use quando precisar normalizar).
    - 1 vídeo / 1 áudio
    - pix_fmt=yuv420p (compatibilidade ampla)
    - permite fixar FPS e resolução
    """
    safe_remove(dst)
    vf = []
    if w and h: vf.append(f"scale={int(w)}:{int(h)}:flags=bicubic")
    if fps:     vf.append(f"fps={int(round(float(fps)))}")
    vf_str = ",".join(vf) if vf else "null"

    cmd = [
        "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
        "-i", src,
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", vf_str,
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", pix_fmt,
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        dst
    ]
    code, out, err = run_cmd(cmd)
    return code == 0

# ──────────────────────────────────────────────────────────────────────────────
# FAST-PATH helpers (stream-copy)

def _ffmpeg_copy(src, dst):
    """Remux simples (stream-copy)."""
    safe_remove(dst)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y", "-i", src, "-c", "copy", "-movflags", "+faststart", dst]
    code, out, err = run_cmd(cmd)
    return code == 0

def _fast_trim_copy(src, cut_s, dst):
    """Corta INÍCIO com -ss antes do -i (rápido) e faz stream-copy (não frame-accurate)."""
    safe_remove(dst)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
           "-ss", f"{float(cut_s)}", "-i", src,
           "-c", "copy",
           "-avoid_negative_ts", "make_zero",
           dst]
    code, out, err = run_cmd(cmd)
    return code == 0

def _concat_demuxer_copy(files_list, output_path):
    """Concatena via demuxer (stream-copy)."""
    lst = Path(OUTPUTS_DIR) / "_concat_list.txt"
    with open(lst, "w", encoding="utf-8") as f:
        for p in files_list:
            f.write(f"file '{p}'\n")
    safe_remove(output_path)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
           "-f", "concat", "-safe", "0", "-i", lst.as_posix(),
           "-c", "copy", output_path]
    code, out, err = run_cmd(cmd)
    return (code == 0), err

# ──────────────────────────────────────────────────────────────────────────────
# Relatórios / diagnóstico

def print_media_table(files, limit=20):
    """
    Tabela rápida de parâmetros de mídia (útil para debug de compatibilidade).
    """
    print("┌─ Arquivos de mídia ────────────────────────────────────────────────────────────────")
    print("│ idx | nome                    | vcodec  w×h     fps    pix_fmt    | acodec  sr   ch | dur")
    print("├─────┼─────────────────────────┼────────────────────────────────────┼─────────────────┼────────")
    for i, p in enumerate(files[:limit], 1):
        m = ffprobe_streams(p)
        if not m:
            print(f"│ {i:>3} | {Path(p).name:<23} | (ffprobe falhou)                                      ")
            continue
        v, a = m.get("video"), m.get("audio")
        w = v.get("width") if v else 0; h = v.get("height") if v else 0
        fps = v.get("fps_float") if v else 0.0
        pf  = v.get("pix_fmt") if v else "-"
        vc  = v.get("codec_name") if v else "-"
        ac  = a.get("codec_name") if a else "-"
        sr  = a.get("sample_rate") if a else "-"
        ch  = a.get("channels") if a else "-"
        dur = format_seconds(get_duration(p) or 0)
        print(f"│ {i:>3} | {Path(p).name:<23} | {vc:<6} {w:>4}x{h:<4} {fps:>6.2f} {pf:<10} | {ac:<6} {str(sr):>5} {str(ch):>2} | {dur}")
    print("└────────────────────────────────────────────────────────────────────────────────────")

def can_stream_copy_report(files, require_pix_fmt=True, fps_tol=0.05):
    """
    Checa compatibilidade par-a-par na ordem dos arquivos.
    """
    ok_all = True
    for i in range(len(files) - 1):
        mA = ffprobe_streams(files[i])
        mB = ffprobe_streams(files[i+1])
        if not (mA and mB and mA.get("video") and mB.get("video")):
            print(f"[check] {Path(files[i]).name} ⇄ {Path(files[i+1]).name}: metadados ausentes")
            ok_all = False
            continue
        ok, reason = ensure_same_params(mA, mB, require_pix_fmt=require_pix_fmt, fps_tol=fps_tol)
        if not ok:
            print(f"[check] {Path(files[i]).name} ⇄ {Path(files[i+1]).name}: ❌ {reason}")
            ok_all = False
        else:
            print(f"[check] {Path(files[i]).name} ⇄ {Path(files[i+1]).name}: ✅ compatível")
    return ok_all

# ──────────────────────────────────────────────────────────────────────────────
# Limpeza de temporários deste bloco (idempotente)

AUTO_CLEAN_BLOCK3 = True  # desative se quiser inspecionar temporários

def cleanup_block3_temps(outputs_dir: Path = OUTPUTS_DIR, workspace_root: Path = WORKSPACE_ROOT):
    """
    Remove arquivos temporários típicos gerados pelos blocos 3–7.
    NÃO mexe nos vídeos-fonte.
    """
    patterns = (
        "*.wav",
        "_concat_list*.txt",
        "cut_sheet.json",
        "_fast_*.mp4",
        "_audfix_*.mp4",
        "_b_trim*.mp4",
        "_txt_*.mp4",
        "_copy*.mp4",
        "tmp_final_*.mp4",
        "*_norm.mp4"
    )
    removed = 0
    outputs_dir.mkdir(parents=True, exist_ok=True)
    for pat in patterns:
        for fp in outputs_dir.glob(pat):
            try:
                fp.unlink()
                removed += 1
            except FileNotFoundError:
                pass
    print(f"🧹 [Bloco 3] Limpeza de temporários: removidos={removed} em {outputs_dir}")

if AUTO_CLEAN_BLOCK3:
    cleanup_block3_temps()

# ──────────────────────────────────────────────────────────────────────────────
# Log rápido (ordenação por DATA DE CAPTURA)
if SOURCES_DIR.exists():
    files = list_video_files_by_capture_time(SOURCES_DIR.as_posix())
    print(f"ℹ️ Bloco 3 pronto. Arquivos (por data de CAPTURA) em {SOURCES_DIR}: {len(files)}")
    debug_print_capture_order(files[:8])  # mostra algumas datas
else:
    print("ℹ️ Bloco 3 pronto. Nenhuma pasta de fontes encontrada ainda.")
