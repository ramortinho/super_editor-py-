# 🏁 Bloco 8 — Turbo apenas com vídeos da MESMA RESOLUÇÃO (descarta o resto) — WINDOWS
# - escolhe a resolução (w,h) mais comum, preferindo horizontal (w>=h)
# - dentro dessa resolução, mantém só quem bate no "modo" de codec/fps/pix_fmt
# - cria um subset (symlinks) e roda o Turbo (stream-copy)
# - lista o que foi descartado
# 
# DEPENDÊNCIAS: Este bloco depende das funções dos Blocos 3, 4, 5 e 7:
# - Bloco 3: ffprobe_streams, _fps_to_float, list_video_files_by_capture_time, debug_print_capture_order
# - Bloco 4: (funções de alinhamento de áudio)
# - Bloco 5: (funções de alinhamento por texto)
# - Bloco 7: merge_all_sources_turbo
# 
# Execute os Blocos 3, 4, 5 e 7 antes de usar este bloco!

import os, time, shutil
from pathlib import Path
from collections import Counter

# Respeita diretórios globais definidos antes - WINDOWS
SOURCES_DIR = Path(globals().get("SOURCES_DIR", Path.cwd() / "workspace" / "sources"))
OUTPUTS_DIR = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

OUT_PATH   = str(OUTPUTS_DIR / "final_turbo.mp4")
SUBSET_DIR = str(OUTPUTS_DIR / "_turbo_same_res")

PREFER_LANDSCAPE = True   # prioriza w>=h; se todos forem verticais, usa o maior grupo mesmo assim
MAX_SHOW_EXCLUDED = 20    # quantos “descartados” mostrar no log

def _human(n):
    for u in ("B","KB","MB","GB","TB"):
        if n < 1024: return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} PB"

def _mode(items):
    items = [x for x in items if x is not None]
    if not items: return None
    return Counter(items).most_common(1)[0][0]

def _subset_symlinks(ordered_files, subset_dir):
    if os.path.exists(subset_dir):
        shutil.rmtree(subset_dir, ignore_errors=True)
    os.makedirs(subset_dir, exist_ok=True)
    for i, src in enumerate(ordered_files, 1):
        dst = Path(subset_dir) / f"{i:03d}_{Path(src).name}"
        try:
            os.symlink(src, dst)
        except Exception:
            shutil.copy2(src, dst)
    return subset_dir

def _fps_val(vmeta):
    return vmeta.get("fps_float") or _fps_to_float(vmeta.get("avg_frame_rate")) or _fps_to_float(vmeta.get("r_frame_rate"))

# 0) listar fontes
files = list_video_files_by_capture_time(SOURCES_DIR)
debug_print_capture_order(files)  # opcional: mostra as primeiras datas

print(f"SOURCES_DIR = {SOURCES_DIR}")
print(f"OUTPUTS_DIR = {OUTPUTS_DIR}")
print(f"Total de vídeos: {len(files)}")
if not files:
    raise SystemExit("⚠️ Sem arquivos de vídeo.")

# 1) agrupar por resolução
groups = {}  # (w,h) -> [path]
bad_probe = []  # sem metadados
for p in files:
    m = ffprobe_streams(p)
    if not (m and m.get("video")):
        bad_probe.append(p); continue
    v = m["video"]
    w, h = v.get("width"), v.get("height")
    if not (isinstance(w, int) and isinstance(h, int)):
        bad_probe.append(p); continue
    groups.setdefault((w, h), []).append(p)

if not groups:
    raise SystemExit("⚠️ Nenhum arquivo com metadados de vídeo válidos.")

# 2) escolher a resolução mais comum (preferindo horizontal)
def _score_key(item):
    (w,h), lst = item
    # prioridade: horizontal (w>=h) quando PREFER_LANDSCAPE=True
    pref = 1 if (PREFER_LANDSCAPE and (w or 0) >= (h or 0)) else 0
    return (pref, len(lst))

ranked = sorted(groups.items(), key=_score_key, reverse=True)
(best_res, best_list) = ranked[0]

print("\n[diag] Tamanhos encontrados (maior primeiro):")
for (w,h), lst in ranked:
    orientation = "H" if (w or 0) >= (h or 0) else "V"
    print(f"  • {w}x{h} ({orientation}) -> {len(lst)} arquivo(s)")
print(f"[info] Usando apenas resolução {best_res[0]}x{best_res[1]} (total {len(best_list)}).")

excluded_res = [p for (wh,lst) in ranked[1:] for p in lst]
if bad_probe:
    print(f"[warn] {len(bad_probe)} arquivo(s) com metadados ausentes/invalidos (descartados).")

# 3) dentro da resolução escolhida, apertar por codec/fps/pix_fmt para garantir copy
probe_best = [(p, ffprobe_streams(p)) for p in best_list]
vmeds = [m["video"] for _, m in probe_best if m and m.get("video")]

mode_codec  = _mode([v.get("codec_name") for v in vmeds])
mode_pixfmt = _mode([v.get("pix_fmt")     for v in vmeds])
mode_fps    = _mode([round(_fps_val(v) or 0.0, 3) for v in vmeds])

print("\n[diag] Modo dentro da resolução escolhida:")
print("  codec  =", mode_codec)
print("  pixfmt =", mode_pixfmt)
print("  fps    =", mode_fps)

def _kept(meta):
    v = meta.get("video") if meta else None
    if not v: return False
    w, h = v.get("width"), v.get("height")
    if (w,h) != best_res: return False
    fpsf = round(_fps_val(v) or 0.0, 3)
    return (v.get("codec_name")==mode_codec) and (v.get("pix_fmt")==mode_pixfmt) and (fpsf==mode_fps)

kept = [p for p, m in probe_best if _kept(m)]
discarded = [p for p in files if p not in kept]

print(f"\n[info] Mantidos: {len(kept)}  |  Descartados: {len(discarded)}")
if discarded:
    print("  Exemplos descartados:")
    for p in discarded[:MAX_SHOW_EXCLUDED]:
        m = ffprobe_streams(p)
        if m and m.get("video"):
            v = m["video"]; w,h = v.get("width"), v.get("height")
            fps = round(_fps_val(v) or 0.0, 3)
            print(f"   - {Path(p).name}  ({w}x{h}, {v.get('codec_name')}, {fps}fps, {v.get('pix_fmt')})")
        else:
            print(f"   - {Path(p).name}  (metadados ausentes)")

if len(kept) < 2:
    raise SystemExit("⚠️ Menos de 2 vídeos válidos após o filtro por resolução/compatibilidade.")

# 4) criar subset e rodar turbo
subset_dir = _subset_symlinks(kept, SUBSET_DIR)
print(f"\n[run] Turbo no subset (apenas {best_res[0]}x{best_res[1]}): {subset_dir}")

t0 = time.time()
ret = merge_all_sources_turbo(subset_dir, OUT_PATH, window_seconds=6.0)
print(f"[Turbo] retorno={ret}  tempo≈{time.time()-t0:.1f}s")
if ret != 0 or (not os.path.exists(OUT_PATH)) or os.path.getsize(OUT_PATH) == 0:
    raise RuntimeError("Turbo não gerou saída. Verifique os logs do Bloco 7.")

print(f"✅ final_turbo salvo: {OUT_PATH} (~{_human(os.path.getsize(OUT_PATH))})")
