# 🧨 Bloco 9 — Teaser automático (rápido) com crossfade A/V alinhado + limpeza — WINDOWS
# 
# DEPENDÊNCIAS: Este bloco depende das funções dos Blocos 3, 4, 5, 7 e 8:
# - Bloco 3: run_cmd, safe_remove, get_duration, extract_audio_segment, ffprobe_streams, _FF_BASE, _FF_NOPROMPT, list_video_files_by_capture_time, debug_print_capture_order
# - Bloco 4: load_mono (funções de áudio)
# - Bloco 5: transcribe_segment, DEFAULT_LANGUAGE (funções de transcrição)
# - Bloco 7: merge_all_sources_turbo (funções de processamento)
# - Bloco 8: (funções de filtro por resolução)
# 
# Execute os Blocos 3, 4, 5, 7 e 8 antes de usar este bloco!

import os, json, time, shutil
from pathlib import Path
from typing import List, Tuple, Dict
from rich import print as rprint

# ===== Parâmetros principais =====
TEASER_TARGET_SEC   = 75          # duração alvo do teaser
SEG_MIN             = 3.0         # cada trecho min (s) - aumentado para estabilidade
SEG_MAX             = 8.0         # cada trecho máx (s) - aumentado para menos cortes
SILENCE_DB          = -30         # limiar do silencedetect - menos sensível
SILENCE_MIN_D       = 0.50        # mínimo de silêncio p/ delimitar - mais robusto

MAX_SPANS_PER_FILE  = 4           # ⬅️ OTIMIZADO: menos candidatos = mais rápido
PER_FILE_MAX_SEC    = 15          # OTIMIZADO: cota por arquivo (diversidade)

KEYWORDS            = []          # ex.: ["parque","hotel"]; [] = sem forçar
KEYWORD_BONUS       = 0.25        # bônus por ocorrência

# Crossfades
XFADE_BASE          = 0.30        # alvo crossfade por junção (ajustado dinamicamente)
AUDIO_SR            = 48000
AUDIO_CH            = 2
AUDIO_BR            = "192k"
AUDIO_CURVE_1       = "tri"
AUDIO_CURVE_2       = "tri"

# Vídeo
V_PRESET            = "ultrafast"
V_CRF               = 20
V_PIX               = "yuv420p"

# Espaço (limpeza proativa)
SPACE_MARGIN_GB     = 3.0

# Respeita diretórios globais definidos antes - WINDOWS
SOURCES_DIR = Path(globals().get("SOURCES_DIR", Path.cwd() / "workspace" / "sources"))
OUTPUTS_DIR = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

# ──────────────────────────────────────────────────────────────────────────────
def _free_gb(path=None):
    if path is None:
        path = Path.cwd()  # Usa diretório atual no Windows
    try:
        st = shutil.disk_usage(path); return st.free / (1024**3)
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
            try: size = os.path.getsize(e.path)
            except Exception: size = 0
            safe_remove(e.path); freed += size
    if freed:
        print(f"[clean] removidos ~{freed/1024/1024:.1f} MB em {folder}")

