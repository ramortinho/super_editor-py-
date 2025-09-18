# 🧪 Bloco 4 — Alinhamento por Áudio (fallback robusto, com logs e limpeza) — WINDOWS
# 
# DEPENDÊNCIAS: Este bloco depende das funções do Bloco 3:
# - run_cmd, safe_remove, get_duration, extract_audio_segment
# - ffprobe_streams, ensure_same_params
# - _FF_BASE, _FF_NOPROMPT
# 
# Execute o Bloco 3 antes de usar este bloco!

import numpy as np
from numpy.typing import NDArray
from pathlib import Path
from rich import print as rprint
import librosa

# Respeita flags globais já definidas nos blocos anteriores - WINDOWS
OUTPUTS_DIR = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
KEEP_TEMPS = bool(globals().get("KEEP_TEMPS", False))

# ──────────────────────────────────────────────────────────────────────────────
# Utils de janela e pré-ênfase

def _tukey(n: int, alpha: float = 0.25) -> NDArray:
    """Janela de Tukey para suavizar bordas."""
    if n <= 0:
        return np.array([], dtype=np.float32)
    w = np.ones(n, dtype=np.float32)
    edge = int(alpha * (n - 1) / 2.0)
    if edge > 0:
        ramp = (1 + np.cos(np.linspace(np.pi, 2*np.pi, edge, dtype=np.float32))) / 2
        w[:edge] = ramp[::-1]
        w[-edge:] = ramp
    return w

def _pre_emphasis(x: NDArray, alpha: float = 0.97) -> NDArray:
    """Pré-ênfase simples: destaca onsets de fala e melhora correlação."""
    if x.size == 0:
        return x
    y = np.empty_like(x)
    y[0] = x[0]
    y[1:] = x[1:] - alpha * x[:-1]
    return y

# ──────────────────────────────────────────────────────────────────────────────
# I/O de áudio leve (mono, sr fixo)

def load_mono(path, sr=16000) -> NDArray:
    """
    Carrega áudio mono float32 em [-1,1] no 'sr' indicado (librosa reamostra).
    """
    try:
        y, _sr = librosa.load(path, sr=sr, mono=True)
        return y.astype(np.float32, copy=False)
    except Exception:
        return np.zeros(0, dtype=np.float32)

# ──────────────────────────────────────────────────────────────────────────────
# GCC-PHAT para detecção de atraso (lag)

def _gcc_phat_lag(a: NDArray, b: NDArray, sr: int, max_shift_s: float) -> tuple[float, float]:
    """
    Retorna (lag_samples, conf) onde:
      - lag_samples > 0  → B começa 'lag' amostras após o fim de A (há duplicação em B)
      - conf ∈ [0..1]    → correlação (Pearson) no trecho sobreposto após aplicar o lag
    """
    if a.size == 0 or b.size == 0:
        return 0.0, 0.0

    # normalização e pré-ênfase
    if np.std(a) > 1e-8: a = a - float(np.mean(a))
    if np.std(b) > 1e-8: b = b - float(np.mean(b))
    a = _pre_emphasis(a); b = _pre_emphasis(b)

    # janelamento (reduz efeito de borda)
    n = min(a.size, b.size)
    if n < 64:
        return 0.0, 0.0
    win = _tukey(n, 0.25)
    a = a[-n:] * win
    b = b[:n] * win

    # FFT tamanho potência de 2
    nfft = 1
    total = a.size + b.size
    while nfft < total:
        nfft <<= 1

    A = np.fft.rfft(a, n=nfft)
    B = np.fft.rfft(b, n=nfft)
    denom = np.abs(A * np.conj(B)) + 1e-12
    R = (A * np.conj(B)) / denom
    cc = np.fft.irfft(R, n=nfft)  # correlação circular

    # reorganiza para lags negativos/positivos
    cc = np.concatenate([cc[-(n-1):], cc[:n]])
    lags = np.arange(-(n-1), 1 + (n-1))

    max_shift = int(max(1, round(max_shift_s * sr)))
    mask = (lags >= 0) & (lags <= max_shift)  # só nos interessa cortar o início de B
    if not np.any(mask):
        return 0.0, 0.0

    idx = int(np.argmax(cc[mask]))
    lag_samples = float(lags[mask][idx])

    # confiança = Pearson no overlap após o lag
    lag = int(lag_samples)
    if lag <= 0 or lag >= b.size:
        return 0.0, 0.0
    k = min(a.size, b.size - lag)
    if k < 64:
        return 0.0, 0.0
    a_seg = a[-k:]
    b_seg = b[lag:lag + k]
    a_std = np.std(a_seg); b_std = np.std(b_seg)
    if a_std < 1e-8 or b_std < 1e-8:
        conf = 0.0
    else:
        conf = float(np.corrcoef(a_seg, b_seg)[0, 1])
        conf = max(0.0, min(1.0, conf))
    return lag_samples, conf

