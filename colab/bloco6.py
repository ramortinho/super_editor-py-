# 🧼 Bloco 6 — (Opcional) Normalizar todos os vídeos para o mesmo padrão (auto + eficiente) — WINDOWS
# 
# DEPENDÊNCIAS: Este bloco depende das funções do Bloco 3:
# - run_cmd, safe_remove, ffprobe_streams, _fps_to_float, _FF_BASE, _FF_NOPROMPT
# 
# Execute o Bloco 3 antes de usar este bloco!

from collections import Counter
from pathlib import Path
from rich import print as rprint

# Respeita diretórios globais definidos antes - WINDOWS
OUTPUTS_DIR = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

# ──────────────────────────────────────────────────────────────────────────────
# Helpers internos

def _round_fps(x):
    try:
        return round(float(x), 3)
    except Exception:
        return None

def _fps_to_float_local(r):
    """Fallback caso _fps_to_float (Bloco 3) não esteja no escopo."""
    try:
        return _fps_to_float(r)  # usa o do Bloco 3 se existir
    except NameError:
        if not r:
            return None
        if isinstance(r, (int, float)):
            return float(r)
        if isinstance(r, str) and "/" in r:
            a, b = r.split("/", 1)
            try:
                return float(a) / float(b)
            except Exception:
                return None
        try:
            return float(r)
        except Exception:
            return None

def _collect_meta(files):
    metas = []
    for p in files:
        m = ffprobe_streams(p)
        if not m or not m.get("video"):
            raise RuntimeError(f"ffprobe falhou ou sem stream de vídeo em: {p}")
        v, a = m["video"], m.get("audio")
        fps = v.get("fps_float")
        if fps is None:
            fps = _fps_to_float_local(v.get("avg_frame_rate")) or _fps_to_float_local(v.get("r_frame_rate"))
        metas.append({
            "path": p,
            "w": v.get("width"),
            "h": v.get("height"),
            "fps": fps,
            "pix_fmt": v.get("pix_fmt"),
            "a_sr": int(a.get("sample_rate")) if a and a.get("sample_rate") else None,
            "a_ch": int(a.get("channels"))    if a and a.get("channels")    else None,
            "v_codec": v.get("codec_name"),
            "a_codec": a.get("codec_name") if a else None
        })
    return metas

def _majority(items):
    items = [i for i in items if i is not None]
    if not items:
        return None
    return Counter(items).most_common(1)[0][0]

# ──────────────────────────────────────────────────────────────────────────────
# Perfil alvo

def pick_target_profile(files, prefer="majority"):
    """
    Define perfil-alvo:
      - prefer="majority": escolhe por maioria (w,h,fps,pix_fmt,a_sr,a_ch)
      - prefer="first": usa o 1º arquivo como referência
    Retorna dict: {w,h,fps,pix_fmt,a_sr,a_ch}
    """
    metas = _collect_meta(files)
    if not metas:
        raise RuntimeError("Sem metadados para definir perfil alvo.")

    if prefer == "first":
        ref = metas[0]
        tgt = {
            "w": ref["w"], "h": ref["h"],
            "fps": _round_fps(ref["fps"]),
            "pix_fmt": ref["pix_fmt"] or "yuv420p",
            "a_sr": ref["a_sr"] or 48000,
            "a_ch": ref["a_ch"] or 2
        }
    else:
        tgt = {
            "w": _majority([m["w"] for m in metas]),
            "h": _majority([m["h"] for m in metas]),
            "fps": _majority([_round_fps(m["fps"]) for m in metas]),
            "pix_fmt": _majority([m["pix_fmt"] for m in metas]) or "yuv420p",
            "a_sr": _majority([m["a_sr"] for m in metas]) or 48000,
            "a_ch": _majority([m["a_ch"] for m in metas]) or 2,
        }

    # Fallbacks seguros
    if not tgt["pix_fmt"]: tgt["pix_fmt"] = "yuv420p"
    if not tgt["a_sr"]:    tgt["a_sr"]   = 48000
    if not tgt["a_ch"]:    tgt["a_ch"]   = 2
    return tgt

def _needs_transcode(meta, tgt, fps_tol=0.05, require_pix_fmt=True):
    """
    Decide se precisa transcodificar para bater com o perfil alvo.
    """
    # Resolução
    if tgt.get("w") and tgt.get("h"):
        if meta["w"] != tgt["w"] or meta["h"] != tgt["h"]:
            return True

    # FPS (se alvo definido)
    if tgt.get("fps") is not None and meta["fps"] is not None:
        if abs(_round_fps(meta["fps"]) - _round_fps(tgt["fps"])) > fps_tol:
            return True

    # Pixel format (recomendado para compatibilidade ampla)
    if require_pix_fmt and (meta.get("pix_fmt") or "").lower() != (tgt.get("pix_fmt") or "").lower():
        return True

    # Áudio
    if tgt.get("a_sr") and (meta.get("a_sr") or tgt["a_sr"]) != tgt["a_sr"]:
        return True
    if tgt.get("a_ch") and (meta.get("a_ch") or tgt["a_ch"]) != tgt["a_ch"]:
        return True

    return False

# ──────────────────────────────────────────────────────────────────────────────
# Execuções