# ──────────────────────────────────────────────────────────────────────────────
# 1) Detecção de fala (silêncios → intervalos não-silenciosos)
def _silencedetect_intervals(path: str, noise_db=SILENCE_DB, min_sil=SILENCE_MIN_D) -> List[Tuple[float,float]]:
    """Detecção de silêncio otimizada com timeout e fallback."""
    try:
        # OTIMIZADO: Timeout reduzido e processa apenas primeiros 60s
        code, out, err = run_cmd([
            "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-i", path,
            "-t", "60",  # Processa apenas primeiros 60 segundos
            "-af", f"silencedetect=noise={noise_db}dB:d={min_sil}",
            "-f", "null", "-"
        ], timeout=15)  # Timeout reduzido para 15s
        
        if code != 0:
            # Fallback: divide o vídeo em segmentos iguais
            dur = get_duration(path) or 0.0
            if dur <= 0:
                return [(0.0, 10.0)]  # fallback mínimo
            segments = []
            seg_len = min(SEG_MAX, max(SEG_MIN, dur / 3))
            for i in range(int(dur / seg_len) + 1):
                start = i * seg_len
                end = min(dur, start + seg_len)
                if end - start >= SEG_MIN:
                    segments.append((start, end))
            return segments if segments else [(0.0, min(dur, 10.0))]
            
        dur = get_duration(path) or 0.0
        sil_starts, sil_ends = [], []
        for line in (err or "").splitlines():
            if "silence_start:" in line:
                try: sil_starts.append(float(line.split("silence_start:")[1]))
                except: pass
            if "silence_end:" in line:
                try: sil_ends.append(float(line.split("silence_end:")[1].split()[0]))
                except: pass
        
        non, cur = [], 0.0
        for s,e in zip(sil_starts, sil_ends):
            if s > cur: non.append((cur, s))
            cur = max(cur, e)
        if cur < dur: non.append((cur, dur))
        
        result = [(max(0.0,float(a)), max(0.0,float(b))) for a,b in non if (b-a)>=SEG_MIN]
        
        # Se não encontrou segmentos válidos, usa fallback
        if not result:
            seg_len = min(SEG_MAX, max(SEG_MIN, dur / 3))
            for i in range(int(dur / seg_len) + 1):
                start = i * seg_len
                end = min(dur, start + seg_len)
                if end - start >= SEG_MIN:
                    result.append((start, end))
            if not result:
                result = [(0.0, min(dur, 10.0))]
                
        return result
        
    except Exception as e:
        print(f"⚠️ Erro na detecção de silêncio: {e}")
        # Fallback final
        dur = get_duration(path) or 10.0
        return [(0.0, min(dur, 10.0))]

def _split_long(intervals: List[Tuple[float,float]], seg_min=SEG_MIN, seg_max=SEG_MAX):
    out = []
    for a,b in intervals:
        d = b-a
        if d <= seg_max:
            if d >= seg_min: out.append((a,b))
            continue
        t = a
        while t < b - seg_min:
            e = min(b, t+seg_max)
            if e-t >= seg_min: out.append((t,e))
            t += seg_max
    return out

# ──────────────────────────────────────────────────────────────────────────────
# 2) Cache de TRANSCRIÇÃO e ÁUDIO por ARQUIVO (1x por arquivo)
_TRANSCRIPTS: Dict[str, List[Tuple[str, float, float]]] = {}
_AUDIO_WAV: Dict[str, Dict] = {}  # file -> {"sr":16000, "y": np.ndarray}

def _ensure_caches_for_file(src: str):
    """Gera WAV downmix 16k mono, transcreve TODO o arquivo 1x e guarda em cache."""
    if src in _TRANSCRIPTS and src in _AUDIO_WAV:
        return
    
    # OTIMIZADO: Apenas os primeiros 30 segundos para análise ultra-rápida
    max_duration = 30  # 30 segundos máximo (4x mais rápido)
    tmp = f"{OUTPUTS_DIR}/_teaser_cache_{hash(src) % 10000}.wav"
    safe_remove(tmp)
    
    try:
        # Extrai apenas os primeiros 30 segundos para acelerar
        ok = extract_audio_segment(src, tmp, start=0, dur=max_duration, sr=16000)
        if not ok:
            _TRANSCRIPTS[src] = []; _AUDIO_WAV[src] = {"sr":16000, "y":None}
            return
        
        # Transcreve apenas os primeiros 30 segundos
        segs = transcribe_segment(tmp, language=DEFAULT_LANGUAGE)
        _TRANSCRIPTS[src] = segs
        
        # Carrega áudio apenas se necessário
        try:
            y = load_mono(tmp, sr=16000)
        except Exception:
            y = None
        _AUDIO_WAV[src] = {"sr":16000, "y": y}
        
    except Exception as e:
        print(f"⚠️ Erro no cache para {Path(src).name}: {e}")
        _TRANSCRIPTS[src] = []
        _AUDIO_WAV[src] = {"sr":16000, "y": None}
    finally:
        safe_remove(tmp)