def best_overlap_seconds(a_wav: NDArray, b_wav: NDArray, sr=16000, max_shift_s=3.0,
                         min_conf: float = 0.30) -> float:
    """
    Estima quanto do COMEÇO de B está duplicado no FINAL de A (segundos a cortar).
    Usa GCC-PHAT com verificação de confiança e evita cortes em silêncio.
    """
    # recorta janelas 3× o máximo deslocamento para estabilizar
    mx = int(max(1, round(max_shift_s * sr)))
    A = a_wav[-3*mx:] if a_wav.size > 3*mx else a_wav
    B = b_wav[:3*mx]  if b_wav.size > 3*mx else b_wav

    # silêncio? não corta
    def _rms(x): return float(np.sqrt(np.mean(x**2))) if x.size else 0.0
    if _rms(A) < 1e-4 or _rms(B) < 1e-4:
        return 0.0

    lag_samples, conf = _gcc_phat_lag(A, B, sr=sr, max_shift_s=max_shift_s)
    if lag_samples <= 0 or conf < min_conf:
        return 0.0

    cut_samples = int(np.clip(round(lag_samples), 0, len(B)))
    return float(cut_samples) / float(sr)

# ──────────────────────────────────────────────────────────────────────────────
# Helpers de I/O (dependem de Bloco 3: run_cmd, safe_remove, ffprobe_streams, ensure_same_params, _FF_BASE, _FF_NOPROMPT)

def _fast_trim_copy(src, cut_s, dst):
    """Corte INÍCIO com stream-copy (rápido; não frame-accurate)."""
    safe_remove(dst)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
           "-ss", f"{cut_s}", "-i", src, "-c", "copy",
           "-avoid_negative_ts", "make_zero", dst]
    code, out, err = run_cmd(cmd)
    return code == 0

def _concat_demuxer_copy(files, output_path):
    """Concat demuxer (cópia) para dois arquivos já compatíveis."""
    lst_path = OUTPUTS_DIR / "_concat_list_fallback.txt"
    with open(lst_path, "w", encoding="utf-8") as f:
        for p in files:
            f.write(f"file '{p}'\n")
    safe_remove(output_path)
    cmd = ["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
           "-f", "concat", "-safe", "0", "-i", lst_path.as_posix(),
           "-c", "copy", output_path]
    code, out, err = run_cmd(cmd)
    return code == 0

# ──────────────────────────────────────────────────────────────────────────────
# Fallback de mescla por áudio (usado quando o Bloco 5 não encontra sobreposição textual)

