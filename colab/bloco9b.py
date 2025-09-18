# 🧨 Bloco 9.B — Teaser LLM-ONLY (ritmo 4x4), cortes secos, micro-fades e ETA — WINDOWS
# PRE: Blocos 3/5/7 (utils/ffmpeg/transcrição)
# REQ: OPENAI_API_KEY (OPENAI_MODEL opcional)
# 
# DEPENDÊNCIAS: Este bloco depende das funções dos Blocos 3, 4, 5, 7 e 8:
# - Bloco 3: run_cmd, safe_remove, get_duration, extract_audio_segment, ffprobe_streams, _FF_BASE, _FF_NOPROMPT, list_video_files_by_capture_time, debug_print_capture_order
# - Bloco 4: load_mono (funções de áudio)
# - Bloco 5: transcribe_segment, DEFAULT_LANGUAGE (funções de transcrição)
# - Bloco 7: merge_all_sources_turbo (funções de processamento)
# - Bloco 8: (funções de filtro por resolução)
# 
# Execute os Blocos 3, 4, 5, 7 e 8 antes de usar este bloco!

import os, json, time, shutil, re, sys, math, subprocess
from pathlib import Path
from typing import List, Tuple, Dict
from rich import print as rprint

# ── Configs (foco musical 4x4) ───────────────────────────────────────────────

# Max files for test (0 = all files)
MAX_FILES_FOR_TEST          = 0

# Teaser duração mínima (aumentado para contemplar mais conteúdo)
TEASER_MIN_SEC              = 180  # 3 minutos para contemplar melhor o todo

# Teaser duração máxima suave
TEASER_SOFT_MAX_SEC         = 240

# Segmento duração mínima
SEG_MIN                     = 5.0

# Segmento duração máxima absoluta
SEG_ABS_MAX                 = 20.0

# Diálogo min e max duração
DIALOGUE_MIN, DIALOGUE_MAX  = 5.0, 15.0

# Broll min e max duração
BROLL_MIN,    BROLL_MAX     = 4.0, 8.0

# Reação min e max duração
REACTION_MIN, REACTION_MAX  = 4.0, 8.0

# Duração máxima por arquivo
PER_FILE_MAX_SEC            = 30

# Mínimo de clipes requeridos (ajustado para novas durações)
MIN_CLIPS_REQUIRED          = 25  # Com segmentos de 5-15s, precisa de mais clipes para 180s

# Máximo de clipes finais (ajustado para novas durações)
MAX_CLIPS_FINAL             = 35  # Com segmentos menores, pode ter mais clipes

# Máximo de segmentos por arquivo final (ajustado para novas durações)
MAX_SEGMENTS_PER_FILE_FINAL = 5  # Com segmentos menores, pode ter mais por arquivo

# Mínimo de gap entre segmentos do mesmo arquivo
MIN_GAP_SAME_FILE           = 5.0

# Máximo de span de merge
MERGE_MAX_SPAN              = 10.0
NO_ABA_WITHIN_S             = 3.5

# Taxa máxima de switch
MAX_SWITCH_RATE             = 0.60

# Máximo de linhas por arquivo
MAX_LINES_PER_FILE          = 120

# Máximo de caracteres por arquivo
MAX_CHARS_PER_FILE          = 9000
MAX_TOTAL_CHARS             = 120_000

# Modo de transição de vídeo
VIDEO_TRANSITION_MODE       = "cut"   # mantido para compat, mas só usamos cut

# Fade de áudio em ms
AUDIO_FADE_MS               = 40

# Audio sr, ch e br
AUDIO_SR, AUDIO_CH, AUDIO_BR= 48000, 2, "192k"

# CORRIGIDO: Desabilita NVENC por problemas de compatibilidade
NVENC_USABLE                = False  # Forçado para False devido a problemas de driver
V_PIX                       = "yuv420p"
V_CODEC, V_PRESET, V_EXTRA = "libx265", "ultrafast", ["-crf","20", "-x265-params", "level-idc=180"]

# Verifica compatibilidade de encoders disponíveis
def _check_encoder_compatibility():
    """Verifica quais encoders estão disponíveis no sistema"""
    available_encoders = []
    test_encoders = [
        ("libx265", "ultrafast", ["-crf", "23", "-x265-params", "level-idc=180"]),
        ("libx265", "fast", ["-crf", "25", "-x265-params", "level-idc=180"]),
        ("libx265", "medium", ["-crf", "28", "-x265-params", "level-idc=180"]),
        ("h264_nvenc", "p5", ["-b:v", "0", "-cq", "23"]),
        ("h264_qsv", "fast", ["-b:v", "0", "-cq", "23"])
    ]
    
    for codec, preset, extra in test_encoders:
        cmd = ["ffmpeg", "-f", "lavfi", "-i", "testsrc=duration=1:size=320x240:rate=1", 
               "-c:v", codec, "-preset", preset, *extra, "-f", "null", "-"]
        code, out, err = run_cmd(cmd)
        if code == 0:
            available_encoders.append((codec, preset, extra))
            print(f"[info] Encoder {codec} disponível")
        else:
            print(f"[info] Encoder {codec} não disponível")
    
    return available_encoders