def _density_and_keywords(src: str, a: float, b: float):
    """Calcula densidade textual (caracteres/s) e presença de keywords usando a transcrição do arquivo."""
    segs = _TRANSCRIPTS.get(src, [])
    if not segs or b<=a:
        return 0.0, 0.0
    text_acc = []
    for t, st, en in segs:
        if en <= a or st >= b:
            continue
        text_acc.append(t)
    txt = " ".join(text_acc).strip().lower()
    density = (len(txt) / max(1e-6, (b-a))) if txt else 0.0
    bonus = 0.0
    if KEYWORDS and txt:
        for kw in KEYWORDS:
            k = kw.strip().lower()
            if k and k in txt:
                bonus += KEYWORD_BONUS
    return density, bonus

def _rms_in_window(src: str, a: float, b: float):
    """RMS simples na janela [a,b] usando o áudio 16k já carregado do arquivo."""
    d = _AUDIO_WAV.get(src, {})
    y = d.get("y"); sr = d.get("sr") or 16000
    if y is None or b<=a:
        return 0.0
    i0 = max(0, int(a * sr)); i1 = min(len(y), int(b * sr))
    if i1 <= i0:
        return 0.0
    sub = y[i0:i1]
    try:
        return float(abs(sub).mean())
    except Exception:
        return 0.0

# ──────────────────────────────────────────────────────────────────────────────
# 3) Geração e escolha de candidatos (rápido)
def _pick_segments(files: List[str], target=TEASER_TARGET_SEC) -> List[Dict]:
    rprint(f"[bold cyan]→ Selecionando trechos para {target:.0f}s[/bold cyan]")
    chosen_all = []

    # OTIMIZADO: Processa TODOS os arquivos, mas com análise mais rápida
    files_to_process = files  # Processa todos os 61 arquivos
    rprint(f"[green]Processando TODOS os {len(files)} arquivos com análise otimizada[/green]")

    for i, f in enumerate(files_to_process, 1):
        rprint(f"[dim]({i:02d}/{len(files_to_process)})[/dim] analisando {Path(f).name}…")
        t0 = time.time()
        
        try:
            # OTIMIZADO: Detecção de silêncio mais rápida
            non_sil = _silencedetect_intervals(f)
            spans = _split_long(non_sil, SEG_MIN, SEG_MAX)
            # Limita candidatos por arquivo
            spans = spans[:MAX_SPANS_PER_FILE]
            
            # Prepara caches apenas se necessário
            if spans:  # Só processa se tem spans válidos
                _ensure_caches_for_file(f)

            # Pontua spans do arquivo
            cands = []
            for (a,b) in spans:
                dens, bonus = _density_and_keywords(f, a, b)
                rms = _rms_in_window(f, a, b)
                score = 0.75*dens + 0.25*rms + bonus
                cands.append({"file": f, "start": a, "end": b, "score": score})
            
            # Pega os melhores de cada arquivo
            cands.sort(key=lambda d: d["score"], reverse=True)
            chosen_all.extend(cands)
            
        except Exception as e:
            print(f"⚠️ Erro ao processar {Path(f).name}: {e}")
            # Fallback simples para este arquivo
            dur = get_duration(f) or 0.0
            if dur > 0:
                st = max(0.0, dur*0.3)
                en = min(dur, st + SEG_MAX)
                chosen_all.append({"file": f, "start": st, "end": en, "score": 0.5})
        
        # OTIMIZADO: Mostra progresso mais detalhado
        dt = time.time() - t0
        rprint(f"[dim]  spans={len(spans)} | prep={dt:.1f}s | ETA≈{dt*(len(files_to_process)-i)/60:.1f}min[/dim]")

    # Ordena globalmente por score
    chosen_all.sort(key=lambda d: d["score"], reverse=True)

    # Seleção gulosa com teto por arquivo e duração total
    chosen, total = [], 0.0
    used_per_file: Dict[str, float] = {}
    for c in chosen_all:
        dur = c["end"] - c["start"]
        if dur <= 0:
            continue
        used = used_per_file.get(c["file"], 0.0)
        if used + dur > PER_FILE_MAX_SEC:
            continue
        if total + dur > target + 5:  # Margem maior para evitar cortes
            continue
        chosen.append(c)
        used_per_file[c["file"]] = used + dur
        total += dur
        if total >= target:
            break

    if not chosen:
        # OTIMIZADO: Fallback mais inteligente - pega segmentos dos melhores arquivos
        rprint("[yellow]Usando fallback: segmentos dos melhores arquivos[/yellow]")
        # Ordena arquivos por duração (mais longos primeiro)
        files_by_duration = sorted(files_to_process, key=lambda f: get_duration(f) or 0.0, reverse=True)
        for f in files_by_duration[:10]:  # Primeiros 10 arquivos mais longos
            d = get_duration(f) or 0.0
            if d <= 0: continue
            st = max(0.0, d*0.2)
            en = min(d, st + SEG_MAX)
            chosen.append({"file": f, "start": st, "end": en, "score": 0.0})
            total += (en-st)
            if total >= target: break

    # Mantém ordem cronológica
    order = {f:i for i,f in enumerate(files)}
    chosen.sort(key=lambda c: (order[c["file"]], c["start"]))
    rprint(f"[green]Selecionados {len(chosen)} trechos — total ≈ {total:.1f}s[/green]")
    return chosen