def merge_two_j_fallback(*,
                         audio_window: float = 3.0,
                         a_path: str,
                         b_path: str,
                         out_path: str,
                         work_dir: str = str(OUTPUTS_DIR)) -> int:
    """
    1) Extrai janelas curtas de áudio (fim de A, início de B).
    2) Estima corte em B por GCC-PHAT (com confiança mínima).
    3) Se parâmetros de mídia forem compatíveis, faz stream-copy (trim+concat).
       Caso contrário, reencode somente este par para finalizar.
    Retorna 0 em sucesso; lança RuntimeError em falhas críticas.
    """
    assert a_path and b_path and out_path
    sr = 16000
    work_dir = Path(work_dir); work_dir.mkdir(parents=True, exist_ok=True)

    a_dur = get_duration(a_path) or 0.0

    tmp_a_wav = work_dir / "_a_tail.wav"
    tmp_b_wav = work_dir / "_b_head.wav"
    tmp_b_trim_copy = work_dir / "_b_trim_copy.mp4"
    tmp_b_trim_reenc = work_dir / "_b_trim_reenc.mp4"

    # 1) extrai janelas (seek rápido com -ss antes do -i)
    extract_ok1 = extract_audio_segment(a_path, tmp_a_wav.as_posix(),
                                        start=max(0, a_dur - audio_window),
                                        dur=audio_window, sr=sr)
    extract_ok2 = extract_audio_segment(b_path, tmp_b_wav.as_posix(),
                                        start=0, dur=audio_window, sr=sr)

    if not (extract_ok1 and extract_ok2):
        rprint("[red]Falha ao extrair janelas de áudio; assumindo corte 0.0s[/red]")
        cut_b = 0.0
    else:
        yA = load_mono(tmp_a_wav.as_posix(), sr=sr)
        yB = load_mono(tmp_b_wav.as_posix(), sr=sr)
        cut_b = best_overlap_seconds(yA, yB, sr=sr, max_shift_s=audio_window, min_conf=0.30)

    rprint(f"[yellow]Alinhamento por áudio[/yellow]: cortar ~{cut_b:.2f}s do início de [bold]{Path(b_path).name}[/bold]")

    # 2) tenta stream-copy para este par se forem compatíveis (inclui pix_fmt)
    metaA = ffprobe_streams(a_path)
    metaB = ffprobe_streams(b_path)
    ok_params = False
    reason = "metadados ausentes"
    if metaA and metaB:
        ok_params, reason = ensure_same_params(metaA, metaB, require_pix_fmt=True)

    if ok_params:
        if cut_b <= 0.0:
            # apenas copiar B
            safe_remove(tmp_b_trim_copy.as_posix())
            code, out, err = run_cmd(["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                                      "-i", b_path, "-c", "copy", tmp_b_trim_copy.as_posix()])
            ok_trim = (code == 0)
        else:
            ok_trim = _fast_trim_copy(b_path, cut_b, tmp_b_trim_copy.as_posix())

        if ok_trim:
            ok_concat = _concat_demuxer_copy([a_path, tmp_b_trim_copy.as_posix()], out_path)
            if ok_concat:
                if not KEEP_TEMPS:
                    safe_remove(tmp_a_wav.as_posix())
                    safe_remove(tmp_b_wav.as_posix())
                    safe_remove(tmp_b_trim_copy.as_posix())
                rprint(f"[green]fallback(copy) OK[/green] → {out_path}")
                return 0
        # se copy falhar, cai no reencode logo abaixo

    else:
        rprint(f"[dim]Parâmetros incompatíveis para copy ({reason}); usando reencode pontual[/dim]")

    # 3) fallback com reencode (robusto)
    safe_remove(tmp_b_trim_reenc.as_posix())
    # primeiro tenta copy rápido; se falhar (keyframe), reencode curto
    code, out, err = run_cmd(["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                              "-ss", f"{cut_b}", "-i", b_path, "-c", "copy", tmp_b_trim_reenc.as_posix()])
    if code != 0:
        code, out, err = run_cmd(["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                                  "-ss", f"{cut_b}", "-i", b_path,
                                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                                  "-c:a", "aac", "-b:a", "192k",
                                  tmp_b_trim_reenc.as_posix()])
        if code != 0:
            raise RuntimeError("Falha ao preparar B recortado (fallback reencode)")

    safe_remove(out_path)
    code, out, err = run_cmd([
        "ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
        "-i", a_path, "-i", tmp_b_trim_reenc.as_posix(),
        "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]",
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        out_path
    ])
    if code != 0:
        # mostra parte do erro para debug
        rprint("[red]Falha no concat final (fallback)[/red]")
        print(err[:600])
        raise RuntimeError("Falha no concat final (fallback)")

    # limpeza
    if not KEEP_TEMPS:
        safe_remove(tmp_a_wav.as_posix())
        safe_remove(tmp_b_wav.as_posix())
        safe_remove(tmp_b_trim_copy.as_posix())
        safe_remove(tmp_b_trim_reenc.as_posix())

    rprint(f"[green]fallback(reencode) OK[/green] → {out_path}")
    return 0

# ──────────────────────────────────────────────────────────────────────────────
# Limpeza idempotente opcional dos temporários do Bloco 4

AUTO_CLEAN_BLOCK4 = True  # desative se quiser inspecionar os arquivos gerados

def cleanup_block4_temps(outputs_dir: Path = OUTPUTS_DIR):
    patterns = (
        "_a_tail.wav", "_b_head.wav",
        "_b_trim_copy.mp4", "_b_trim_reenc.mp4",
        "_concat_list_fallback.txt",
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
    print(f"🧹 [Bloco 4] Limpeza: removidos={removed} em {outputs_dir}")

if AUTO_CLEAN_BLOCK4 and not KEEP_TEMPS:
    cleanup_block4_temps()
