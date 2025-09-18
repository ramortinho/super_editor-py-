# 🛠️ Bloco 7 — Turbo com crossfade de áudio, filtro por mesma resolução e limpeza de temporários — WINDOWS
# 
# DEPENDÊNCIAS: Este bloco depende das funções dos Blocos 3, 4 e 5:
# - Bloco 3: run_cmd, safe_remove, list_video_files_by_mtime, ffprobe_streams, get_duration, _FF_BASE, _FF_NOPROMPT
# - Bloco 4: estimate_cut_seconds (ou função similar)
# - Bloco 5: estimate_cut_seconds (se não estiver no Bloco 4)
# 
# Execute os Blocos 3, 4 e 5 antes de usar este bloco!

import os, json, time, shutil
from pathlib import Path

# ── Knobs globais (com defaults seguros)
FAST_ONLY       = globals().get("FAST_ONLY", True)          # evita reencode lento de 4K
WRITE_CUTS_JSON = globals().get("WRITE_CUTS_JSON", True)
KEEP_TEMPS      = globals().get("KEEP_TEMPS", False)

# Respeita diretórios globais definidos antes - WINDOWS
OUTPUTS_DIR = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

# Áudio (crossfade / encode)
AUDIO_XFADE_S = globals().get("AUDIO_XFADE_S", 0.30)
AUDIO_CURVE_1 = globals().get("AUDIO_CURVE_1", "tri")
AUDIO_CURVE_2 = globals().get("AUDIO_CURVE_2", "tri")
AUDIO_SR      = globals().get("AUDIO_SR", 48000)
AUDIO_CH      = globals().get("AUDIO_CH", 2)
AUDIO_BR      = globals().get("AUDIO_BR", "192k")

# Espaço em disco
SPACE_MARGIN_GB = 3.0  # se cair abaixo, limpa agressivo

# ──────────────────────────────────────────────────────────────────────────────
# Sanity: dependências do Bloco 3/4/5 (já carregadas no notebook)
_required = ["run_cmd","safe_remove","list_video_files_by_mtime","ffprobe_streams",
             "get_duration","estimate_cut_seconds","_FF_BASE","_FF_NOPROMPT"]
missing = [n for n in _required if n not in globals()]
if missing:
    raise RuntimeError(f"Dependências ausentes: {missing}. Execute os Blocos 3/4/5 antes do 7.")

def _free_gb(path=None):
    if path is None:
        path = Path.cwd()  # Usa diretório atual no Windows
    try:
        st = shutil.disk_usage(path)
        return st.free / (1024**3)
    except Exception:
        return 0.0

def _log_space(msg=""):
    print(f"[disk] livre≈{_free_gb():.1f} GB {msg}")

def _purge_by_prefixes(folder, prefixes):
    freed = 0
    for e in list(os.scandir(folder)):
        if not e.is_file():
            continue
        if any(e.name.startswith(px) for px in prefixes):
            try:
                size = os.path.getsize(e.path)
            except Exception:
                size = 0
            safe_remove(e.path)
            freed += size
    if freed:
        print(f"[clean] removidos ~{freed/1024/1024:.1f} MB de {folder}")

# ── util: checagem de compatibilidade SÓ de vídeo
def _can_stream_copy_video(files, require_pix_fmt=True, fps_tol=0.05):
    metas = [ffprobe_streams(p) for p in files]
    if any(m is None or not m.get("video") for m in metas):
        return False, "Metadados de vídeo ausentes"
    base = metas[0]["video"]
    for i in range(1, len(metas)):
        vB = metas[i]["video"]
        for k in ("codec_name","width","height"):
            if base.get(k) != vB.get(k):
                return False, f"Vídeo {k} difere: {base.get(k)} vs {vB.get(k)}"
        fpsA, fpsB = base.get("fps_float"), vB.get("fps_float")
        if fpsA and fpsB and abs(fpsA - fpsB) > fps_tol:
            return False, f"FPS difere: {fpsA:.3f} vs {fpsB:.3f}"
        if require_pix_fmt and (base.get("pix_fmt") or "") != (vB.get("pix_fmt") or ""):
            return False, f"pix_fmt difere: {base.get('pix_fmt')} vs {vB.get('pix_fmt')}"
    return True, "ok"

# ── vídeo: trim (copy, -an) e concat (copy)
def _fast_trim_copy_video_only(src, cut_s, dst):
    safe_remove(dst)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y"]
    if cut_s and cut_s > 0:
        # CORRIGIDO: usa -ss após -i para sincronização precisa
        cmd += ["-i", src, "-ss", f"{cut_s:.3f}"]
    else:
        cmd += ["-i", src]
    cmd += ["-an", "-c:v", "copy", "-avoid_negative_ts", "make_zero", dst]
    code, out, err = run_cmd(cmd)
    return code == 0