# ──────────────────────────────────────────────────────────────────────────────
# 4) Vídeo: cortes precisos + xfade em cadeia (A/V alinhados pelo mesmo d_i)
def _make_video_segments(chosen: List[Dict]) -> List[str]:
    outs = []
    for idx, c in enumerate(chosen):
        src = c["file"]; st = c["start"]; dur = max(0.05, c["end"] - c["start"])
        dst = f"{OUTPUTS_DIR}/_teaser_v_{idx:03d}.mp4"
        safe_remove(dst)
        
        # Validação: verifica se o corte não excede a duração do arquivo
        file_duration = get_duration(src) or 0.0
        if st >= file_duration:
            print(f"⚠️ Start time {st:.2f}s >= file duration {file_duration:.2f}s, pulando {Path(src).name}")
            continue
        if st + dur > file_duration:
            dur = max(0.05, file_duration - st)
            print(f"⚠️ Ajustando duração para {dur:.2f}s (limite do arquivo)")
        
        # CORRIGIDO: -ss DEPOIS do -i para sincronização perfeita
        code, out, err = run_cmd([
            "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
            "-i", src,
            "-ss", f"{st:.3f}", "-t", f"{dur:.3f}",
            "-an",
            "-map", "0:v:0",
            "-c:v", "libx265", "-preset", V_PRESET, "-crf", str(V_CRF),
            "-pix_fmt", V_PIX,
            "-r", "30",  # Força 30fps para consistência
            "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black",  # Normaliza resolução
            "-movflags", "+faststart",
            dst
        ])
        if code != 0:
            print(f"⚠️ Erro ao cortar {Path(src).name}: {err[:200] if err else 'Erro desconhecido'}")
            # CORRIGIDO: Fallback também com -ss DEPOIS do -i
            code, out, err = run_cmd([
                "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                "-i", src,
                "-ss", f"{st:.3f}", "-t", f"{dur:.3f}",
                "-an", "-c:v", "copy",
            dst
        ])
        if code != 0:
            raise RuntimeError(f"Falha ao cortar vídeo: {Path(src).name} [{st:.2f}-{st+dur:.2f}]")
        outs.append(dst)
    return outs