# Verifica encoders disponíveis
_AVAILABLE_ENCODERS = _check_encoder_compatibility()
if not _AVAILABLE_ENCODERS:
    print("[warning] Nenhum encoder de vídeo disponível! Usando libx265 como fallback.")
    _AVAILABLE_ENCODERS = [("libx265", "ultrafast", ["-crf", "23", "-x265-params", "level-idc=180"])]

SPACE_MARGIN_GB             = 3.0
OPENAI_MODEL                = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
LLM_RETRIES                 = 2

# Respeita diretórios globais definidos antes - WINDOWS
SOURCES_DIR = Path(globals().get("SOURCES_DIR", Path.cwd() / "workspace" / "sources"))
OUTPUTS_DIR = Path(globals().get("OUTPUTS_DIR", Path.cwd() / "workspace" / "outputs"))
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

if "list_video_files_by_capture_time" not in globals():
    def list_video_files_by_capture_time(sources_dir: str):
        return list_video_files_by_mtime(sources_dir)
if "debug_print_capture_order" not in globals():
    def debug_print_capture_order(files: List[str], k: int = 10):
        print("[order] primeiros arquivos (fallback por mtime):")
        for p in files[:k]: print(" -", Path(p).name)

# ── Util ─────────────────────────────────────────────────────────────────────
def _free_gb(path=None):
    if path is None:
        path = Path.cwd()  # Usa diretório atual no Windows
    try: st=shutil.disk_usage(path); return st.free/(1024**3)
    except: return 0.0
def _log_space(msg=""): print(f"[disk] livre≈{_free_gb():.1f} GB {msg}")
def _purge_by_prefixes(folder, prefixes):
    freed = 0
    for e in list(os.scandir(folder)):
        if e.is_file() and any(e.name.startswith(px) for px in prefixes):
            try: size=os.path.getsize(e.path)
            except: size=0
            safe_remove(e.path); freed += size
    if freed: print(f"[clean] removidos ~{freed/1024/1024:.1f} MB em {folder}")