def _ffmpeg_copy(src, dst):
    safe_remove(dst)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y", "-i", src, "-c", "copy", "-movflags", "+faststart", dst]
    code, out, err = run_cmd(cmd)
    return code == 0

def _ffmpeg_transcode_to_profile(src, dst, tgt, crf=20, preset="veryfast"):
    """
    Transcodifica para bater no perfil alvo. Força:
      - escala (w,h) se fornecidos
      - fps se fornecido
      - pix_fmt (yuv420p por padrão)
      - áudio: sample rate (a_sr) e canais (a_ch)
    """
    safe_remove(dst)
    vf = []
    if tgt.get("w") and tgt.get("h"):
        vf.append(f"scale={int(tgt['w'])}:{int(tgt['h'])}:flags=bicubic")
    if tgt.get("fps") is not None:
        vf.append(f"fps={int(round(float(tgt['fps'])))}")
    vf_str = ",".join(vf) if vf else "null"

    cmd = [
        "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
        "-i", src,
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", vf_str,
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", tgt.get("pix_fmt") or "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-ar", str(int(tgt.get("a_sr") or 48000)),
        "-ac", str(int(tgt.get("a_ch") or 2)),
        "-movflags", "+faststart",
        dst
    ]
    code, out, err = run_cmd(cmd)
    return code == 0

# ──────────────────────────────────────────────────────────────────────────────
# Função principal

def normalize_all_to_temp(
    sources,
    w=None, h=None, fps=None,
    a_sr=48000, a_ch=2,
    pix_fmt="yuv420p",
    prefer="majority",          # "majority" ou "first"
    copy_if_match=True,         # copia (stream-copy) quem já bate com o alvo
    force=False,                # se True, transcodifica todos mesmo se já baterem
    out_dir=(OUTPUTS_DIR / "_normalized").as_posix(),
    crf=20, preset="veryfast",  # qualidade/velocidade do encode
    clean_out_dir=True,         # limpa *_norm.mp4 antigos antes de rodar
    log=True, log_per_file=True
):
    """
    Normaliza os vídeos para um padrão comum, retornando a lista de paths normalizados.
    - Por padrão, calcula um perfil alvo por maioria; você pode forçar w/h/fps/a_sr/a_ch/pix_fmt.
    - Quando um arquivo já está no perfil, faz apenas 'copy' (rápido), a não ser que force=True.
    - clean_out_dir=True remove saídas *_norm.mp4 antigas para reexecuções limpas.
    """
    out_dir_p = Path(out_dir)
    out_dir_p.mkdir(parents=True, exist_ok=True)

    # Limpeza idempotente opcional das saídas antigas deste bloco
    removed = 0
    if clean_out_dir:
        for old in out_dir_p.glob("*_norm.mp4"):
            try:
                old.unlink()
                removed += 1
            except Exception:
                pass
        if log:
            print(f"🧹 [Bloco 6] Limpeza inicial: removidos={removed} em {out_dir_p}")

    # Normaliza lista de fontes
    files = [str(Path(p)) for p in sources]
    if not files:
        raise RuntimeError("Nenhum arquivo de entrada fornecido a normalize_all_to_temp().")

    # Perfil alvo (auto)
    tgt = pick_target_profile(files, prefer=prefer)

    # Overwrites do usuário (se fornecido)
    if w and h: tgt["w"], tgt["h"] = int(w), int(h)
    if fps is not None: tgt["fps"] = float(fps)
    if a_sr is not None: tgt["a_sr"] = int(a_sr)
    if a_ch is not None: tgt["a_ch"] = int(a_ch)
    if pix_fmt: tgt["pix_fmt"] = pix_fmt

    if log:
        rprint("[bold cyan]Perfil alvo[/bold cyan]:", tgt)

    outs, copied, transcoded = [], 0, 0
    metas = _collect_meta(files)

    for m in metas:
        src = m["path"]
        dst = (out_dir_p / f"{Path(src).stem}_norm.mp4").as_posix()

        need = _needs_transcode(m, tgt, require_pix_fmt=True)
        if force:
            need = True

        if not need and copy_if_match:
            ok = _ffmpeg_copy(src, dst)
            if ok:
                copied += 1
                if log_per_file:
                    print(f"[copy ] {Path(src).name} → {Path(dst).name}")
            else:
                # fallback: transcodificar se copy falhar (arquivos “estranhos”)
                ok = _ffmpeg_transcode_to_profile(src, dst, tgt, crf=crf, preset=preset)
                if not ok:
                    raise RuntimeError(f"Falha normalizando (copy->fallback) {src}")
                transcoded += 1
                if log_per_file:
                    print(f"[encode] {Path(src).name} → {Path(dst).name}  (fallback)")
        else:
            ok = _ffmpeg_transcode_to_profile(src, dst, tgt, crf=crf, preset=preset)
            if not ok:
                raise RuntimeError(f"Falha normalizando {src}")
            transcoded += 1
            if log_per_file:
                print(f"[encode] {Path(src).name} → {Path(dst).name}")

        outs.append(dst)

    if log:
        print(f"[normalize] total={len(files)} | copiados={copied} | transcodificados={transcoded} → {out_dir_p}")
    return outs