def _xfade_video_chain(v_parts: List[str], out_path: str, base_xf=XFADE_BASE) -> Tuple[bool, List[float]]:
    n = len(v_parts)
    if n == 1:
        safe_remove(out_path)
        # Copia simples para arquivo único
        import shutil
        shutil.copy2(v_parts[0], out_path)
        return True, []

    # Para múltiplos arquivos, usa concat simples se xfade falhar
    try:
        cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y"]
        for p in v_parts:
            cmd += ["-i", p]

        durs = [get_duration(p) or 0.0 for p in v_parts]
        filters = [f"[{i}:v]setpts=PTS-STARTPTS[v{i}]" for i in range(n)]

        # Calcula d_i para cada junção
        d_list = []
        d0 = max(0.1, min(base_xf, durs[0]/4, durs[1]/4))  # Mais conservador
        d_list.append(d0)
        filters.append(f"[v0][v1]xfade=transition=fade:duration={d0:.6f}:offset={max(0.0,durs[0]-d0):.6f}[vx1]")
        total = durs[0] + durs[1] - d0
        
        for i in range(2, n):
            di = max(0.1, min(base_xf, durs[i-1]/4, durs[i]/4))  # Mais conservador
            d_list.append(di)
            off = max(0.0, total - di)
            filters.append(f"[vx{i-1}][v{i}]xfade=transition=fade:duration={di:.6f}:offset={off:.6f}[vx{i}]")
            total = total + durs[i] - di

        filter_complex = ";".join(filters)
        safe_remove(out_path)
        cmd += [
            "-filter_complex", filter_complex,
            "-map", f"[vx{n-1}]",
            "-c:v", "libx265", "-preset", "fast", "-crf", "23",  # Mais rápido
            "-pix_fmt", V_PIX,
            "-movflags", "+faststart",
            out_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=300)  # Timeout de 5 minutos
        if code == 0:
            return True, d_list
        else:
            print(f"⚠️ Xfade falhou, usando concat simples: {err[:200] if err else 'Erro desconhecido'}")
            
    except Exception as e:
        print(f"⚠️ Erro no xfade: {e}")

    # Fallback: concat simples sem crossfade
    return _concat_video_simple(v_parts, out_path), [0.1] * (n-1)

def _concat_video_simple(v_parts: List[str], out_path: str) -> bool:
    """Concatena vídeos sem crossfade (fallback)."""
    try:
        # Cria lista de arquivos para concat
        list_file = f"{OUTPUTS_DIR}/_concat_list.txt"
        with open(list_file, 'w') as f:
            for part in v_parts:
                f.write(f"file '{part}'\n")
        
        cmd = [
            "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
            "-f", "concat", "-safe", "0", "-i", list_file,
            "-c", "copy",
            out_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=180)
        safe_remove(list_file)
        return code == 0
        
    except Exception as e:
        print(f"⚠️ Erro no concat simples: {e}")
        return False

# ──────────────────────────────────────────────────────────────────────────────
# 5) Áudio: acrossfade usando os MESMOS d_i do vídeo (zero lead/lag)
def _mix_audio_xfade_segments(chosen: List[Dict], out_path: str, d_list: List[float]) -> bool:
    """Mistura áudio com crossfade ou concat simples."""
    try:
        files_order = []
        for c in chosen:
            if c["file"] not in files_order:
                files_order.append(c["file"])

        cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y"]
        for f in files_order: cmd += ["-i", f]

        filters, labels, dur_segs = [], [], []
        idx_file = {f:i for i,f in enumerate(files_order)}
        for i,c in enumerate(chosen):
            fi = idx_file[c["file"]]
            st = c["start"]; dur = max(0.05, c["end"] - c["start"])
            dur_segs.append(dur)
            lbl = f"[a{i}]"; labels.append(lbl)
            meta = ffprobe_streams(c["file"])
            if meta and meta.get("audio"):
                filters.append(f"[{fi}:a]atrim=start={st:.6f}:duration={dur:.6f},asetpts=PTS-STARTPTS{lbl}")
            else:
                filters.append(f"anullsrc=r={AUDIO_SR}:cl=stereo,atrim=duration={dur:.6f},asetpts=PTS-STARTPTS{lbl}")

        if len(labels) == 1:
            final = labels[0]
        else:
            # Tenta crossfade primeiro
            try:
                filters.append(f"{labels[0]}{labels[1]}acrossfade=d={d_list[0]:.6f}:c1={AUDIO_CURVE_1}:c2={AUDIO_CURVE_2}[ax1]")
                for i in range(2, len(labels)):
                    di = d_list[i-1] if i-1 < len(d_list) else 0.1
                    filters.append(f"[ax{i-1}]{labels[i]}acrossfade=d={di:.6f}:c1={AUDIO_CURVE_1}:c2={AUDIO_CURVE_2}[ax{i}]")
                final = f"[ax{len(labels)-1}]"
            except:
                # Fallback: concat simples
                final = f"{''.join(labels)}concat=n={len(labels)}:v=0:a=1[out]"
                filters.append(final)
                final = "[out]"

        filter_complex = ";".join(filters)
        safe_remove(out_path)
        cmd += [
            "-filter_complex", filter_complex,
            "-map", final,
            "-ar", str(AUDIO_SR), "-ac", str(AUDIO_CH),
            "-c:a", "aac", "-b:a", AUDIO_BR,
            out_path
        ]
        
        code, out, err = run_cmd(cmd, timeout=180)
        if code == 0:
            return True
        else:
            print(f"⚠️ Crossfade de áudio falhou, usando concat simples: {err[:200] if err else 'Erro desconhecido'}")
            return _concat_audio_simple(chosen, out_path)
            
    except Exception as e:
        print(f"⚠️ Erro no mix de áudio: {e}")
        return _concat_audio_simple(chosen, out_path)