def _fmt_hms(sec: float) -> str:
    sec = max(0.0, float(sec)); m = int((sec%3600)//60); s = int(sec%60); h=int(sec//3600)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

class ETA:
    def __init__(self, total_units:int, label:str):
        self.t0=time.time(); self.total=max(1,int(total_units)); self.done=0; self.label=label
        print(f"[{self.label}] 0/{self.total} (0%) | ETA --:-- | elapsed 00:00")
    def tick(self, n_inc:int=1, extra:str=""):
        self.done=min(self.total,self.done+n_inc); elapsed=time.time()-self.t0
        rate=self.done/elapsed if elapsed>0 else 0; remain=(self.total-self.done)/rate if rate>0 else 0
        print(f"[{self.label}] {self.done}/{self.total} ({100.0*self.done/self.total:4.1f}%) | ETA {_fmt_hms(remain)} | elapsed {_fmt_hms(elapsed)} {extra}")

def _parse_out_time(s:str)->float:
    if s.startswith("out_time_ms="):
        try: return float(s.split("=",1)[1])/1_000_000.0
        except: return 0.0
    if s.startswith("out_time="):
        try: hh,mm,ss = s.split("=",1)[1].strip().split(":"); return int(hh)*3600+int(mm)*60+float(ss)
        except: return 0.0
    return 0.0
def _try_parse_speed(s):
    try: return float(s[:-1]) if s and s.endswith("x") else float(s)
    except: return 1.0
def run_ffmpeg_with_progress(cmd_args:list, total_duration:float, step_label:str, print_every:float=1.0)->int:
    args=list(cmd_args)+["-progress","pipe:2"]
    p=subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    last_print=0; out_time=0.0; speed=None
    while True:
        line=p.stderr.readline()
        if not line:
            if p.poll() is not None: break
            time.sleep(0.05); continue
        line=line.strip()
        if line.startswith("out_time"): out_time=max(out_time,_parse_out_time(line))
        elif line.startswith("speed="): speed=line.split("=",1)[1].strip()
        now=time.time()
        if now-last_print>=print_every:
            done=min(1.0,out_time/max(0.001,total_duration))
            eta=(total_duration-out_time)/max(0.01,_try_parse_speed(speed)) if speed else (total_duration-out_time)
            print(f"[{step_label}] {done*100:5.1f}% | out_time={out_time:7.2f}s | ETA≈{_fmt_hms(eta)} | speed={speed or '-'}")
            last_print=now
    p.communicate(); return p.returncode

# ── Transcrição cache ────────────────────────────────────────────────────────
_TRANSCRIPTS: Dict[str, List[Tuple[str, float, float]]] = {}
def _ensure_transcript_for_file(src: str):
    if src in _TRANSCRIPTS: return
    tmp=f"{OUTPUTS_DIR}/_llm_cache.wav"; safe_remove(tmp)
    print(f"[transcribe] preparando áudio 16k para {Path(src).name}…")
    if not extract_audio_segment(src,tmp,start=None,dur=None,sr=16000):
        _TRANSCRIPTS[src]=[]; print(f"[transcribe] (falhou) {Path(src).name}"); return
    print(f"[transcribe] transcrevendo {Path(src).name}…")
    segs = transcribe_segment(tmp, language=DEFAULT_LANGUAGE)  # [(text,start,end)]
    _TRANSCRIPTS[src]=segs or []; safe_remove(tmp)
    print(f"[transcribe] ok {Path(src).name} | segs={len(_TRANSCRIPTS[src])}")

def _compact_transcript_for_llm(src: str) -> str:
    segs=_TRANSCRIPTS.get(src,[]); lines=[]
    def _hhmmss(x: float)->str:
        x=max(0.0,float(x)); h=int(x//3600); m=int((x%3600)//60); s=x%60
        return f"{h:02d}:{m:02d}:{s:06.3f}" if h else f"{m:02d}:{s:06.3f}"
    for t,st,en in segs:
        t=(t or "").strip()
        if t: lines.append(f"{_hhmmss(st)}–{_hhmmss(en)}  {t}")
    if len(lines)>MAX_LINES_PER_FILE: lines=lines[:MAX_LINES_PER_FILE]
    out="\n".join(lines)
    if len(out)>MAX_CHARS_PER_FILE: out=out[:MAX_CHARS_PER_FILE]+"\n…"
    return out if lines else "(sem transcrição — use como b-roll/reações)"

# ── LLM (plano) ─────────────────────────────────────────────────────────────
def _safe_json_extract(txt:str)->dict:
    try: return json.loads(txt)
    except Exception:
        s=txt.find("{"); e=txt.rfind("}")
        if s>=0 and e>=0:
            try: return json.loads(txt[s:e+1])
            except Exception: pass
    m=re.search(r'"clips"\s*:\s*(\[[\s\S]*?\])',txt)
    if m:
        try: return {"clips": json.loads(m.group(1))}
        except Exception: pass
    return {"clips":[]}

def _call_llm_make_plan(files: List[str], target_mid=120):
    try:
        from openai import OpenAI
    except Exception:
        subprocess.run([sys.executable,"-m","pip","install","-q","openai"], check=False)
        from openai import OpenAI
    if not os.getenv("OPENAI_API_KEY"): raise RuntimeError("Defina OPENAI_API_KEY")

    client=OpenAI()
    docs, meta_lines, total_chars = [], [], 0
    for i,f in enumerate(files,1):
        _ensure_transcript_for_file(f); bn=Path(f).name; dur=get_duration(f) or 0.0
        compact=_compact_transcript_for_llm(f); segs=_TRANSCRIPTS.get(f,[])
        line=f"# {i:02d}. {bn}\n{compact}"
        if MAX_TOTAL_CHARS and total_chars+len(line)>MAX_TOTAL_CHARS: break
        docs.append(line); total_chars+=len(line)
        meta_lines.append(f"- {bn} | dur≈{dur:.1f}s | linhas_tx={len(segs)}")
    basenames_list="\n".join(f"- {Path(f).name}" for f in files)
    user_prompt=("### META POR ARQUIVO\n"+ "\n".join(meta_lines) +
                 "\n\n### ARQUIVOS TRANSCRITOS\n"+ "\n\n".join(docs) +
                 "\n\n### REGRAS\n"+
                 f"- Alvos por tipo: diálogo {DIALOGUE_MIN}–{DIALOGUE_MAX}s; b-roll {BROLL_MIN}–{BROLL_MAX}s; reaction {REACTION_MIN}–{REACTION_MAX}s.\n"
                 f"- Use EXATAMENTE um dos nomes de arquivo:\n{basenames_list}\n"
                 "- Arquivos sem transcrição: priorize como B-ROLL/reações.\n"
                 "- Responda SOMENTE JSON: {\"clips\":[{\"file\":\"<basename>\",\"start\":<seg>,\"end\":<seg>,\"kind\":\"dialogue|broll|reaction|ambient\",\"beat\":\"hook|setup|rise|payoff|button\",\"reason\":\"...\"}], \"notes\":\"...\"}\n"
                 "- Ordene já na ordem final; evite A–B–A curto e repetição.\n"
                 "- Evite microcortes; privilegie frases completas.\n"
                 f"- DURAÇÃO ALVO: {TEASER_MIN_SEC} segundos (mínimo). Com segmentos de {DIALOGUE_MIN}-{DIALOGUE_MAX}s, você precisará de pelo menos {int(TEASER_MIN_SEC/DIALOGUE_MAX)} clipes.\n"
                 f"- Retorne no mínimo {MIN_CLIPS_REQUIRED} clipes, mas prefira {int(TEASER_MIN_SEC/DIALOGUE_MAX)} clipes para atingir a duração alvo.\n")
    system_msg=("Você é um editor sênior. Monte um teaser com arco (Hook→Setup→Escalada→Payoff→Button) e ritmo musical 4×4 (média 5–10s por plano).")

    raw_text=""; obj={"clips":[]}
    def _t1():
        return client.chat.completions.create(
            model=OPENAI_MODEL, response_format={"type":"json_object"},
            messages=[{"role":"system","content":system_msg},{"role":"user","content":user_prompt}],
        ).choices[0].message.content or "{}"
    def _t2():
        schema={"type":"object","properties":{"clips":{"type":"array","items":{"type":"object","properties":{
            "file":{"type":"string"},"start":{"type":"number"},"end":{"type":"number"},
            "kind":{"type":"string"},"beat":{"type":"string"},"reason":{"type":"string"}}, "required":["file","start","end"]}},
            "notes":{"type":"string"}}, "required":["clips"]}
        r=client.responses.create(model=OPENAI_MODEL,
            response_format={"type":"json_schema","json_schema":{"name":"teaserPlan","schema":schema}},
            input=[{"role":"system","content":system_msg},{"role":"user","content":user_prompt}],)
        txt=getattr(r,"output_text",None) or (json.dumps(r.output,ensure_ascii=False) if getattr(r,"output",None) else None)
        return txt or "{}"
    tries=[_t1,_t2,_t1]
    for i,fn in enumerate(tries,1):
        try:
            raw_text=fn(); obj=_safe_json_extract(raw_text)
            if obj.get("clips"): break
        except Exception as e: print(f"[LLM] tentativa {i} falhou:",e)

    prompt_path=str(Path(OUTPUTS_DIR)/"teaser_llm_prompt.txt")
    with open(prompt_path,"w",encoding="utf-8") as f: f.write(user_prompt)
    resp_path=str(Path(OUTPUTS_DIR)/"teaser_llm_raw.txt")
    with open(resp_path,"w",encoding="utf-8") as f: f.write(raw_text or "")

    # map → paths
    clips=obj.get("clips",[]); cleaned=[]
    m={Path(f).name:f for f in files}
    for it in clips:
        bn=(it.get("file") or "").strip()
        if not bn or bn not in m: continue
        try: st=float(it.get("start",0.0)); en=float(it.get("end",0.0))
        except: continue
        if en<=st: continue
        cleaned.append({"file":m[bn],"start":max(0.0,st),"end":en,
                        "kind":(it.get("kind") or "").strip().lower(),
                        "beat":(it.get("beat") or "").strip().lower(),
                        "reason":it.get("reason","")})
    try:
        notes=obj.get("notes","")
        if notes: open(f"{OUTPUTS_DIR}/teaser_llm_notes.txt","w",encoding="utf-8").write(notes)
    except: pass
    return cleaned, prompt_path, resp_path

# ── Saneamento: detecção de fala + clamping + snap de diálogo ───────────────
def _speech_overlap_seconds(src:str, st:float, en:float)->float:
    tot=0.0
    for txt,a,b in _TRANSCRIPTS.get(src,[]):
        if not txt: continue
        lo=max(st,a); hi=min(en,b)
        if hi>lo: tot += (hi-lo)
    return tot

def _infer_kind(src:str, st:float, en:float, given:str)->str:
    g=(given or "").lower().strip()
    if g in ("dialogue","broll","reaction","ambient"): return g
    ov = _speech_overlap_seconds(src, st, en)
    if ov >= 1.0: return "dialogue"
    if ov >= 0.2: return "ambient"
    return "broll"

def _apply_kind_clamp(st: float, en: float, kind: str, dur_file: float)->Tuple[float,float]:
    if en<=st: return st,en
    lo,hi = (DIALOGUE_MIN,DIALOGUE_MAX) if kind=="dialogue" else \
            (BROLL_MIN,BROLL_MAX) if kind=="broll" else \
            (REACTION_MIN,REACTION_MAX) if kind=="reaction" else (5.0,10.0)
    dur=en-st
    if dur<lo: en=min(st+lo, dur_file)
    elif dur>hi: en=min(st+hi, dur_file)
    if en-st<SEG_MIN: en=min(st+SEG_MIN, dur_file)
    if en-st>SEG_ABS_MAX: en=min(st+SEG_ABS_MAX, dur_file)
    return st,en

def _snap_dialogue_end_to_tx(src:str, st:float, en:float, dur_file:float, tail_pad:float=0.12)->Tuple[float,float]:
    # estende o fim do clipe até o fim da última fala que toca [st,en]
    tx=_TRANSCRIPTS.get(src,[])
    last_end=None
    for txt,a,b in tx:
        if not txt: continue
        if b<st: continue
        if a>en+0.5: break
        if b>st and a<en+0.5: last_end = b if (last_end is None or b>last_end) else last_end
    if last_end is None: return st,en
    new_en=min(dur_file, max(en, last_end+tail_pad))
    return st,new_en

def _sanitize_plan_anti_whiplash(plan: List[Dict], files_ordered: List[str])->List[Dict]:
    if not plan: return []
    order={f:i for i,f in enumerate(files_ordered)}
    per_file={}; temp=[]
    for c in plan:
        f=c["file"]; dur_file=get_duration(f) or 0.0
        st=max(0.0,float(c["start"])); en=min(float(c["end"]), dur_file)
        if en<=st: continue
        kind=_infer_kind(f, st, en, c.get("kind",""))
        st,en=_apply_kind_clamp(st,en,kind,dur_file)
        if kind=="dialogue":  # evitar cortar palavra
            st,en=_snap_dialogue_end_to_tx(f,st,en,dur_file)
            st,en=_apply_kind_clamp(st,en,kind,dur_file)  # revalida teto
        if en<=st: continue

        used=per_file.get(f,0.0); dur=en-st
        if used+dur>PER_FILE_MAX_SEC:
            remain=PER_FILE_MAX_SEC-used
            if remain>=SEG_MIN:
                en=st+min(remain, min(SEG_ABS_MAX, max(SEG_MIN,dur)))
                dur=en-st
            else: continue
        per_file[f]=used+dur
        temp.append({"file":f,"start":st,"end":en,"kind":kind,
                     "beat":(c.get("beat") or ""), "reason":c.get("reason","")})
    # ordena
    temp.sort(key=lambda c:(order.get(c["file"],1e9), c["start"]))
    # merge vizinhos muito próximos
    merged=[]
    for seg in temp:
        if not merged: merged.append(seg); continue
        last=merged[-1]
        if seg["file"]==last["file"] and seg["start"]-last["end"]<MIN_GAP_SAME_FILE:
            new=dict(last); new["end"]=min(last["start"]+MERGE_MAX_SPAN, max(last["end"], seg["end"]))
            merged[-1]=new
        else: merged.append(seg)
    # remove A–B–A curto
    def _is_aba(i):
        if i<2: return False
        a1,b,a2=merged[i-2],merged[i-1],merged[i]
        if a1["file"]!=a2["file"] or a1["file"]==b["file"]: return False
        return (a2["end"]-a1["start"]) <= NO_ABA_WITHIN_S + (a1["end"]-a1["start"]) + (b["end"]-b["start"])
    i=2
    while i<len(merged):
        if _is_aba(i): del merged[i-1]; i=max(2,i-1)
        else: i+=1
    # limitar troca excessiva
    trans=[merged[i]["file"]!=merged[i-1]["file"] for i in range(1,len(merged))]
    allowed=math.floor(MAX_SWITCH_RATE*max(0,len(merged)-1))
    if sum(trans)>allowed:
        j=1
        while sum(trans)>allowed and j<len(merged)-1:
            if merged[j]["file"]!=merged[j-1]["file"]:
                dL=merged[j-1]["end"]-merged[j-1]["start"]; dR=merged[j]["end"]-merged[j]["start"]
                del merged[j if dR<dL else (j-1)]
                trans=[merged[k]["file"]!=merged[k-1]["file"] for k in range(1,len(merged))]
                j=max(1,j-1)
            else: j+=1
    # max por arquivo
    by_file={}
    for s in merged: by_file.setdefault(s["file"],[]).append(s)
    merged2=[]
    for f,lst in by_file.items():
        lst.sort(key=lambda x:x["start"]); merged2.extend(lst[:MAX_SEGMENTS_PER_FILE_FINAL])
    merged2.sort(key=lambda c:(order.get(c["file"],1e9), c["start"]))
    if len(merged2)>MAX_CLIPS_FINAL: merged2=merged2[:MAX_CLIPS_FINAL]

    total=sum(s["end"]-s["start"] for s in merged2)
    print(f"[plan] duração pós-saneamento ≈ {total:.1f}s (piso={TEASER_MIN_SEC}s)")
    for s in merged2:
        print(f" - {Path(s['file']).name:24s} {s['start']:.2f}–{s['end']:.2f} ({s['end']-s['start']:.2f}s) kind={s.get('kind','')}")
    return merged2

# ── Padding (esticar) & filler (b-roll 5–7s) ─────────────────────────────────
def _pad_to_min_duration(chosen: List[Dict], min_target: float)->List[Dict]:
    total=sum(s["end"]-s["start"] for s in chosen)
    if total>=min_target or not chosen: return chosen
    order_by_file={}
    for s in chosen: order_by_file.setdefault(s["file"],[]).append(s)
    for lst in order_by_file.values(): lst.sort(key=lambda x:x["start"])
    remain=min_target-total
    passes=3
    for _ in range(passes):
        if remain<=0: break
        per_clip_add=max(0.5, min(2.0, remain/max(1,len(chosen))))
        for s in chosen:
            if remain<=0: break
            f=s["file"]; dur_file=get_duration(f) or 0.0; lst=order_by_file[f]; i=lst.index(s)
            next_start=dur_file
            if i+1<len(lst): next_start=max(s["end"], lst[i+1]["start"]-MIN_GAP_SAME_FILE)
            kind=(s.get("kind") or "").lower()
            hi = DIALOGUE_MAX if kind=="dialogue" else BROLL_MAX if kind=="broll" else REACTION_MAX if kind=="reaction" else 10.0
            new_end=min(s["end"]+per_clip_add, dur_file, next_start, s["start"]+hi, s["start"]+SEG_ABS_MAX)
            if kind=="dialogue":  # não cortar palavra
                _,new_end=_snap_dialogue_end_to_tx(f,s["start"],new_end,dur_file)
                new_end=min(new_end, s["start"]+hi, dur_file, next_start)
            gain=max(0.0,new_end-s["end"])
            if gain>0.0: s["end"]=new_end; remain-=gain
    return chosen

def _auto_fill_broll(chosen: List[Dict], files_ordered: List[str], min_target: float)->List[Dict]:
    total=sum(s["end"]-s["start"] for s in chosen)
    if total>=min_target: return chosen
    order={f:i for i,f in enumerate(files_ordered)}
    by_file={}
    for s in chosen: by_file.setdefault(s["file"],[]).append(s)
    for v in by_file.values(): v.sort(key=lambda x:x["start"])
    candidates=[]
    for f in files_ordered:
        dur=get_duration(f) or 0.0
        if dur<12.0: continue
        segs=by_file.get(f,[])
        if len(segs)>=MAX_SEGMENTS_PER_FILE_FINAL: continue
        # janela central 5–7s
        span=6.0
        start=max(0.0,(dur/2.0)-span/2); end=min(dur,start+span)
        ok=True
        for s in segs:
            if not (end <= s["start"]-MIN_GAP_SAME_FILE or start >= s["end"]+MIN_GAP_SAME_FILE):
                ok=False; break
        if ok:
            candidates.append({"file":f,"start":start,"end":end,"kind":"broll","beat":"rise","reason":"auto-fill broll"})
    candidates.sort(key=lambda c:order.get(c["file"],1e9))
    i=0
    while total<min_target and i<len(candidates):
        s=candidates[i]; used=sum(x["end"]-x["start"] for x in by_file.get(s["file"],[]))
        if used+(s["end"]-s["start"])<=PER_FILE_MAX_SEC:
            chosen.append(s); by_file.setdefault(s["file"],[]).append(s); total+=(s["end"]-s["start"])
        i+=1
    chosen.sort(key=lambda c:(order.get(c["file"],1e9), c["start"]))
    return chosen

# ── Áudio: concat + micro-fades (sem overlap) + apad/atrim para casar ───────
def _mix_audio_concat_microfades(chosen: List[Dict], out_path: str, target_duration: float)->bool:
    if not chosen: return False
    files_order=[]
    for c in chosen:
        if c["file"] not in files_order: files_order.append(c["file"])
    cmd=["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y"]
    for f in files_order: cmd+=["-i", f]
    filters=[]; labels=[]; idx={f:i for i,f in enumerate(files_order)}
    fade_s=max(0.0,float(AUDIO_FADE_MS)/1000.0)
    for i,c in enumerate(chosen):
        fi=idx[c["file"]]; st=float(c["start"]); dur=max(0.05,float(c["end"])-float(c["start"]))
        
        # Verifica duração do arquivo para evitar cortes além do limite
        file_duration = get_duration(c["file"]) or 0.0
        if st >= file_duration:
            print(f"[warning] Start time {st:.2f}s >= file duration {file_duration:.2f}s, pulando áudio de {Path(c['file']).name}")
            continue
        if st + dur > file_duration:
            dur = max(0.05, file_duration - st)
            print(f"[warning] Ajustando duração de áudio para {dur:.2f}s (limite do arquivo)")
        
        base=f"[{fi}:a]atrim=start={st:.6f}:end={st+dur:.6f},asetpts=PTS-STARTPTS,aresample={AUDIO_SR},aformat=channel_layouts=stereo[a{i}b]"
        fin=min(fade_s,dur/4.0); fout=min(fade_s,dur/4.0)
        filters.append(base)
        filters.append(f"[a{i}b]afade=t=in:st=0:d={fin:.6f},afade=t=out:st={max(0.0,dur-fout):.6f}:d={fout:.6f}[a{i}]")
        labels.append(f"[a{i}]")
    filters.append("".join(labels)+f"concat=n={len(labels)}:v=0:a=1[aout]")
    
    # ADICIONADO: Fade out final no áudio para corresponder ao vídeo
    filters.append(f"[aout]apad,atrim=duration={max(0.01,target_duration):.6f},afade=t=out:st={max(0.01,target_duration-1.0):.6f}:d=1.0[afinal]")
    
    safe_remove(out_path)
    rc=run_ffmpeg_with_progress(cmd+[
        "-filter_complex",";".join(filters), "-map","[afinal]",
        "-ar",str(AUDIO_SR), "-ac",str(AUDIO_CH), "-c:a","aac","-b:a",AUDIO_BR, out_path
    ], total_duration=max(0.01,target_duration), step_label="mix áudio", print_every=1.0)
    return rc==0

# ── Vídeo helpers ───────────────────────────────────────────────────────────
def _make_video_segments(chosen: List[Dict])->List[str]:
    outs=[]; per=[]; eta=ETA(len(chosen),"cortes de vídeo")
    for idx,c in enumerate(chosen,1):
        t0=time.time(); src=c["file"]; st=c["start"]; dur=max(0.05,c["end"]-c["start"])
        
        # Verifica duração do arquivo para evitar cortes além do limite
        file_duration = get_duration(src) or 0.0
        if st >= file_duration:
            print(f"[warning] Start time {st:.2f}s >= file duration {file_duration:.2f}s, pulando {Path(src).name}")
            continue
        if st + dur > file_duration:
            dur = max(0.05, file_duration - st)
            print(f"[warning] Ajustando duração para {dur:.2f}s (limite do arquivo)")
        
        dst=f"{OUTPUTS_DIR}/_teaser_v_{idx-1:03d}.mp4"; safe_remove(dst)
        
        # CORRIGIDO: Usa encoders disponíveis no sistema
        encoders_to_try = _AVAILABLE_ENCODERS if _AVAILABLE_ENCODERS else [
            ("libx265", "ultrafast", ["-crf", "23", "-x265-params", "level-idc=180"])
        ]
        
        success = False
        for codec, preset, extra in encoders_to_try:
            # ADICIONADO: Fade out para black no último vídeo
            is_last_video = (idx == len(chosen))
            if is_last_video:
                # Fade out dentro da duração original (não adiciona tempo extra)
                fade_duration = min(1.0, dur * 0.1)  # 10% da duração ou 1s, o que for menor
                cmd=["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                     "-i", src, "-ss", f"{st:.6f}", "-t", f"{dur:.6f}",
                     "-an","-map","0:v:0","-c:v",codec,"-preset",preset,*extra,"-pix_fmt",V_PIX,
                     "-vf",f"fade=t=out:st={dur-fade_duration:.2f}:d={fade_duration:.2f}:color=black",
                     "-movflags","+faststart", dst]
            else:
                cmd=["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y",
                     "-i", src, "-ss", f"{st:.6f}", "-t", f"{dur:.6f}",
                     "-an","-map","0:v:0","-c:v",codec,"-preset",preset,*extra,"-pix_fmt",V_PIX,"-movflags","+faststart", dst]
            
            code, out, err = run_cmd(cmd)
            if code == 0:
                success = True
                if is_last_video:
                    print(f"[info] Fade out para black adicionado ao último vídeo")
                break
            else:
                print(f"[warning] Encoder {codec} falhou, tentando próximo...")
                safe_remove(dst)
        
        dt=time.time()-t0; per.append(dt); avg=sum(per)/len(per); remain=avg*(len(chosen)-idx)
        eta.tick(extra=f"→ {Path(src).name} [{st:.2f}-{st+dur:.2f}] ~{dt:.1f}s | ETA≈{_fmt_hms(remain)}")
        
        if not success: 
            print(f"[error] Todos os encoders falharam para {Path(src).name}")
            raise RuntimeError(f"Falha ao cortar vídeo: {Path(src).name} [{st:.2f}-{st+dur:.2f}]")
        outs.append(dst)
    return outs

def _concat_video_copy(parts: List[str], out_path: str)->bool:
    lst=f"{OUTPUTS_DIR}/_teaser_v_list.txt"
    with open(lst,"w",encoding="utf-8") as f:
        for p in parts: f.write(f"file '{p}'\n")
    safe_remove(out_path)
    code, out, err = run_cmd(["ffmpeg", *_FF_BASE, *_FF_NOPROMPT, "-y", "-f","concat","-safe","0","-i",lst,"-c","copy",out_path])
    safe_remove(lst); return code==0

# ── Pipeline ────────────────────────────────────────────────────────────────
def build_teaser_llm(sources_dir=SOURCES_DIR, out_path=f"{OUTPUTS_DIR}/teaser_final_llm.mp4"):
    t0=time.time()
    files_all=list_video_files_by_capture_time(sources_dir); debug_print_capture_order(files_all)
    files=files_all if not MAX_FILES_FOR_TEST else files_all[:MAX_FILES_FOR_TEST]
    if not files: print("⚠️ Nenhum vídeo em", sources_dir); return 1
    rprint(f"[bold]Teaser (LLM) a partir de {len(files)} arquivos[/bold] {sources_dir}")
    _purge_by_prefixes(OUTPUTS_DIR, ("_teaser_v_","_teaser_audio","_llm_cache","teaser_llm_")); _log_space("(antes)")

    eta_tx=ETA(len(files),"transcrição (cache por arquivo)")
    for f in files: _ensure_transcript_for_file(f); eta_tx.tick(extra=f"→ {Path(f).name}")

    plan_raw, prompt_path, resp_path = _call_llm_make_plan(files)
    print(f"[info] LLM retornou {len(plan_raw)} clipes.")
    if not plan_raw or len(plan_raw)<MIN_CLIPS_REQUIRED:
        raise RuntimeError(f"LLM não retornou plano utilizável (clips={len(plan_raw)}). Veja {prompt_path} e {resp_path}.")

    chosen=_sanitize_plan_anti_whiplash(plan_raw, files)
    if not chosen: raise RuntimeError("Plano ficou vazio após saneamento.")

    total=sum(s["end"]-s["start"] for s in chosen)
    if total<TEASER_MIN_SEC: chosen=_pad_to_min_duration(chosen, TEASER_MIN_SEC)
    total=sum(s["end"]-s["start"] for s in chosen)
    if total<TEASER_MIN_SEC: chosen=_auto_fill_broll(chosen, files, TEASER_MIN_SEC)

    total=sum(s["end"]-s["start"] for s in chosen)
    print(f"[plan] duração planejada ≈ {total:.1f}s (piso={TEASER_MIN_SEC}s)")

    with open(f"{OUTPUTS_DIR}/teaser_llm_plan.json","w",encoding="utf-8") as f:
        json.dump({"clips":chosen},f,ensure_ascii=False,indent=2)

    # vídeo
    v_parts=_make_video_segments(chosen); teaser_video=f"{OUTPUTS_DIR}/_teaser_vcut.mp4"
    if not _concat_video_copy(v_parts, teaser_video): raise RuntimeError("Falha ao concatenar vídeo (cut).")
    out_dur=get_duration(teaser_video) or sum((get_duration(p) or 0.0) for p in v_parts)
    _purge_by_prefixes(OUTPUTS_DIR, ("_teaser_v_",)); _log_space("(após vídeo)")

    # áudio
    teaser_audio=f"{OUTPUTS_DIR}/_teaser_audio.m4a"
    if not _mix_audio_concat_microfades(chosen, teaser_audio, target_duration=out_dur):
        safe_remove(teaser_video); raise RuntimeError("Falha ao gerar áudio.")
    _log_space("(após áudio)")

    # mux final
    if _free_gb()<SPACE_MARGIN_GB:
        print(f"[clean] espaço < {SPACE_MARGIN_GB} GB → limpando temporários…"); _purge_by_prefixes(OUTPUTS_DIR, ("_plan_","_a_tail","_b_head"))
    safe_remove(out_path)
    rc=run_ffmpeg_with_progress(["ffmpeg",*_FF_BASE, *_FF_NOPROMPT, "-y","-i",teaser_video,"-i",teaser_audio,
                                 "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a",AUDIO_BR,"-movflags","+faststart",out_path],
                                 total_duration=max(0.01,out_dur), step_label="mux final", print_every=1.0)
    if rc!=0:
        print("[error] mux final falhou."); safe_remove(teaser_video); safe_remove(teaser_audio); raise RuntimeError("Falha no mux final.")
    print(f"[done] Teaser LLM pronto: {out_path}")
    safe_remove(teaser_video); safe_remove(teaser_audio); _purge_by_prefixes(OUTPUTS_DIR, ("_teaser_v_list","_llm_cache")); _log_space("(fim)")
    return 0

# === Execute ===
ret = build_teaser_llm(SOURCES_DIR, f"{OUTPUTS_DIR}/teaser_final_llm.mp4")
print("Código de retorno (Teaser LLM):", ret)