def _concat_demuxer_copy_files(file_list, out_path):
    lst_path = f"{OUTPUTS_DIR}/_concat_list_video.txt"
    with open(lst_path, "w", encoding="utf-8") as f:
        for p in file_list:
            f.write(f"file '{p}'\n")
    safe_remove(out_path)
    code, out, err = run_cmd([
        "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
        "-f", "concat", "-safe", "0", "-i", lst_path,
        "-c", "copy", out_path
    ])
    safe_remove(lst_path)
    return code == 0, (err or "")

# ── áudio: cria cópia recortada (precisa) para ALINHAR com o vídeo-copy
def _make_audio_trim_copy(src, cut_s, dst, sr=AUDIO_SR, ch=AUDIO_CH, br=AUDIO_BR):
    safe_remove(dst)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y"]
    if cut_s and cut_s > 0:
        # CORRIGIDO: usa -ss após -i para sincronização precisa
        cmd += ["-i", src, "-ss", f"{cut_s:.3f}"]
    else:
        cmd += ["-i", src]
    cmd += ["-vn", "-ar", str(sr), "-ac", str(ch), "-c:a", "aac", "-b:a", br, dst]
    code, out, err = run_cmd(cmd)
    return code == 0

# ── áudio: acrossfade a partir das CÓPIAS já recortadas (sem adiantamento)
def _mix_audio_from_trimmed(trimmed_audios, out_path, xf=AUDIO_XFADE_S, c1=AUDIO_CURVE_1, c2=AUDIO_CURVE_2,
                            sr=AUDIO_SR, ch=AUDIO_CH, br=AUDIO_BR):
    n = len(trimmed_audios)
    safe_remove(out_path)
    if n == 1:
        # só remuxar/garantir formato
        code, out, err = run_cmd([
            "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
            "-i", trimmed_audios[0],
            "-ar", str(sr), "-ac", str(ch), "-c:a", "aac", "-b:a", br,
            out_path
        ])
        return code == 0

    # monta grafo de acrossfades: [0:a][1:a]acrossfade→[a01]; [a01][2:a]→[a02] …
    inputs = []
    for f in trimmed_audios:
        inputs += ["-i", f]
    filters = []
    last = "[0:a]"
    for i in range(1, n):
        out_lbl = f"[a{i:02d}]" if i < n-1 else "[aout]"
        cur = f"[{i}:a]"
        filters.append(f"{last}{cur}acrossfade=d={xf}:c1={c1}:c2={c2}{out_lbl}")
        last = out_lbl
    fc = ";".join(filters)

    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y"] + inputs + [
        "-filter_complex", fc,
        "-map", "[aout]",
        "-ar", str(sr), "-ac", str(ch),
        "-c:a", "aac", "-b:a", br,
        out_path
    ]
    code, out, err = run_cmd(cmd)
    return code == 0

# ── filtro: mantém apenas arquivos com a MESMA resolução (maioria)
def _same_res_subset(files):
    metas = [(p, ffprobe_streams(p)) for p in files]
    whs = []
    for p, m in metas:
        v = m.get("video") if m else None
        if v and v.get("width") and v.get("height"):
            whs.append((p, (int(v["width"]), int(v["height"]))))
    if len(whs) < 2:
        return files, []

    # maioria
    from collections import Counter
    counts = Counter([wh for _, wh in whs])
    target_wh, _ = counts.most_common(1)[0]

    kept  = [p for p, wh in whs if wh == target_wh]
    drop  = [p for p, wh in whs if wh != target_wh]

    if drop:
        print(f"[filter] mantendo resolução {target_wh[0]}x{target_wh[1]} — descartados {len(drop)} arquivo(s):")
        for p in drop[:10]:
            print("  -", Path(p).name)
        if len(drop) > 10:
            print("  …")
    return (kept if len(kept) >= 2 else files), drop