def _concat_audio_simple(chosen: List[Dict], out_path: str) -> bool:
    """Concatena áudio sem crossfade (fallback)."""
    try:
        # Cria arquivos de áudio temporários
        temp_audios = []
        for i, c in enumerate(chosen):
            temp_audio = f"{OUTPUTS_DIR}/_temp_audio_{i:03d}.wav"
            safe_remove(temp_audio)
            
            # Validação: verifica se o corte não excede a duração do arquivo
            file_duration = get_duration(c["file"]) or 0.0
            if c["start"] >= file_duration:
                print(f"⚠️ Start time {c['start']:.2f}s >= file duration {file_duration:.2f}s, pulando áudio de {Path(c['file']).name}")
                continue
            if c["end"] > file_duration:
                print(f"⚠️ Ajustando duração de áudio para {file_duration - c['start']:.2f}s (limite do arquivo)")
                c["end"] = file_duration
            
            # CORRIGIDO: Extrai áudio com -ss DEPOIS do -i para sincronização
            code, out, err = run_cmd([
                "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                "-i", c["file"],
                "-ss", f"{c['start']:.3f}", "-t", f"{c['end'] - c['start']:.3f}",
                "-vn", "-ac", "2", "-ar", "48000",
                temp_audio
            ])
            
            if code == 0:
                temp_audios.append(temp_audio)
            else:
                # Cria áudio silencioso se falhar
                code, out, err = run_cmd([
                    "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                    "-f", "lavfi", "-i", f"anullsrc=duration={c['end'] - c['start']:.3f}",
                    "-ac", "2", "-ar", "48000",
                    temp_audio
                ])
                if code == 0:
                    temp_audios.append(temp_audio)
        
        if not temp_audios:
            return False
            
        # Concatena todos os áudios
        if len(temp_audios) == 1:
            import shutil
            shutil.copy2(temp_audios[0], out_path)
        else:
            list_file = f"{OUTPUTS_DIR}/_audio_list.txt"
            with open(list_file, 'w') as f:
                for temp in temp_audios:
                    f.write(f"file '{temp}'\n")
            
            code, out, err = run_cmd([
                "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                "-f", "concat", "-safe", "0", "-i", list_file,
                "-c:a", "aac", "-b:a", AUDIO_BR,
                out_path
            ])
            safe_remove(list_file)
            
        # Limpa arquivos temporários
        for temp in temp_audios:
            safe_remove(temp)
            
        return True
        
    except Exception as e:
        print(f"⚠️ Erro no concat de áudio: {e}")
        return False

