# 🗣️ Bloco 5 — Alinhamento por Texto (robusto p/ CPU, com cache, fast-path e limpeza) — WINDOWS
# 
# DEPENDÊNCIAS: Este bloco depende das funções dos Blocos 3 e 4:
# - Bloco 3: run_cmd, safe_remove, get_duration, extract_audio_segment, ffprobe_streams, ensure_same_params, _FF_BASE, _FF_NOPROMPT
# - Bloco 4: _fast_trim_copy, _concat_demuxer_copy, merge_two_j_fallback, load_mono, best_overlap_seconds
# 
# Execute os Blocos 3 e 4 antes de usar este bloco!

from typing import Optional, Tuple, List
import os, re, shutil, json
from pathlib import Path
from functools import lru_cache
from rich import print as rprint
from rapidfuzz import fuzz
from faster_whisper import WhisperModel

# ──────────────────────────────────────────────────────────────────────────────
# Contexto/dirs globais (compatíveis com os blocos 0–4) - WINDOWS
WORKSPACE_ROOT = Path(globals().get("WORKSPACE_ROOT", Path.cwd() / "workspace"))
OUTPUTS_DIR    = Path(globals().get("OUTPUTS_DIR",    WORKSPACE_ROOT / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
KEEP_TEMPS     = bool(globals().get("KEEP_TEMPS", False))

# ──────────────────────────────────────────────────────────────────────────────
# Device & modelo — CPU rápido por padrão

def _has_cuda() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return shutil.which("nvidia-smi") is not None

DEVICE       = "cuda" if _has_cuda() else "cpu"
COMPUTE_TYPE = "float16" if DEVICE == "cuda" else "int8"   # CPU → int8 (estável e rápido)
MODEL_SIZE   = "base" if DEVICE == "cpu" else "small"      # CPU usa modelo menor

# Idioma padrão (ajuste se necessário)
DEFAULT_LANGUAGE = "pt"

# Parâmetros de transcrição (rápidos para janelas curtas)
TRANSCRIBE_OPTS = dict(
    vad_filter=True,
    vad_parameters={"min_silence_duration_ms": 300},
    beam_size=1,
    best_of=1,
    condition_on_previous_text=False
)

# Verbosidade de debug (0=quiet, 1=info, 2=debug)
TEXT_DEBUG = int(globals().get("TEXT_DEBUG", 1))

rprint(f"[bold cyan]faster-whisper[/bold cyan] device={DEVICE}, model={MODEL_SIZE}, compute={COMPUTE_TYPE}, lang={DEFAULT_LANGUAGE}")

# Inicialização do modelo (com fallback de compute_type se necessário)
def _init_whisper():
    try:
        return WhisperModel(
            MODEL_SIZE,
            device=DEVICE,
            compute_type=COMPUTE_TYPE,
            cpu_threads=max(1, (os.cpu_count() or 2)//2) if DEVICE == "cpu" else 0,
            num_workers=1
        )
    except Exception as e:
        # fallback conservador
        rprint(f"[yellow]compute_type={COMPUTE_TYPE} falhou ({e}); tentando float32[/yellow]")
        return WhisperModel(
            MODEL_SIZE,
            device=DEVICE,
            compute_type="float32",
            cpu_threads=max(1, (os.cpu_count() or 2)//2) if DEVICE == "cpu" else 0,
            num_workers=1
        )

_whisper_model = _init_whisper()

# ──────────────────────────────────────────────────────────────────────────────
# Cache de transcrição baseado em fingerprint (mtime + tamanho) e assinatura do modelo

def _file_fingerprint(path: str) -> Tuple[float, int]:
    st = os.stat(path)
    return (st.st_mtime, st.st_size)

def _opts_signature(opts: dict) -> str:
    # assinatura simples das chaves relevantes (ordem estável)
    keys = sorted(opts.keys())
    return "|".join(f"{k}={opts[k]}" for k in keys)

@lru_cache(maxsize=256)
def _cached_transcribe(path: str,
                       fp: Tuple[float,int],
                       lang: str,
                       model_sig: str,
                       opts_sig: str) -> List[Tuple[str,float,float]]:
    segs, info = _whisper_model.transcribe(
        path,
        language=lang,
        **TRANSCRIBE_OPTS
    )
    out = []
    for s in segs:
        out.append((s.text.strip(), float(s.start), float(s.end)))
    return out

def transcribe_segment(audio_path: str, language: Optional[str] = None) -> List[Tuple[str,float,float]]:
    """
    Transcreve um pequeno trecho (com cache por mtime/tamanho).
    Se falhar, retorna [] para acionar o fallback por áudio.
    """
    lang = language or DEFAULT_LANGUAGE
    try:
        fp = _file_fingerprint(audio_path)
        model_sig = f"{MODEL_SIZE}|{DEVICE}|{COMPUTE_TYPE}"
        opts_sig  = _opts_signature(TRANSCRIBE_OPTS)
        segs = _cached_transcribe(audio_path, fp, lang, model_sig, opts_sig)
        if TEXT_DEBUG >= 2:
            rprint(f"[dim]Transcrito {Path(audio_path).name}: {len(segs)} segmentos[/dim]")
        return segs
    except Exception as e:
        rprint(f"[red]Transcrição falhou ({e}); usando fallback por áudio[/red]")
        return []

# ──────────────────────────────────────────────────────────────────────────────
# Normalização & mapeamento char→tempo

def _normalize_text(t: str) -> str:
    t = t.lower()
    t = re.sub(r"[^a-z0-9áàâãéêíóôõúç\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t

def _concat_text_and_map(segs: List[Tuple[str,float,float]]) -> Tuple[str, List[Tuple[int,int,float,float]]]:
    """
    Junta textos e cria mapeamento aproximado char->tempo.
    time_map: lista de (char_ini, char_fim, t_ini, t_fim).
    """
    parts, time_map = [], []
    cursor = 0
    for text, st, en in segs:
        nt = _normalize_text(text)
        if not nt:
            continue
        parts.append(nt)
        sidx = cursor
        cursor += len(nt) + 1  # +1 pelo espaço inserido
        time_map.append((sidx, cursor, st, en))
    full = " ".join(parts).strip()
    return full, time_map

def _char_to_time(idx: int, time_map: List[Tuple[int,int,float,float]]) -> float:
    for sidx, eidx, st, en in time_map:
        if sidx <= idx <= eidx:
            span = max(1, eidx - sidx)
            alpha = (idx - sidx) / span
            return float(st + alpha * (en - st))
    return float(time_map[-1][3]) if time_map else 0.0

# ──────────────────────────────────────────────────────────────────────────────
# Busca de overlap entre o fim de A e o começo de B

def _find_overlap(a_text: str, b_text: str, min_len: int = 6, min_fuzzy: int = 90) -> str:
    """
    Sobreposição textual: sufixo(A) == prefixo(B).
    1) match exato do maior L; 2) fuzzy (ratio >= min_fuzzy).
    Retorna a string do overlap (ou "").
    """
    max_len = min(len(a_text), len(b_text))
    # exato
    for L in range(max_len, min_len - 1, -1):
        if a_text[-L:] == b_text[:L]:
            return a_text[-L:]
    # fuzzy
    best = ""
    best_score = 0
    for L in range(min(30, max_len), min_len - 1, -1):
        suf = a_text[-L:]; pre = b_text[:L]
        score = fuzz.ratio(suf, pre)
        if score >= min_fuzzy and score > best_score:
            best, best_score = pre, score
            if L >= 12 and score >= 95:
                break
    return best

def _find_overlap_with_phrase(txtA: str, txtB: str, phrase: Optional[str]) -> Optional[Tuple[str,int]]:
    """
    Se 'phrase' for fornecida, tenta usar a frase como ancora:
    - normaliza a frase, procura última ocorrência em A e primeira em B.
    Retorna (overlap_str, pos_in_B_do_fim) ou None se não ajudar.
    """
    if not phrase:
        return None
    ph = _normalize_text(phrase)
    if not ph:
        return None
    iA = txtA.rfind(ph)
    iB = txtB.find(ph)
    if iA == -1 or iB == -1:
        return None
    # define overlap como a própria frase (ancora)
    return ph, iB + len(ph)

# ──────────────────────────────────────────────────────────────────────────────
# FAST-PATH helpers (stream-copy) — usam helpers dos blocos anteriores se existirem

def _try_fast_concat_pair(a_path: str, b_path: str, cut_b: float, out_path: str) -> bool:
    """
    Tenta cortar B com stream-copy e concatenar via demuxer (copy).
    Retorna True se conseguiu (zero re-encode).
    Requer ensure_same_params/ffprobe_streams do Bloco 3.
    """
    try:
        metaA = ffprobe_streams(a_path)
        metaB = ffprobe_streams(b_path)
        ok_params, reason = ensure_same_params(metaA, metaB, require_pix_fmt=True)
        if not ok_params:
            if TEXT_DEBUG >= 2:
                rprint(f"[dim]fast-path skip: {reason}[/dim]")
            return False
    except NameError:
        # se helpers não estiverem carregados, não tenta fast-path
        return False

    b_trim = (OUTPUTS_DIR / "_b_trim_txt_copy.mp4").as_posix()
    if cut_b <= 0.0:
        safe_remove(b_trim)
        code, out, err = run_cmd(["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y", "-i", b_path, "-c", "copy", b_trim])
        if code != 0:
            return False
    else:
        # usa helper do Bloco 4 se existir; senão, faz inline
        try:
            ok_trim = _fast_trim_copy(b_path, cut_b, b_trim)  # do Bloco 4
        except NameError:
            safe_remove(b_trim)
            cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                   "-ss", f"{cut_b}", "-i", b_path, "-c", "copy",
                   "-avoid_negative_ts", "make_zero", b_trim]
            code, out, err = run_cmd(cmd)
            ok_trim = (code == 0)
        if not ok_trim:
            return False

    # concat demuxer (copy)
    try:
        ok_concat = _concat_demuxer_copy([a_path, b_trim], out_path)  # do Bloco 4
    except NameError:
        lst_path = (OUTPUTS_DIR / "_concat_list_txt.txt").as_posix()
        with open(lst_path, "w", encoding="utf-8") as f:
            f.write(f"file '{a_path}'\n")
            f.write(f"file '{b_trim}'\n")
        safe_remove(out_path)
        cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
               "-f", "concat", "-safe", "0", "-i", lst_path, "-c", "copy", out_path]
        code, out, err = run_cmd(cmd)
        ok_concat = (code == 0)

    if ok_concat:
        rprint(f"[green]fast-path (texto) OK[/green] → {out_path}")
    return ok_concat

# ──────────────────────────────────────────────────────────────────────────────
# Merge textual principal

def merge_two_j_text(a_path: str,
                     b_path: str,
                     phrase: Optional[str] = None,
                     overlap: float = 1.0,
                     window_seconds: float = 6.0,   # janela maior ajuda quando há silêncio
                     exclude_tail_seconds: float = 1.0,
                     output_path: Optional[str] = None,
                     work_dir: str = OUTPUTS_DIR.as_posix()
                     ) -> int:
    """
    1) Transcreve a última janela de A e a primeira de B (idioma fixo).
    2) Busca sobreposição textual (sufixo de A == prefixo de B).
       - Se 'phrase' for fornecida, tenta usá-la como ancora.
    3) Corta B a partir do fim da sobreposição e concatena:
       - Tenta FAST PATH (stream-copy) quando parâmetros permitem;
       - Caso contrário, concat com re-encode (robusto).
    Se não houver texto/overlap suficiente, cai no fallback por ÁUDIO (Bloco 4).
    """
    assert output_path is not None
    sr = 16000
    work_dir = Path(work_dir); work_dir.mkdir(parents=True, exist_ok=True)

    a_dur = get_duration(a_path) or 0.0

    # extrai janelas (rápido: -ss antes de -i)
    a_wav = (work_dir / "_a_tail_t.wav").as_posix()
    b_wav = (work_dir / "_b_head_t.wav").as_posix()
    extract_audio_segment(a_path, a_wav, start=max(0, a_dur - window_seconds), dur=window_seconds, sr=sr)
    extract_audio_segment(b_path, b_wav, start=0, dur=window_seconds, sr=sr)

    segsA = transcribe_segment(a_wav, language=DEFAULT_LANGUAGE)
    segsB = transcribe_segment(b_wav, language=DEFAULT_LANGUAGE)

    txtA, mapA = _concat_text_and_map(segsA)
    txtB, mapB = _concat_text_and_map(segsB)

    if TEXT_DEBUG >= 2:
        rprint(f"[dim]txtA='{txtA[:80]}{'...' if len(txtA)>80 else ''}'[/dim]")
        rprint(f"[dim]txtB='{txtB[:80]}{'...' if len(txtB)>80 else ''}'[/dim]")

    if not txtA or not txtB:
        rprint("[red]Transcrição vazia em A ou B; usando fallback por áudio[/red]")
        return merge_two_j_fallback(audio_window=window_seconds, a_path=a_path, b_path=b_path,
                                    out_path=output_path, work_dir=work_dir.as_posix())

    # 1) tenta ancora por 'phrase' (se fornecida)
    ov_posB = None
    if phrase:
        anchored = _find_overlap_with_phrase(txtA, txtB, phrase)
        if anchored:
            ov_str, posB_end = anchored
            cut_rel = _char_to_time(posB_end, mapB)
            cut_rel = max(0.0, min(float(cut_rel), float(window_seconds)))
            rprint(f"[green]Âncora (phrase)[/green]: '{ov_str[:60]}{'...' if len(ov_str)>60 else ''}' → cortar {cut_rel:.2f}s")
            if _try_fast_concat_pair(a_path, b_path, cut_rel, output_path):
                if not KEEP_TEMPS:
                    for p in (a_wav, b_wav):
                        try: os.remove(p)
                        except FileNotFoundError: pass
                return 0
            # se fast-path falhar, segue para reencode textual ao final
            ov_posB = posB_end  # guarda posição, pois já mapeamos cut_rel a partir dela

    # 2) overlap textual padrão
    ov = _find_overlap(txtA, txtB, min_len=6, min_fuzzy=90)
    if not ov and ov_posB is None:
        rprint("[yellow]Sem sobreposição textual robusta; fallback por áudio[/yellow]")
        return merge_two_j_fallback(audio_window=window_seconds, a_path=a_path, b_path=b_path,
                                    out_path=output_path, work_dir=work_dir.as_posix())

    if ov_posB is None:
        pos = txtB.find(ov)
        ov_posB = pos + len(ov)

    cut_rel = _char_to_time(ov_posB, mapB)
    cut_rel = max(0.0, min(float(cut_rel), float(window_seconds)))
    rprint(f"[green]Overlap textual[/green]: cortar {cut_rel:.2f}s do início de [bold]{Path(b_path).name}[/bold]")

    # ---------- FAST PATH: tenta stream-copy ----------
    if _try_fast_concat_pair(a_path, b_path, cut_rel, output_path):
        if not KEEP_TEMPS:
            for p in (a_wav, b_wav):
                try: os.remove(p)
                except FileNotFoundError: pass
        return 0

    # ---------- fallback com re-encode (robusto) ----------
    b_trim = (work_dir / "_b_trim_txt.mp4").as_posix()
    safe_remove(b_trim)
    code, out, err = run_cmd(["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                              "-ss", f"{cut_rel}", "-i", b_path, "-c", "copy", b_trim])
    if code != 0:
        # recodifica se copy falhar (keyframes)
        code, out, err = run_cmd([
            "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
            "-ss", f"{cut_rel}", "-i", b_path,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", b_trim
        ])
        if code != 0:
            rprint("[red]Falha ao cortar B por texto; fallback por áudio[/red]")
            return merge_two_j_fallback(audio_window=window_seconds, a_path=a_path, b_path=b_path,
                                        out_path=output_path, work_dir=work_dir.as_posix())

    # concat (reencode para robustez)
    safe_remove(output_path)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
           "-i", a_path, "-i", b_trim,
           "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]",
           "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart",
           output_path]
    code, out, err = run_cmd(cmd)
    if code != 0:
        raise RuntimeError("Falha no concat final (texto)")

    if not KEEP_TEMPS:
        for p in (a_wav, b_wav, b_trim):
            try: os.remove(p)
            except FileNotFoundError: pass

    rprint(f"[green]texto(reencode) OK[/green] → {output_path}")
    return 0

# ──────────────────────────────────────────────────────────────────────────────
# Planejamento de cortes (para o Turbo do Bloco 7)

def estimate_cut_seconds(a_path: str, b_path: str, window_seconds: float = 6.0, sr: int = 16000) -> float:
    """
    Retorna quantos segundos devem ser cortados do INÍCIO de B,
    para eliminar o trecho duplicado com o final de A.
      1) TEXTO (cacheado e rápido);
      2) Fallback por ÁUDIO (GCC-PHAT do Bloco 4).
    """
    a_dur = get_duration(a_path) or 0.0
    a_wav = (OUTPUTS_DIR / "_plan_a_tail.wav").as_posix()
    b_wav = (OUTPUTS_DIR / "_plan_b_head.wav").as_posix()

    ok1 = extract_audio_segment(a_path, a_wav, start=max(0, a_dur - window_seconds), dur=window_seconds, sr=sr)
    ok2 = extract_audio_segment(b_path, b_wav, start=0, dur=window_seconds, sr=sr)
    if not (ok1 and ok2):
        return 0.0

    # (1) texto
    segsA = transcribe_segment(a_wav, language=DEFAULT_LANGUAGE)
    segsB = transcribe_segment(b_wav, language=DEFAULT_LANGUAGE)
    txtA, mapA = _concat_text_and_map(segsA)
    txtB, mapB = _concat_text_and_map(segsB)

    if txtA and txtB:
        ov = _find_overlap(txtA, txtB, min_len=6, min_fuzzy=90)
        if ov:
            pos = txtB.find(ov)
            cut_rel = _char_to_time(pos + len(ov), mapB)
            cut_rel = max(0.0, min(float(cut_rel), float(window_seconds)))
            if TEXT_DEBUG >= 2:
                rprint(f"[dim]estimate(text) → {cut_rel:.2f}s[/dim]")
            if not KEEP_TEMPS:
                for p in (a_wav, b_wav):
                    try: os.remove(p)
                    except FileNotFoundError: pass
            return cut_rel

    # (2) fallback áudio (Bloco 4)
    try:
        yA = load_mono(a_wav, sr=sr)  # do Bloco 4
        yB = load_mono(b_wav, sr=sr)  # do Bloco 4
        cut_b = best_overlap_seconds(yA, yB, sr=sr, max_shift_s=window_seconds)  # do Bloco 4
        cut_b = max(0.0, min(float(cut_b), float(window_seconds)))
        if TEXT_DEBUG >= 2:
            rprint(f"[dim]estimate(audio) → {cut_b:.2f}s[/dim]")
    except NameError:
        # se Bloco 4 não estiver carregado
        cut_b = 0.0

    if not KEEP_TEMPS:
        for p in (a_wav, b_wav):
            try: os.remove(p)
            except FileNotFoundError: pass
    return cut_b

# ──────────────────────────────────────────────────────────────────────────────
# Limpeza idempotente dos temporários do Bloco 5

AUTO_CLEAN_BLOCK5 = True  # desative para inspecionar arquivos gerados

def cleanup_block5_temps(outputs_dir: Path = OUTPUTS_DIR):
    patterns = (
        "_a_tail_t.wav", "_b_head_t.wav",
        "_plan_a_tail.wav", "_plan_b_head.wav",
        "_b_trim_txt_copy.mp4", "_concat_list_txt.txt",
        "_b_trim_txt.mp4",
    )
    removed = 0
    for pat in patterns:
        p = outputs_dir / pat
        if p.exists() and p.is_file():
            try:
                p.unlink()
                removed += 1
            except Exception:
                pass
    print(f"🧹 [Bloco 5] Limpeza: removidos={removed} em {outputs_dir}")

if AUTO_CLEAN_BLOCK5 and not KEEP_TEMPS:
    cleanup_block5_temps()