# ── função principal
def merge_all_sources_turbo(sources_dir: str, output_path: str = None, window_seconds=6.0,
                            audio_xfade_s: float = AUDIO_XFADE_S):
    files_all = list_video_files_by_capture_time(sources_dir)  # CORRIGIDO: usa data de captura
    if len(files_all) < 2:
        print("É necessário pelo menos 2 vídeos na pasta de fontes.")
        return 1

    # aplica filtro por resolução
    files, dropped = _same_res_subset(files_all)

    print(f"[info] {len(files)} arquivo(s) usados (de {len(files_all)} no total):")
    for i, p in enumerate(files, 1):
        print(f" {i:02d} - {Path(p).name}")

    if output_path is None:
        output_path = f"{OUTPUTS_DIR}/final_turbo.mp4"

    t_all = time.time()
    _log_space("(início)")

    # 1) Planejamento de cortes (texto -> áudio)
    t0 = time.time()
    cuts = [0.0]
    for i in range(1, len(files)):
        c = estimate_cut_seconds(files[i-1], files[i], window_seconds=window_seconds)
        if c < 0.05:
            c = 0.0
        cuts.append(round(float(c), 3))
        print(f"  Corte no início de {Path(files[i]).name}: {cuts[-1]}s")
    print(f"[timing] planejamento: {time.time()-t0:.2f}s")

    # cut-sheet (json-safe)
    if WRITE_CUTS_JSON:
        with open(f"{OUTPUTS_DIR}/cut_sheet.json", "w", encoding="utf-8") as jf:
            json.dump({
                "sources_dir": str(sources_dir),
                "outputs_dir": str(OUTPUTS_DIR),
                "window_seconds": float(window_seconds),
                "audio_xfade_s": float(audio_xfade_s),
                "kept_files": [{"path": str(f), "cut_from_start": float(cuts[i])} for i, f in enumerate(files)],
                "dropped_files": [str(p) for p in dropped]
            }, jf, ensure_ascii=False, indent=2)
        print(f"[info] Cut sheet salvo em {OUTPUTS_DIR}/cut_sheet.json")

    # 2) Vídeo-only (copy, -an)
    print("[info] Preparando trims de VÍDEO (copy, -an)…")
    trimmed_videos = []
    try:
        t0 = time.time()
        for idx, f in enumerate(files):
            cut = cuts[idx]
            tdst = f"{OUTPUTS_DIR}/_fast_video_{idx:03d}.mp4"
            ok = _fast_trim_copy_video_only(f, cut, tdst)
            if not ok:
                print(f"[warn] Falha no vídeo copy em {Path(f).name}.")
                if FAST_ONLY:
                    print("[stop] FAST_ONLY=True → parando sem fallback.")
                    return 6
                else:
                    return 6
            vdur = get_duration(tdst) or 0.0
            print(f"  ▸ {Path(f).name}: start={cut:.3f}s  dur(video)={vdur:.3f}s")
            trimmed_videos.append(tdst)

        video_only_path = f"{OUTPUTS_DIR}/_video_only.mp4"
        ok_concat, err = _concat_demuxer_copy_files(trimmed_videos, video_only_path)
        if not ok_concat:
            print("[warn] Concat de vídeo-only falhou.")
            print((err or "")[:500])
            return 7
        print(f"[done] Vídeo-only concatenado: {video_only_path}")
        print(f"[timing] vídeo (trim+concat): {time.time()-t0:.2f}s")

        # 🔥 limpa trims de vídeo
        _purge_by_prefixes(OUTPUTS_DIR, ("_fast_video_", ))
        _log_space("(após video-only)")

        # 3) Áudio alinhado: cria cópias recortadas com o MESMO -ss e faz acrossfade
        print(f"[info] Gerando ÁUDIO com crossfade d={audio_xfade_s:.2f}s (curvas {AUDIO_CURVE_1}/{AUDIO_CURVE_2})…")
        t0 = time.time()
        trimmed_audios = []
        for idx, f in enumerate(files):
            cut = cuts[idx]
            adst = f"{OUTPUTS_DIR}/_ax_{idx:03d}.m4a"
            ok = _make_audio_trim_copy(f, cut, adst, sr=AUDIO_SR, ch=AUDIO_CH, br=AUDIO_BR)
            if not ok:
                print(f"[error] Falha ao preparar áudio de {Path(f).name}")
                return 8
            trimmed_audios.append(adst)

        audio_mix_path = f"{OUTPUTS_DIR}/_audmix.m4a"
        ok = _mix_audio_from_trimmed(trimmed_audios, audio_mix_path,
                                     xf=audio_xfade_s, c1=AUDIO_CURVE_1, c2=AUDIO_CURVE_2,
                                     sr=AUDIO_SR, ch=AUDIO_CH, br=AUDIO_BR)
        if not ok or not os.path.exists(audio_mix_path):
            print("[error] Falha ao gerar áudio com crossfade.")
            return 8
        print(f"[done] Áudio mix: {audio_mix_path}")
        print(f"[timing] áudio (xfade): {time.time()-t0:.2f}s")
        _log_space("(após audio mix)")

        # 4) Mux final (vídeo copy + áudio mix)
        if _free_gb() < SPACE_MARGIN_GB:
            print(f"[clean] espaço < {SPACE_MARGIN_GB} GB → removendo WAVs/planos antes do mux…")
            _purge_by_prefixes(OUTPUTS_DIR, ("_plan_", "_a_tail", "_b_head"))

        safe_remove(output_path)
        t0 = time.time()
        code, out, err = run_cmd([
            "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
            "-i", video_only_path, "-i", audio_mix_path,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", AUDIO_BR,
            "-movflags", "+faststart",
            output_path
        ])
        if code != 0:
            print("[error] Falha ao muxar vídeo+áudio.")
            print((err or "")[:600])
            return 9
        print(f"[done] Saída (Turbo + xfade): {output_path}")
        print(f"[timing] mux final: {time.time()-t0:.2f}s")

    finally:
        # limpeza independente de sucesso/erro
        if not KEEP_TEMPS:
            _purge_by_prefixes(OUTPUTS_DIR, ("_fast_video_", "_ax_", "_audmix", "_concat_list", "_plan_", "_a_tail", "_b_head"))
            safe_remove(f"{OUTPUTS_DIR}/_video_only.mp4")
            safe_remove(f"{OUTPUTS_DIR}/_audmix.m4a")
        _log_space("(final)")

    print(f"[timing] total: {time.time()-t_all:.2f}s")
    return 0