# ──────────────────────────────────────────────────────────────────────────────
# 6) Pipeline completo
def build_teaser(sources_dir=SOURCES_DIR, out_path=f"{OUTPUTS_DIR}/teaser_final.mp4"):
    t0 = time.time()
    files = list_video_files_by_capture_time(sources_dir)
    debug_print_capture_order(files)

    if not files:
        print("⚠️ Nenhum vídeo em", sources_dir); return 1

    rprint(f"[bold]Teaser a partir de {len(files)} arquivos em[/bold] {sources_dir}")
    
    # Limpeza mais agressiva
    _purge_by_prefixes(OUTPUTS_DIR, ("_teaser_", "_temp_", "_concat_", "_audio_"))
    _log_space("(antes)")

    try:
        # 1) seleção (otimizada)
        t1 = time.time()
        chosen = _pick_segments(files, target=TEASER_TARGET_SEC)
        print(f"[timing] seleção: {time.time()-t1:.2f}s")

        if not chosen:
            print("⚠️ Nenhum segmento selecionado, usando fallback")
            # Fallback: pega segmentos simples dos primeiros arquivos
            chosen = []
            for f in files[:3]:
                dur = get_duration(f) or 0.0
                if dur > 0:
                    chosen.append({"file": f, "start": 0, "end": min(dur, 10), "score": 0.0})

        # 2) cortes de vídeo (com timeout)
        t2 = time.time()
        v_parts = _make_video_segments(chosen)
        print(f"[timing] cortes vídeo: {time.time()-t2:.2f}s"); _log_space("(após cortes)")

        # 3) xfade de vídeo (com fallback)
        t3 = time.time()
        teaser_video = f"{OUTPUTS_DIR}/_teaser_xfv.mp4"
        ok_vxf, d_list = _xfade_video_chain(v_parts, teaser_video, base_xf=XFADE_BASE)
        _purge_by_prefixes(OUTPUTS_DIR, ("_teaser_v_",))  # limpa cortes
        
        if not ok_vxf:
            print("⚠️ Xfade de vídeo falhou, tentando concat simples...")
            ok_vxf = _concat_video_simple(v_parts, teaser_video)
            d_list = [0.1] * (len(v_parts) - 1) if len(v_parts) > 1 else []
            
        if not ok_vxf:
            raise RuntimeError("Falha total no processamento de vídeo.")
            
        print(f"[timing] vídeo processado: {time.time()-t3:.2f}s"); _log_space("(após vídeo)")

        # 4) áudio (com fallback)
        t4 = time.time()
        teaser_audio = f"{OUTPUTS_DIR}/_teaser_audio.m4a"
        ok_axf = _mix_audio_xfade_segments(chosen, teaser_audio, d_list)
        
        if not ok_axf:
            print("⚠️ Mix de áudio falhou, criando áudio silencioso...")
            # Cria áudio silencioso como fallback
            dur_total = sum(c["end"] - c["start"] for c in chosen)
            code, out, err = run_cmd([
                "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                "-f", "lavfi", "-i", f"anullsrc=duration={dur_total:.3f}",
                "-ac", "2", "-ar", "48000", "-c:a", "aac", "-b:a", AUDIO_BR,
                teaser_audio
            ])
            ok_axf = (code == 0)
            
        if not ok_axf:
            raise RuntimeError("Falha total no processamento de áudio.")
            
        print(f"[timing] áudio processado: {time.time()-t4:.2f}s"); _log_space("(após áudio)")

        # 5) mux final (com timeout)
        if _free_gb() < SPACE_MARGIN_GB:
            print(f"[clean] espaço < {SPACE_MARGIN_GB} GB → limpando temporários…")
            _purge_by_prefixes(OUTPUTS_DIR, ("_plan_", "_a_tail", "_b_head"))

        safe_remove(out_path)
        t5 = time.time()
        code, out, err = run_cmd([
            "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
            "-i", teaser_video, "-i", teaser_audio,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", AUDIO_BR,
            "-movflags", "+faststart",
            out_path
        ], timeout=300)  # Timeout de 5 minutos
        
        if code != 0:
            print(f"⚠️ Mux falhou: {err[:200] if err else 'Erro desconhecido'}")
            # Fallback: copia apenas o vídeo
            import shutil
            shutil.copy2(teaser_video, out_path)
            print("⚠️ Criado teaser apenas com vídeo (sem áudio)")
        else:
            print(f"[done] Teaser pronto: {out_path}")
            
        print(f"[timing] mux: {time.time()-t5:.2f}s | total: {time.time()-t0:.2f}s")

        # Limpeza final
        safe_remove(teaser_video)
        safe_remove(teaser_audio)
        _purge_by_prefixes(OUTPUTS_DIR, ("_teaser_", "_temp_", "_concat_", "_audio_"))
        _log_space("(fim)")
        return 0
        
    except Exception as e:
        print(f"❌ Erro no build_teaser: {e}")
        # Limpeza de emergência
        _purge_by_prefixes(OUTPUTS_DIR, ("_teaser_", "_temp_", "_concat_", "_audio_"))
        return 1

# === Execute ===
ret = build_teaser(SOURCES_DIR, f"{OUTPUTS_DIR}/teaser_final.mp4")
print("Código de retorno (Teaser):", ret)