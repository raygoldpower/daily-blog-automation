#!/usr/bin/env python3
"""유엠스포츠 쇼츠 발행 전 검사기 (check_short.py).

만든 목적: 발행 파이프라인이 부르는 '관문(gate)'. 통과하지 못하면 발행을 막는다.
    종료 코드 0 = 통과, 1 = 불합격(발행 중단), 2 = 사용법/파일 오류.

검사 항목
    1) 검은 화면      ffmpeg blackdetect(d=0.4, pix_th=0.10) — 0.4초 이상 검은 구간
    2) 사진 정지      ffmpeg freezedetect(n=0.001, d=0.8) — 움직임이 멈춘 구간
    3) 단색 배경      프레임 통계(5fps, 회색조)로 '사진이 없고 배경만 남은' 구간 추정
    4) 컷 간 화면     컷 대표 프레임의 dHash·색 분포 비교(+얼굴 검출은 참고값)
    5) 자막           .srt/.ass 또는 대본 json 텍스트 검사
                      (한 줄 길이·중복·번역투·주어 없는 결과문·.ass 정렬)
    6) 명언 반복      최근 기록 폴더(대본 json / recent_quotes.txt)와 비교

한계(속이지 않기 위해 코드에도 그대로 적는다)
    - 영상에 구워진 자막을 읽는 OCR은 없다(tesseract 미설치). 자막 위치·중복은
      자막 파일(.ass/.srt)이 있을 때만 자막 파일 기준으로 검사하고, 없으면 '확인불가'.
    - 얼굴 검출은 '얼굴이 있는가'만 본다. 같은 인물인지 식별하지 못한다.
      컷 간 인물 일관성은 색·구조 유사도 대체 검사(WARN)로만 판정한다.

사용법
    python3 check_short.py VIDEO.mp4
    python3 check_short.py VIDEO.mp4 --script 대본.json --recent 기록폴더 --json
    python3 check_short.py VIDEO.mp4 --subs subs.ass --out report.txt
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from difflib import SequenceMatcher

try:
    import numpy as np
    HAS_NUMPY = True
except Exception:  # noqa: BLE001  — numpy가 없는 환경에서도 ffmpeg 검사는 돌게 한다
    np = None
    HAS_NUMPY = False

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")   # cv2 5.0의 DNN 경고 로그 끄기

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:      # 금지어·과장 표현의 단일 정의(저장소 루트 content_rules.py) — 2026-12-19 연결
    from content_rules import find_banned_words, find_exaggerations
except Exception:  # noqa: BLE001 — 단독으로 복사해 쓰는 환경에서는 이 항목만 확인불가로 남는다
    find_banned_words = None
    find_exaggerations = None

try:      # 영문 브랜드 표기 비노출 검사(content_standard_v3.py) — 2026-12-19 연결
    from content_standard_v3 import brand_spelling_problems
except Exception:  # noqa: BLE001 — 단독으로 복사해 쓰는 환경에서는 이 항목만 확인불가로 남는다
    brand_spelling_problems = None

DEFAULT_FACE_MODEL = os.path.join(HERE, "models", "face_detection_yunet_2023mar.onnx")
DEFAULT_CASCADE = os.path.join(HERE, "models", "haarcascade_frontalface_default.xml")

# ---- 임계값 (제안값. README에 근거 숫자를 적었다) -------------------------
DEFAULTS = {
    "black_d": 0.4,          # blackdetect: 이 시간 이상 이어져야 '검은 구간'
    "black_pix": 0.10,       # 픽셀 휘도 임계(0~1) — 0.10 미만을 '검다'고 본다
    "black_pic": 0.90,       # 프레임에서 검은 픽셀 비율이 이 이상이면 검은 프레임
    "freeze_n": 0.001,       # freezedetect: 노이즈 허용치
    "freeze_d": 0.8,         # 이 시간 이상 정지하면 정지 구간
    "frame_fps": 5.0,        # 프레임 통계 표본 추출 속도
    "frame_w": 135,          # 통계용 축소 폭 (135x240 = 1/8)
    "frame_h": 240,
    "flat_ratio": 0.85,      # 한 프레임의 85% 이상이 같은 밝기(±8)면 '단색 판'
    "flat_d": 0.8,           # 단색 판이 이 시간 이상 이어지면 '사진 없음' 구간
    "uniform_dark_mean": 70, # (참고용) 단색 판의 평균 밝기 — 어두운 판/밝은 판 구분
    "max_line_chars": 16,    # 자막 한 줄 권고 길이(공백 제외). 넘으면 경고
    "hard_line_chars": 22,   # 렌더러가 여백 안에 그릴 수 있는 한 줄 상한. 넘으면 불합격
    "max_lines_per_cue": 2,  # 한 자막에 올리는 줄 수 상한(2026-12-16 두 줄 자막이 기본)
    "min_seconds": 20.0,     # 영상 길이 허용 범위(2026-12-16: 4컷 22초~7컷 38.5초)
    "max_seconds": 45.0,
    "min_cuts": 4,           # 컷 수 허용 범위(2026-12-16 한 줄·4컷 제한 해제)
    "max_cuts": 7,
    "dup_sim": 0.92,         # 문장 유사도가 이 이상이면 '같은 문장'
    "recent_sim": 0.85,      # 최근 편 문장과 이 이상 비슷하면 반복
    "outlier_factor": 2.5,   # 컷 간 색 거리 이상치 배수
    "recent_days": 30,       # 최근 기록 반복 금지 기간(일)
    "cuts": 6,               # 대본 json이 없을 때 나누는 컷 수
}

# 번역투·AI 말투 패턴 (경고). (정규식, 사람이 읽을 이름)
TRANSLATION_PATTERNS = [
    (r"에\s*의해", "번역투 '~에 의해'"),
    (r"하는\s*것이\s*가능", "번역투 '~하는 것이 가능하다'"),
    (r"되어\s*집니다|되어집니다", "번역투 '~되어집니다'"),
    (r"에\s*대한\s*것은", "번역투 '~에 대한 것은'"),
    (r"그것은|그것이\s*바로", "지시대명사 '그것'"),
    (r"당신은\s*", "'당신은' 호칭 (쇼츠 자막에는 어색)"),
    (r"라고\s*할\s*수\s*있(다|습니다)", "번역투 '~라고 할 수 있다'"),
    (r"매우|정말로|실로", "번역투 강조부사"),
    (r"~", "물결표"),
]
# 주어 없는 결과문 의심: 접속부사로 시작하고 주어 표지(은/는/이/가/도/만/께서)가 없다
CONNECTIVE_START = ("그래서", "따라서", "결국", "그러면", "그런데", "하지만", "그리고", "즉", "이렇게", "그렇게")
SUBJECT_MARK = re.compile(r"(은|는|이|가|도|만|께서|에서|에게)(\s|$|[,.!?])")

# ---- 2026-12-16 개편 규칙 (make_short.py 대본 규칙과 같은 목록) ------------
# 12-15 08:31 발행분은 "저도 그랬는데 / 해봤더니 / 병원에 가 보세요 / ~거든요" 가 그대로
# 나가고 검사기는 통과시켰다(그 영상은 나중에 지워졌다). 이 항목들이 그 구멍을 막는다.
CONNECTIVE_ENDINGS = ("때", "면", "고", "서", "랑", "며", "지만", "으니")
TONE_BANNED = (("합니다", "합니다체"), ("습니다", "합니다체"), ("입니다", "합니다체"),
               ("죠", "'~죠'체"), ("거든요", "'~거든요'"), ("더라고요", "'~더라고요'"))
FAKE_EXPERIENCE = ("저도", "해봤더니", "해보니", "제가 해보", "저는 이")
HOSPITAL_WORDS = ("병원", "처방", "수술", "진단", "약을 먹")
NUMBER_PATTERN = re.compile(r"\d+\s*(초|회|세트|분|번|개|컷)")

LEVEL_TEXT = {"PASS": "합격", "WARN": "경고", "FAIL": "불합격", "SKIP": "확인불가"}
ITEM_ORDER = [
    ("black_screen", "검은 화면"),
    ("frozen_photo", "사진 정지"),
    ("flat_background", "단색 배경(사진 없음)"),
    ("cut_consistency", "컷 간 화면·인물"),
    ("duration_window", "길이·컷 구성"),
    ("subtitles", "자막"),
    ("safety", "금지어·과장 표현"),
    ("repetition", "명언 반복"),
]


# ---------------------------------------------------------------- 유틸
def run(cmd, timeout=180, binary=False):
    """외부 명령 실행 → (returncode, stdout, stderr). binary면 stdout은 bytes."""
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        return 127, (b"" if binary else ""), f"{cmd[0]} 없음"
    except subprocess.TimeoutExpired:
        return 124, (b"" if binary else ""), "시간 초과"
    out = p.stdout if binary else p.stdout.decode("utf-8", "replace")
    return p.returncode, out, p.stderr.decode("utf-8", "replace")


def ffprobe_info(path):
    rc, out, err = run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", path,
    ])
    if rc != 0:
        raise RuntimeError(f"ffprobe 실패: {err.strip()[:300]}")
    data = json.loads(out or "{}")
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if v is None:
        raise RuntimeError("영상 스트림이 없습니다")
    fps = 0.0
    try:
        num, den = (v.get("avg_frame_rate") or "0/1").split("/")
        fps = float(num) / float(den or 1)
    except Exception:
        pass
    dur = float(data.get("format", {}).get("duration") or v.get("duration") or 0.0)
    return {
        "duration": dur,
        "width": int(v.get("width") or 0),
        "height": int(v.get("height") or 0),
        "fps": round(fps, 3),
        "codec": v.get("codec_name"),
        "has_audio": a is not None,
        "size": int(data.get("format", {}).get("size") or 0),
    }


def merge_segments(segments, gap=0.35):
    """겹치거나 gap 이내로 붙은 구간 병합."""
    segs = sorted((float(s), float(e)) for s, e in segments if e > s)
    out = []
    for s, e in segs:
        if out and s <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [[round(s, 2), round(e, 2)] for s, e in out]


def can_use_ffmpeg():
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


# ---------------------------------------------------------------- 1) 검은 화면 + 2) 정지 (한 번의 디코딩으로 둘 다)
def detect_black_freeze(path, d, pix_th, pic_th, n, fd, duration=None):
    """blackdetect와 freezedetect를 한 패스로 돌린다(속도)."""
    vf = f"blackdetect=d={d}:pix_th={pix_th}:pic_th={pic_th},freezedetect=n={n}:d={fd}"
    rc, out, err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path,
                        "-vf", vf, "-an", "-f", "null", "-"], timeout=300)
    bsegs = []
    for m in re.finditer(r"black_start:\s*([\d.]+).*?black_end:\s*([\d.]+).*?black_duration:\s*([\d.]+)", err):
        bsegs.append((float(m.group(1)), float(m.group(2))))
    starts = [float(m.group(1)) for m in re.finditer(r"freeze_start:\s*([\d.]+)", err)]
    durs = [float(m.group(1)) for m in re.finditer(r"freeze_duration:\s*([\d.]+)", err)]
    ends = [float(m.group(1)) for m in re.finditer(r"freeze_end:\s*([\d.]+)", err)]
    fsegs = []
    for i, s in enumerate(starts):
        if i < len(ends):
            e = ends[i]
        elif i < len(durs):
            e = s + durs[i]
        elif duration:
            e = float(duration)      # 영상 끝까지 멈춰 있으면 freeze_end가 안 찍힌다
        else:
            continue
        if e > s:
            fsegs.append((s, e))
    if rc != 0 and not bsegs and not fsegs and "Error" in err:
        return None, None, err.strip().splitlines()[-1][:200] if err.strip() else f"ffmpeg rc={rc}"
    return merge_segments(bsegs), merge_segments(fsegs, gap=0.2), None


def detect_black(path, d, pix_th, pic_th):
    b, _f, err = detect_black_freeze(path, d, pix_th, pic_th, 0.001, 0.8)
    return b or [], err


def detect_freeze(path, n, d):
    vf = f"freezedetect=n={n}:d={d}"
    rc, out, err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path,
                        "-vf", vf, "-an", "-f", "null", "-"])
    starts = [float(m.group(1)) for m in re.finditer(r"freeze_start:\s*([\d.]+)", err)]
    durs = [float(m.group(1)) for m in re.finditer(r"freeze_duration:\s*([\d.]+)", err)]
    ends = [float(m.group(1)) for m in re.finditer(r"freeze_end:\s*([\d.]+)", err)]
    segs = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else (s + durs[i] if i < len(durs) else None)
        if e is not None and e > s:
            segs.append((s, e))
    return merge_segments(segs, gap=0.2), None


# ---------------------------------------------------------------- 3) 단색 배경
def frame_series(path, fps, w, h):
    if not HAS_NUMPY:
        return None
    rc, out, err = run([
        "ffmpeg", "-v", "error", "-i", path,
        "-vf", f"fps={fps},scale={w}:{h}",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ], timeout=300, binary=True)
    buf = np.frombuffer(out, dtype=np.uint8)
    n = buf.size // (w * h)
    if n == 0:
        return None
    return buf[: n * w * h].reshape(n, h, w).astype(np.float32)


def analyze_flat(frames, fps, flat_ratio, min_dur):
    stats = []
    per_frame = []
    for i, fr in enumerate(frames):
        med = float(np.median(fr))
        flat = float(np.mean(np.abs(fr - med) <= 8.0))
        per_frame.append({
            "t": round(i / fps, 2),
            "mean": round(float(fr.mean()), 1),
            "std": round(float(fr.std()), 1),
            "flat": round(flat, 3),
        })
        stats.append(flat)

    # 연속으로 flat_ratio 이상인 프레임을 한 구간으로
    segs, cur = [], None
    for i, flat in enumerate(stats):
        if flat >= flat_ratio:
            if cur is None:
                cur = i
        else:
            if cur is not None:
                segs.append((cur, i))
                cur = None
    if cur is not None:
        segs.append((cur, len(stats)))
    out = []
    for s, e in segs:
        dur = (e - s) / fps
        if dur + 1e-6 >= min_dur:
            block = frames[s:e]
            out.append({
                "start": round(s / fps, 2),
                "end": round(e / fps, 2),
                "duration": round(dur, 2),
                "mean": round(float(block.mean()), 1),
                "flat": round(float(np.mean([stats[j] for j in range(s, e)])), 3),
            })
    # 프레임이 flat_ratio에 못 미쳐도 '거의 단색'(flat >= 0.7)인 최대값 참고치
    peak = max(per_frame, key=lambda r: r["flat"]) if per_frame else None
    return out, per_frame, peak


# ---------------------------------------------------------------- 4) 컷 분석
def grab_frame(path, t, w=270, h=480):
    rc, out, err = run([
        "ffmpeg", "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", path,
        "-frames:v", "1", "-vf", f"scale={w}:{h}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ], timeout=60, binary=True)
    buf = np.frombuffer(out, dtype=np.uint8)
    if buf.size < w * h * 3:
        return None
    return buf[: w * h * 3].reshape(h, w, 3).copy()


def dhash(img, size=8):
    """64bit 차분 해시 — 밝기 구조 요약."""
    gray = np.asarray(img, dtype=np.float32).mean(axis=2)
    # 9x8로 축소(단순 블록 평균)
    h, w = gray.shape
    ys = np.linspace(0, h, size + 1).astype(int)
    xs = np.linspace(0, w, size + 2).astype(int)
    small = np.array([[gray[ys[i]:ys[i + 1], xs[j]:xs[j + 1]].mean()
                       for j in range(size + 1)] for i in range(size)])
    diff = small[:, 1:] > small[:, :-1]
    bits = 0
    for v in diff.flatten():
        bits = (bits << 1) | int(v)
    return bits


def hamming(a, b):
    return bin(a ^ b).count("1")


def color_signature(img, bins=6):
    arr = np.asarray(img, dtype=np.float32) / 255.0
    hist, _ = np.histogramdd(arr.reshape(-1, 3), bins=(bins, bins, bins),
                             range=((0, 1), (0, 1), (0, 1)))
    hist = hist / max(hist.sum(), 1.0)
    return hist


def color_distance(a, b):
    return 0.5 * float(np.abs(a - b).sum())


def detect_faces(img, model_path, cascade_path=DEFAULT_CASCADE):
    """(얼굴 수, 오류문자열) — 모델/cv2가 없으면 (None, 이유).

    cv2 5.0에는 CascadeClassifier가 빠지고 FaceDetectorYN(YuNet)만 남는다.
    그래서 YuNet(onnx)을 먼저 쓰고, 없으면 Haar cascade를 시도한다.
    얼굴이 있는지 '유무'만 본다 — 같은 인물인지 식별하는 검사가 아니다.
    """
    try:
        import cv2
    except Exception as e:  # noqa: BLE001
        return None, f"opencv 없음({type(e).__name__})"
    rgb = np.asarray(img, dtype=np.uint8)
    try:
        if model_path and os.path.exists(model_path) and hasattr(cv2, "FaceDetectorYN"):
            h, w = rgb.shape[:2]
            det = cv2.FaceDetectorYN.create(model_path, "", (w, h), 0.6, 0.3, 5000)
            det.setInputSize((w, h))
            _n, faces = det.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
            return (0 if faces is None else int(len(faces))), None
        if os.path.exists(cascade_path) and hasattr(cv2, "CascadeClassifier"):
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            clf = cv2.CascadeClassifier(cascade_path)
            if clf.empty():
                return None, "Haar 모델 로드 실패"
            faces = clf.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
            return int(len(faces)), None
    except Exception as e:  # noqa: BLE001
        return None, f"얼굴 검출 실패({type(e).__name__})"
    return None, "얼굴 검출 모델 없음(YuNet onnx / Haar xml 모두 없음)"


def cut_windows(script, duration, n_cuts):
    if script:
        bw = script.get("beat_windows")
        if isinstance(bw, list) and bw and all(isinstance(x, (list, tuple)) and len(x) == 2 for x in bw):
            return ([(float(a), float(b)) for a, b in bw],
                    [str(b) for b in (script.get("beats") or [])] or None)
        bs = script.get("beat_seconds")
        if isinstance(bs, list) and bs:
            beats = script.get("beats") or [f"cut_{i+1}" for i in range(len(bs))]
            total = float(sum(float(x) for x in bs))
            scale = (duration / total) if total > 0 and abs(duration - total) > 0.5 else 1.0
            t, out = 0.0, []
            for name, sec in zip(beats, bs):
                out.append((t, t + float(sec) * scale))
                t += float(sec) * scale
            return out, list(beats)
    step = duration / max(n_cuts, 1)
    return [(i * step, (i + 1) * step) for i in range(n_cuts)], [f"cut_{i+1}" for i in range(n_cuts)]


def analyze_cuts(path, duration, script, n_cuts, face_model):
    windows, names = cut_windows(script, duration, n_cuts)
    if not HAS_NUMPY:
        return [], [], "numpy 없음 — 컷 분석 생략"
    if names and len(names) < len(windows):
        names = names + [f"cut_{i+1}" for i in range(len(names), len(windows))]
    cuts = []
    face_note = None
    for i, (s, e) in enumerate(windows):
        mid = s + (e - s) * 0.5
        img = grab_frame(path, mid)
        rec = {"index": i, "name": (names[i] if names and i < len(names) else f"cut_{i+1}"),
               "start": round(s, 2), "end": round(e, 2)}
        if img is None:
            rec["error"] = "프레임 추출 실패"
            cuts.append(rec)
            continue
        rec["dhash"] = dhash(img)
        rec["color"] = color_signature(img)
        rec["mean"] = round(float(np.asarray(img, dtype=np.float32).mean()), 1)
        n_faces, err = detect_faces(img, face_model)
        rec["faces"] = n_faces
        if err and face_note is None:
            face_note = err
        cuts.append(rec)

    # 컷 간 거리 행렬 (색 분포 + 구조 해시)
    for i, c in enumerate(cuts):
        if "error" in c:
            continue
        c["dist"] = {}
        for j, o in enumerate(cuts):
            if i == j or "error" in o:
                continue
            c["dist"][j] = round(color_distance(c["color"], o["color"]), 3)

    # 이상치: 다른 컷들과의 색 거리 중앙값이 전체 중앙값의 outlier_factor배 이상
    ok = [c for c in cuts if "error" not in c]
    outliers = []
    if len(ok) >= 3:
        meds = []
        for c in ok:
            vals = [v for v in c["dist"].values()]
            meds.append((c["index"], float(np.median(vals)) if vals else 0.0))
        base = float(np.median([m for _, m in meds])) or 1e-6
        for idx, m in meds:
            if m >= base * DEFAULTS["outlier_factor"] and m > 0.12:
                c = next(x for x in ok if x["index"] == idx)
                outliers.append({"cut": c["name"], "index": idx,
                                 "distance": round(m, 3), "median": round(base, 3),
                                 "start": c["start"], "end": c["end"]})
    for c in cuts:
        c.pop("color", None)
    return cuts, outliers, face_note


# ---------------------------------------------------------------- 5) 자막
def clean_tag_text(t):
    t = re.sub(r"\{[^}]*\}", "", t)          # {\fs48} 같은 ASS 태그
    t = t.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
    return t.replace("\u200b", "").strip()


def parse_ass(path):
    cues = []
    alignment = None  # 스타일별 정렬
    styles = {}
    for raw in open(path, encoding="utf-8-sig", errors="replace"):
        line = raw.rstrip("\n")
        if line.startswith("Style:"):
            parts = [p.strip() for p in line[len("Style:"):].split(",")]
            if len(parts) >= 19:
                try:
                    styles[parts[0]] = int(parts[18])   # Alignment은 19번째 필드(index 18)
                except ValueError:
                    pass
        elif line.startswith("Dialogue:"):
            parts = line[len("Dialogue:"):].split(",", 9)
            if len(parts) < 10:
                continue
            start, end, style, text = parts[1], parts[2], parts[3], parts[9]

            def ts(x):
                h, m, s = x.strip().split(":")
                return int(h) * 3600 + int(m) * 60 + float(s)

            body = clean_tag_text(text)
            if not body:
                continue
            al = styles.get(style)
            m = re.search(r"\\an(\d)", text)
            pos = re.search(r"\\pos\(", text)
            cues.append({
                "start": round(ts(start), 2), "end": round(ts(end), 2),
                "style": style, "text": body,
                "lines": [ln for ln in body.split("\n") if ln.strip()],
                "alignment": int(m.group(1)) if m else al,
                "override_pos": bool(pos),
            })
    return cues, styles


def parse_srt(path):
    cues, block = [], []
    content = open(path, encoding="utf-8-sig", errors="replace").read().replace("\r\n", "\n")
    for line in content.split("\n") + [""]:
        if line.strip() == "":
            if block:
                idx = next((i for i, l in enumerate(block) if "-->" in l), None)
                if idx is not None:
                    times = block[idx].split("-->")

                    def ts(x):
                        x = x.strip().replace(",", ".")
                        h, m, s = x.split(":")
                        return int(h) * 3600 + int(m) * 60 + float(s)

                    text = "\n".join(block[idx + 1:]).strip()
                    body = clean_tag_text(text)
                    if body:
                        cues.append({"start": round(ts(times[0]), 2), "end": round(ts(times[1]), 2),
                                     "style": "srt", "text": body,
                                     "lines": [ln for ln in body.split("\n") if ln.strip()],
                                     "alignment": None, "override_pos": False})
                block = []
        else:
            block.append(line)
    return cues, {}


def _script_cue_lines(value):
    """대본 json 한 칸 → 자막 줄 목록.

    문자열·문자열 목록·{"text": ...} 사전, 그리고 body_lines 처럼
    컷 하나가 줄 목록인 중첩 목록까지 펀다.
    """
    lines = []
    if isinstance(value, str):
        lines.extend(ln.strip() for ln in value.split("\n") if ln.strip())
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                lines.append(item.strip())
            elif isinstance(item, dict):
                text = item.get("text") or item.get("line")
                if isinstance(text, str) and text.strip():
                    lines.extend(ln.strip() for ln in text.split("\n") if ln.strip())
            elif isinstance(item, list):
                lines.extend(_script_cue_lines(item))
    return lines


def script_cues(script):
    """대본 json → 자막 후보. 화면에 올라가는 문구만 (caption은 설명문이라 제외).

    2026-12-16: 한 컷이 두 줄이면 그 두 줄을 **한 문장으로 붙여** 본다. 줄마다 따로 보면
    "먼저 벽을 짚고" 처럼 앞줄이 연결형으로 끝나는 정상적인 두 줄 자막이 잘린 문장으로 걸린다.
    """
    cues = []

    def add(lines, style):
        lines = [str(line).strip() for line in lines or [] if str(line).strip()]
        if not lines:
            return
        cues.append({"start": None, "end": None, "style": style,
                     "text": " ".join(lines), "lines": lines,
                     "alignment": None, "override_pos": False})

    quote = script.get("quote")
    screen = script.get("screen_lines")
    if isinstance(screen, list) and screen == quote:
        screen = None          # quote 와 같은 값을 두 번 세지 않는다(중복 경고 방지)
    # make_short.py meta 는 quote · screen_lines · body_lines · kill 을 남긴다.
    fmt = str(script.get("format") or "").strip().upper()
    for key, value in (("quote", quote), ("screen_lines", screen)):
        text_lines = _script_cue_lines(value)
        if fmt == "G" and len(text_lines) > 1:
            # G(구름이 지정 대본)의 화면 두 줄은 한 컷의 한 문장이다 — 줄마다 따로 보면
            # 렌더가 17자 폭에서 나눈 첫 줄("전력질주 30초면")이 끊긴 문장으로 걸린다.
            add(text_lines, key)
        else:
            for text in text_lines:
                add([text], key)
    body = script.get("body_lines")
    if isinstance(body, list) and body and all(isinstance(group, (list, tuple))
                                               for group in body):
        for group in body:            # 컷 하나 = 두 줄 한 문장
            add([str(line) for line in group], "body_lines")
    else:
        for text in _script_cue_lines(body):
            add([text], "body_lines")
    for key in ("kill", "lines", "beats_text"):
        for text in _script_cue_lines(script.get(key)):
            add([text], key)
    return cues


def script_texts(script):
    """발행물로 나가는 텍스트 조각 — 제목·캡션·설명·훅·태그·자막(기준 v3, 2026-12-19)."""
    if not isinstance(script, dict):
        return []
    values = []
    for key in ("title", "caption", "description", "author", "context"):
        value = script.get(key)
        if isinstance(value, str) and value.strip():
            values.append(value)
    for key in ("hook_lines", "hook", "keywords", "tags"):
        value = script.get(key)
        if isinstance(value, (list, tuple)):
            values.extend(str(item) for item in value if str(item).strip())
    for key in ("quote", "screen_lines", "screen", "body_lines", "kill", "lines",
                "beats_text", "story_lines"):
        value = script.get(key)
        if value:
            values.extend(_script_cue_lines(value))
    return values


def safety_findings(script):
    """대본에서 금지어·과장·공포 표현을 찾는다 → (banned, exaggeration) 목록."""
    if (find_banned_words is None or find_exaggerations is None
            or not isinstance(script, dict)):
        return [], []
    texts = script_texts(script)
    return find_banned_words(*texts), find_exaggerations(*texts)


def safety_brand_spelling(script):
    """대본의 발행물 텍스트에 영문 브랜드 표기(thUMbs)가 있으면 찾는다 → 문제 목록."""
    if brand_spelling_problems is None or not isinstance(script, dict):
        return []
    return brand_spelling_problems(*script_texts(script))


def norm_text(s):
    s = re.sub(r"[\s\.,!?…·\"'“”‘’\-–—:;~()\[\]]+", "", s)
    return s.lower()


# 크레딧·워터마크로 보는 스타일/문구 (자막 길이·정렬 검사에서 뺀다)
META_STYLE = re.compile(r"credit|tag|watermark|logo|source|card", re.I)
META_TEXT = re.compile(
    r"^\s*(사진|출처|이미지|자료|영상|음악|BGM)\s*[:：]"
    r"|CC\s*BY|Pexels|Unsplash|Pixabay|Wikimedia|Pirate\s*Ship", re.I)


def is_meta_cue(cue):
    if META_STYLE.search(cue.get("style") or ""):
        return True
    return any(META_TEXT.search(ln) for ln in cue["lines"])


def check_text(cues, opts):
    """자막 텍스트 검사 → (findings 리스트, 요약 dict)."""
    findings = []
    long_lines, hard_lines, dup_lines = [], [], []
    trans, subj = [], []
    seen = {}
    meta_cues = [c for c in cues if is_meta_cue(c)]
    cues = [c for c in cues if not is_meta_cue(c)]

    for c in cues:
        for ln in c["lines"]:
            n = len(re.sub(r"\s", "", ln))
            key = norm_text(ln)
            if n > opts["hard_line_chars"]:
                if key not in {norm_text(x["text"]) for x in hard_lines}:
                    hard_lines.append({"text": ln, "chars": n, "start": c["start"]})
            elif n > opts["max_line_chars"]:
                if key not in {norm_text(x["text"]) for x in long_lines}:
                    long_lines.append({"text": ln, "chars": n, "start": c["start"]})
            for pat, label in TRANSLATION_PATTERNS:
                if pat and re.search(pat, ln):
                    if key not in {norm_text(x["text"]) for x in trans}:
                        trans.append({"text": ln, "pattern": label, "start": c["start"]})
                    break
        if len(c["lines"]) > opts["max_lines_per_cue"]:
            findings.append({"level": "WARN", "kind": "줄수",
                             "text": " / ".join(c["lines"]), "start": c["start"],
                             "reason": f"한 자막에 {len(c['lines'])}줄 (권고 {opts['max_lines_per_cue']}줄)"})
        # 문장 단위 주어 검사
        for sent in re.split(r"(?<=[.!?])\s+|\n", c["text"]):
            sent = sent.strip()
            if len(re.sub(r"\s", "", sent)) < 6:
                continue
            if sent.startswith(CONNECTIVE_START) and not SUBJECT_MARK.search(sent):
                subj.append({"text": sent, "start": c["start"],
                             "reason": "접속부사로 시작하고 주어 표지(은/는/이/가)가 없음"})

    # 중복: 정규화 문장이 두 번 이상
    for c in cues:
        key = norm_text(c["text"])
        if not key:
            continue
        if key in seen:
            dup_lines.append({"text": c["text"], "first": seen[key]["text"],
                              "start": c["start"], "first_start": seen[key]["start"]})
        else:
            seen[key] = c
    # 거의 같은 문장(오타 수준 차이)
    keys = list(seen.keys())
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            if abs(len(keys[i]) - len(keys[j])) > 4:
                continue
            if SequenceMatcher(None, keys[i], keys[j]).ratio() >= opts["dup_sim"]:
                dup_lines.append({"text": seen[keys[j]]["text"], "first": seen[keys[i]]["text"],
                                  "start": seen[keys[j]]["start"], "first_start": seen[keys[i]]["start"]})

    bad_align = []
    for c in cues:
        if c["alignment"] is not None and c["alignment"] not in (2, 5):
            bad_align.append({"text": c["text"], "alignment": c["alignment"], "start": c["start"]})
        if c["override_pos"]:
            bad_align.append({"text": c["text"], "alignment": "\\pos", "start": c["start"]})

    # 문장 완결성 — 컷 문장이 "~때/면/고/서"로 끊긴 채 화면에 뜨면 문맥이 끊긴다.
    incomplete = []
    for c in cues:
        text = str(c["text"] or "").strip()
        if not text:
            continue
        bare = re.sub(r"[\s.!?。…]+$", "", text)
        if bare.endswith(CONNECTIVE_ENDINGS) and len(re.sub(r"\s", "", bare)) >= 6:
            incomplete.append({"text": text, "start": c["start"],
                               "reason": "연결형(때/면/고/서)으로 끝남"})

    # 말투 혼용 — 한 편은 '~해요/~하세요'체 하나. 합니다체·~죠·~거든요가 섞이면 잡는다.
    whole = " ".join(str(c["text"] or "") for c in cues)
    tone_mix = [{"pattern": label, "text": word}
                for word, label in TONE_BANNED if word in whole]
    tone_mix = [{"pattern": row["pattern"], "text": row["text"]}
                for row in tone_mix]
    tone_words = sorted({row["text"] for row in tone_mix})
    tone_mix = [{"pattern": label, "text": word}
                for word, label in TONE_BANNED if word in tone_words]

    # 지어낸 체험담·병원 — 사실이 아닌 경험과 의료 안내는 발행하지 않는다.
    fake_experience = [{"word": word} for word in FAKE_EXPERIENCE if word in whole]
    hospital = [{"word": word} for word in HOSPITAL_WORDS if word in whole]

    # 숫자 — 영상 전체에 하나(초·회·세트). 여러 개면 아무것도 기억에 남지 않는다.
    numbers = sorted(set(NUMBER_PATTERN.findall(whole)))

    summary = {
        "cues": len(cues),
        "meta_cues": len(meta_cues),
        "long_lines": long_lines,
        "hard_lines": hard_lines,
        "dup_lines": dup_lines,
        "translation": trans,
        "subjectless": subj,
        "bad_alignment": bad_align,
        "incomplete": incomplete,
        "tone_mix": tone_mix,
        "fake_experience": fake_experience,
        "hospital": hospital,
        "numbers": numbers,
        "has_timing": any(c["start"] is not None for c in cues),
        "has_alignment": any(c["alignment"] is not None for c in cues),
    }
    return findings, summary


# ---------------------------------------------------------------- 6) 반복
def load_recent(folder, days, exclude_paths):
    """최근 기록 폴더에서 대본 json·recent_quotes.txt를 읽어 기록 목록으로."""
    records = []
    if not folder:
        return records, "지정 안 됨"
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.exists(folder):
        return records, f"폴더 없음({folder})"
    excl = {os.path.abspath(p) for p in exclude_paths if p}
    n_files = 0
    for root, dirs, files in os.walk(folder):
        depth = root[len(folder):].count(os.sep)
        if depth >= 3:
            dirs[:] = []
        for fn in files:
            p = os.path.join(root, fn)
            if os.path.abspath(p) in excl:
                continue
            low = fn.lower()
            try:
                if low.endswith(".json"):
                    data = json.load(open(p, encoding="utf-8"))
                    if not isinstance(data, dict):
                        continue
                    if not (data.get("quote") or data.get("screen") or data.get("author")):
                        continue
                    n_files += 1
                    screen = data.get("screen") or ""
                    quote = data.get("quote")
                    if not screen and isinstance(quote, list):
                        screen = " ".join(str(x) for x in quote)
                    records.append({
                        "source": os.path.relpath(p, folder),
                        "date": data.get("date") or data.get("published_at") or "",
                        "quote_id": data.get("quote_id") or "",
                        "author": data.get("author") or "",
                        "screen": screen,
                        "quote": quote if isinstance(quote, list) else [],
                    })
                elif low.endswith(".txt") and ("recent" in low or "quote" in low or "history" in low):
                    n_files += 1
                    for line in open(p, encoding="utf-8", errors="replace"):
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        parts = line.split("\t")
                        if len(parts) < 3:
                            continue
                        records.append({
                            "source": os.path.relpath(p, folder) + ":" + parts[0],
                            "date": parts[0], "quote_id": parts[1] if len(parts) > 1 else "",
                            "author": parts[2] if len(parts) > 2 else "",
                            "screen": "", "quote": [],
                        })
            except Exception:  # noqa: BLE001
                continue
    return records, f"{n_files}개 파일"


def in_window(date_str, days):
    """날짜 문자열(YYYY-MM-DD...)이 최근 days일 안인지. 해석 실패면 True(보수적)."""
    if not days or not date_str:
        return True
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(date_str))
    if not m:
        return True
    import datetime
    try:
        d = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return True
    return (datetime.date.today() - d).days <= days


def check_repetition(script, records, opts, video_date=None):
    """대본과 최근 기록 비교. level: FAIL(인물·문장 중복) / WARN(명언 ID만 같음).

    quote_id는 이 파이프라인에서 '날짜+슬롯' 꼴(ai-20261211-morning)이라
    다른 인물이어도 같을 수 있다. 그래서 ID만 같은 경우는 경고로 둔다.
    """
    hits = []
    if not script:
        return hits
    my_id = (script.get("quote_id") or "").strip()
    my_author = (script.get("author") or "").strip()
    my_screen = script.get("screen") or ""
    if not my_screen and isinstance(script.get("quote"), list):
        my_screen = " ".join(str(x) for x in script["quote"])
    my_lines = [str(x) for x in (script.get("quote") or []) if str(x).strip()]

    for r in records:
        if not in_window(r.get("date"), opts["recent_days"]):
            continue
        hard, soft = [], []
        if my_id and r.get("quote_id") and my_id == r["quote_id"]:
            soft.append(f"명언 ID 동일({my_id})")
        same_author = bool(my_author and r.get("author") and
                           norm_text(my_author) == norm_text(r["author"]))
        if same_author:
            hard.append(f"인물 동일({my_author})")
            soft = []          # 인물이 같으면 ID 동일은 중복 사유에 넣지 않는다
        if my_screen and r.get("screen"):
            ratio = SequenceMatcher(None, norm_text(my_screen), norm_text(r["screen"])).ratio()
            if ratio >= opts["recent_sim"]:
                hard.append(f"문장 유사도 {ratio:.2f}")
        elif my_lines and r.get("quote") and not same_author:
            overlap = 0
            for a in my_lines:
                best = max((SequenceMatcher(None, norm_text(a), norm_text(b)).ratio()
                            for b in r["quote"]), default=0.0)
                if best >= opts["recent_sim"]:
                    overlap += 1
            if overlap >= max(1, len(my_lines) // 3):
                hard.append(f"문장 {overlap}개 겹침")
        reasons = hard or soft
        if reasons:
            hits.append({"source": r.get("source"), "date": r.get("date"),
                         "author": r.get("author"), "quote_id": r.get("quote_id"),
                         "level": "FAIL" if hard else "WARN",
                         "reasons": reasons})
    return hits


# ---------------------------------------------------------------- 리포트
def build_report(args):
    opts = dict(DEFAULTS)
    for k in ("black_d", "black_pix", "black_pic", "freeze_n", "freeze_d",
              "max_line_chars", "hard_line_chars", "max_lines_per_cue", "recent_sim", "cuts",
              "min_seconds", "max_seconds", "min_cuts", "max_cuts"):
        if getattr(args, k, None) is not None:
            opts[k] = getattr(args, k)

    path = args.video
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    if not can_use_ffmpeg():
        raise RuntimeError("ffmpeg/ffprobe가 없습니다")

    info = ffprobe_info(path)
    items = []

    # 1) 검은 화면 + 정지 — 한 번에 검출
    segs, fsegs, err = detect_black_freeze(path, opts["black_d"], opts["black_pix"],
                                           opts["black_pic"], opts["freeze_n"], opts["freeze_d"],
                                           info["duration"])
    segs = segs or []
    fsegs = fsegs or []
    if err:
        items.append({"key": "black_screen", "status": "SKIP", "summary": f"검사 실패: {err}",
                      "segments": [], "details": {}})
        segs = []
    else:
        # 영상 마지막 0.6초 안에서 끝나는 짧은(<1.5초) 검은 구간은 '끝 페이드'로 보고 경고만
        tail, body = [], []
        for s, e in segs:
            if e >= info["duration"] - 0.6 and (e - s) < 1.5:
                tail.append([s, e])
            else:
                body.append([s, e])
        if body:
            st = "FAIL"
            msg = (f"검은 구간 {len(body)}건 — " + ", ".join(f"{s:.1f}~{e:.1f}초" for s, e in body))
        elif tail:
            st = "WARN"
            msg = ("영상 끝이 검게 끝남 — " + ", ".join(f"{s:.1f}~{e:.1f}초" for s, e in tail)
                   + " (페이드 아웃이면 정상, 중간에 사진이 빠진 것과는 다름)")
        else:
            st = "PASS"
            msg = f"{opts['black_d']}초 이상 검은 구간 없음 (0건)"
        items.append({
            "key": "black_screen",
            "status": st,
            "summary": msg,
            "segments": [[s, e] for s, e in segs],
            "details": {"blackdetect": {"d": opts["black_d"], "pix_th": opts["black_pix"],
                                        "pic_th": opts["black_pic"]},
                        "trailing_black": tail},
        })

    # 2) 단색 배경(사진 없음) — 먼저 계산해서 정지 판정에 쓴다
    frames = frame_series(path, opts["frame_fps"], opts["frame_w"], opts["frame_h"])
    flat_segs, per_frame, peak = ([], [], None) if frames is None else analyze_flat(
        frames, opts["frame_fps"], opts["flat_ratio"], opts["flat_d"])
    if frames is None:
        flat_err = "numpy 없음 — 프레임 통계 검사 생략" if not HAS_NUMPY else "프레임을 읽지 못함"

    # 3) 정지 화면 — 정지 '자체'는 경고, 정지 구간이 검은/단색 배경과 겹치면 사진 누락으로 불합격
    ferr = err
    if ferr:
        items.append({"key": "frozen_photo", "status": "SKIP", "summary": f"검사 실패: {ferr}",
                      "segments": [], "details": {}})
    else:
        plates = [[s, e] for s, e in segs] + [[s["start"], s["end"]] for s in flat_segs]

        def overlaps(s, e):
            return any(min(e, pe) - max(s, ps) >= 0.5 * (e - s) for ps, pe in plates)

        photo_missing = [[s, e] for s, e in fsegs if overlaps(s, e)]
        still = [[s, e] for s, e in fsegs if [s, e] not in photo_missing]
        if photo_missing:
            st = "FAIL"
            msg = (f"사진 없이 멈춘 구간 {len(photo_missing)}건 — "
                   + ", ".join(f"{s:.1f}~{e:.1f}초" for s, e in photo_missing))
        elif still:
            st = "WARN"
            msg = (f"정지 화면 {len(still)}건 — " + ", ".join(f"{s:.1f}~{e:.1f}초" for s, e in still)
                   + " (사진은 있는데 움직임이 없는 구간)")
        else:
            st = "PASS"
            msg = f"{opts['freeze_d']}초 이상 정지 구간 없음 (0건)"
        items.append({
            "key": "frozen_photo", "status": st, "summary": msg,
            "segments": [[s, e] for s, e in (photo_missing or still)],
            "details": {"freezedetect": {"n": opts["freeze_n"], "d": opts["freeze_d"]},
                        "photo_missing": photo_missing, "still": still},
        })

    # 4) 단색 배경 항목
    if frames is None:
        items.append({"key": "flat_background", "status": "SKIP",
                      "summary": flat_err, "segments": [], "details": {}})
    else:
        seg_list = [[s["start"], s["end"]] for s in flat_segs]
        items.append({
            "key": "flat_background",
            "status": "FAIL" if flat_segs else "PASS",
            "summary": (f"단색 배경 {len(flat_segs)}건 — " +
                        ", ".join(f"{s['start']:.1f}~{s['end']:.1f}초(평균밝기 {s['mean']:.0f})" for s in flat_segs))
                       if flat_segs else
                       f"{opts['flat_d']}초 이상 단색 배경 없음 (가장 평평한 프레임 {peak['flat']:.2f} @ {peak['t']:.1f}초)",
            "segments": seg_list,
            "details": {"thresholds": {"flat_ratio": opts["flat_ratio"], "min_duration": opts["flat_d"],
                                       "sample_fps": opts["frame_fps"]},
                        "segments": flat_segs,
                        "peak_flat_frame": peak,
                        "frames_sampled": int(len(per_frame))},
        })

    # 4) 컷 간 화면
    script = None
    if args.script:
        try:
            script = json.load(open(args.script, encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            script = None
            script_err = f"대본 json을 읽지 못했습니다: {e}"
        else:
            script_err = None
    else:
        script_err = None

    cuts, outliers, face_note = analyze_cuts(path, info["duration"], script,
                                             opts["cuts"], args.face_model)
    face_counts = [c.get("faces") for c in cuts if "faces" in c]
    distinct_groups = []
    for c in cuts:
        if "dhash" not in c:
            continue
        placed = False
        for g in distinct_groups:
            if hamming(g["dhash"], c["dhash"]) <= 6:
                g["names"].append(c["name"])
                placed = True
                break
        if not placed:
            distinct_groups.append({"dhash": c["dhash"], "names": [c["name"]]})

    # 판정: 이 항목은 '참고 측정'이다. 인물 동일성은 자동으로 판정하지 않는다.
    #  - 컷 프레임을 못 빼냈거나, 영상 전체가 한 장면뿐이면 경고
    #  - 한 컷만 색·구조가 크게 다른 것은 참고로만 적는다(다른 사진을 쓰는 것이 정상인 파이프라인)
    warn = any("error" in c for c in cuts) or (len(cuts) >= 3 and len(distinct_groups) == 1)
    cut_status = "WARN" if warn else "PASS"
    summary = f"컷 {len(cuts)}개 · 서로 다른 화면 {len(distinct_groups)}종"
    if not cuts:
        cut_status = "SKIP"
        summary = f"컷 분석 못 함 ({face_note or '이유 없음'})"
    if len(cuts) >= 3 and len(distinct_groups) == 1:
        summary += " · 영상 전체가 한 장면"
    if any("error" in c for c in cuts):
        summary += " · 프레임 추출 실패한 컷 있음"
    if outliers:
        summary += " · 참고: 색·구조가 가장 다른 컷 " + ", ".join(
            f"{o['cut']}({o['start']:.1f}~{o['end']:.1f}초)" for o in outliers[:2])
    if face_counts and all(f is not None for f in face_counts):
        summary += f" · 얼굴 검출 {sum(face_counts)}개(참고)"
    items.append({
        "key": "cut_consistency",
        "status": cut_status,
        "summary": summary,
        "segments": [[o["start"], o["end"]] for o in outliers],
        "details": {
            "cuts": [{k: v for k, v in c.items() if k != "dhash"} for c in cuts],
            "distinct_scene_groups": [g["names"] for g in distinct_groups],
            "outliers": outliers,
            "face_detection": {
                "used": bool(face_counts) and all(f is not None for f in face_counts),
                "counts": {c["name"]: c.get("faces") for c in cuts},
                "note": (face_note or "얼굴 유무만 본다. 같은 인물인지 식별하지 않는다."),
            },
            "limit": "같은 사진이 여러 컷에 반복되는 것은 이 파이프라인의 정상 동작이다(사진 3장으로 7컷을 채움). "
                     "인물 동일성은 자동 판정하지 않는다 — 색·구조 차이는 참고값이다.",
        },
    })

    # 4-2) 길이·컷 구성 — 4~7컷 · 20~45초 권고. 벗어나도 멈추지 않고 경고만 한다.
    dur_windows, _dur_names = cut_windows(script, info["duration"], opts["cuts"])
    n_cuts = len(dur_windows)
    dur = float(info["duration"])
    notes = []
    if dur < opts["min_seconds"] or dur > opts["max_seconds"]:
        notes.append(f"길이 {dur:.1f}초 — 권고 {opts['min_seconds']:g}~{opts['max_seconds']:g}초")
    if n_cuts < opts["min_cuts"] or n_cuts > opts["max_cuts"]:
        notes.append(f"컷 {n_cuts}개 — 권고 {opts['min_cuts']}~{opts['max_cuts']}개")
    items.append({
        "key": "duration_window",
        "status": "WARN" if notes else "PASS",
        "summary": (" · ".join(notes) + " (발행은 막지 않는다)") if notes else
                   (f"{dur:.1f}초 · {n_cuts}컷 — 권고 범위 안 "
                    f"({opts['min_seconds']:g}~{opts['max_seconds']:g}초 · "
                    f"{opts['min_cuts']}~{opts['max_cuts']}컷)"),
        "segments": [],
        "details": {"seconds": round(dur, 2), "cuts": n_cuts,
                    "window": {"min_seconds": opts["min_seconds"],
                               "max_seconds": opts["max_seconds"],
                               "min_cuts": opts["min_cuts"],
                               "max_cuts": opts["max_cuts"]},
                    "note": "한 줄·4컷·17초로 조이던 제한을 풀었다(2026-12-16). "
                            "권고 범위를 벗어나도 발행은 막지 않는다."},
    })

    # 5) 자막
    cues, sub_src, sub_problem = [], None, None
    if args.subs:
        ext = os.path.splitext(args.subs)[1].lower()
        try:
            if ext == ".ass" or ext == ".ssa":
                cues, _styles = parse_ass(args.subs)
            elif ext == ".srt":
                cues, _styles = parse_srt(args.subs)
            else:
                sub_problem = f"지원하지 않는 자막 형식({ext})"
        except Exception as e:  # noqa: BLE001
            sub_problem = f"자막 파일을 읽지 못했습니다: {e}"
        sub_src = args.subs
    if not cues and script:
        cues = script_cues(script)
        if cues:
            sub_src = args.script
            sub_problem = sub_problem or None

    if cues:
        findings, tsum = check_text(cues, opts)
        if (tsum["hard_lines"] or tsum["incomplete"] or tsum["tone_mix"]
                or tsum["fake_experience"] or tsum["hospital"]):
            status = "FAIL"
        elif tsum["dup_lines"] or tsum["long_lines"] or tsum["translation"] or \
                tsum["subjectless"] or tsum["bad_alignment"] or findings or \
                len(tsum["numbers"]) > 1:
            status = "WARN"
        else:
            status = "PASS"
        bits = [f"문구 {tsum['cues']}개"]
        if tsum.get("meta_cues"):
            bits.append(f"크레딧·워터마크 {tsum['meta_cues']}개(검사 제외)")
        if tsum["dup_lines"]:
            bits.append(f"중복 {len(tsum['dup_lines'])}건")
        if tsum["hard_lines"]:
            bits.append(f"{opts['hard_line_chars']}자 초과 {len(tsum['hard_lines'])}건")
        if tsum["long_lines"]:
            bits.append(f"{opts['max_line_chars']}자 초과 {len(tsum['long_lines'])}건")
        if tsum["translation"]:
            bits.append(f"번역투 {len(tsum['translation'])}건")
        if tsum["subjectless"]:
            bits.append(f"주어 없는 문장 {len(tsum['subjectless'])}건")
        if tsum["bad_alignment"]:
            bits.append(f"정렬 이상 {len(tsum['bad_alignment'])}건")
        if tsum["incomplete"]:
            bits.append(f"문장이 끊긴 컷 {len(tsum['incomplete'])}건")
        if tsum["tone_mix"]:
            bits.append("말투 혼용 " + ", ".join(row["text"] for row in tsum["tone_mix"]))
        if tsum["fake_experience"]:
            bits.append("지어낸 체험담 " + ", ".join(row["word"] for row in tsum["fake_experience"]))
        if tsum["hospital"]:
            bits.append("병원·치료 언급 " + ", ".join(row["word"] for row in tsum["hospital"]))
        if len(tsum["numbers"]) > 1:
            bits.append("숫자 " + str(len(tsum["numbers"])) + "개(" + ", ".join(tsum["numbers"]) + ")")
        notes = []
        if not tsum["has_alignment"]:
            notes.append("정렬 정보 없음 — 자막 위치(중앙 정렬)는 .ass 파일일 때만 검사된다.")
        if not tsum["has_timing"]:
            notes.append("시각 정보 없음 — 대본 json 텍스트 기준 검사(어느 초에 뜨는지는 영상만 봐야 안다).")
        notes.append("영상에 구워진 자막을 읽는 OCR은 없다(tesseract 미설치). 화면 속 자막 겹침은 이 검사로 못 잡는다.")
        if script and not args.subs:
            notes.append("대본 json에는 본론·킬 컷 문구가 없어 명언 문구만 검사했다.")
        items.append({
            "key": "subtitles", "status": status, "summary": " · ".join(bits),
            "segments": [],
            "details": {"source": sub_src, "problem": sub_problem,
                        "thresholds": {"max_line_chars": opts["max_line_chars"],
                                       "hard_line_chars": opts["hard_line_chars"],
                                       "max_lines_per_cue": opts["max_lines_per_cue"]},
                        **tsum, "findings": findings, "notes": notes},
        })
    else:
        items.append({
            "key": "subtitles", "status": "SKIP",
            "summary": "자막 파일(.srt/.ass)도 대본 json도 없어 텍스트 검사 불가",
            "segments": [],
            "details": {"source": None, "problem": sub_problem,
                        "notes": ["영상에서 자막을 읽는 OCR은 쓰지 않는다(tesseract 미설치).",
                                  "--subs 또는 --script를 주면 텍스트 검사를 한다."]},
        })

    # 5.5) 금지어·과장 표현 (기준 v3, 2026-12-19) — 발행물 텍스트 전체에서 막는다.
    if not script:
        items.append({"key": "safety", "status": "SKIP",
                      "summary": "대본 json이 없어 금지어·과장 표현 검사 불가",
                      "segments": [], "details": {"banned": [], "exaggeration": [],
                                                 "brand_spelling": []}})
    elif find_banned_words is None or find_exaggerations is None:
        items.append({"key": "safety", "status": "SKIP",
                      "summary": "content_rules.py를 읽지 못해 금지어·과장 표현 검사 불가",
                      "segments": [], "details": {"banned": [], "exaggeration": [],
                                                 "brand_spelling": []}})
    else:
        banned_words, exaggerations = safety_findings(script)
        brand_spelling = safety_brand_spelling(script)
        if banned_words or exaggerations or brand_spelling:
            bits = []
            if banned_words:
                bits.append("금지어 " + str(len(banned_words)) + "개: " + ", ".join(banned_words))
            if exaggerations:
                bits.append("과장·공포 " + str(len(exaggerations)) + "개: " + ", ".join(exaggerations))
            if brand_spelling:
                bits.append("영문 브랜드 표기 " + str(len(brand_spelling)) + "개: "
                            + ", ".join(brand_spelling))
            items.append({"key": "safety", "status": "FAIL",
                          "summary": " · ".join(bits), "segments": [],
                          "details": {"banned": banned_words, "exaggeration": exaggerations,
                                      "brand_spelling": brand_spelling}})
        else:
            items.append({"key": "safety", "status": "PASS",
                          "summary": "금지어 0 · 과장·공포 표현 0 · 영문 브랜드 표기 0", "segments": [],
                          "details": {"banned": [], "exaggeration": [],
                                      "brand_spelling": []}})

    # 6) 반복
    records, rec_src = load_recent(args.recent, opts["recent_days"],
                                   [args.script, args.subs, path])
    if not args.recent:
        items.append({"key": "repetition", "status": "SKIP",
                      "summary": "최근 기록 폴더를 주지 않아 반복 검사 생략",
                      "segments": [],
                      "details": {"records": 0, "note": "--recent 기록폴더 로 검사한다."}})
    elif not script:
        items.append({"key": "repetition", "status": "SKIP",
                      "summary": f"대본 json이 없어 비교할 수 없음 (기록 {len(records)}건)",
                      "segments": [], "details": {"records": len(records), "source": rec_src}})
    else:
        hits = check_repetition(script, records, opts)
        hard_hits = [h for h in hits if h.get("level", "FAIL") == "FAIL"]
        if hard_hits:
            names = ", ".join(f"{h['author'] or h['quote_id']}({h['date'] or '날짜?'})" for h in hard_hits[:4])
            items.append({
                "key": "repetition", "status": "FAIL",
                "summary": f"최근 기록과 겹침 {len(hard_hits)}건 — {names}",
                "segments": [], "details": {"records": len(records), "source": rec_src, "hits": hits},
            })
        elif hits:
            names = ", ".join(f"{h['author'] or h['quote_id']}({h['date'] or '날짜?'})" for h in hits[:4])
            items.append({
                "key": "repetition", "status": "WARN",
                "summary": f"명언 ID만 겹침 {len(hits)}건 — {names} (인물·문장은 다름)",
                "segments": [], "details": {"records": len(records), "source": rec_src, "hits": hits},
            })
        else:
            items.append({
                "key": "repetition", "status": "PASS",
                "summary": (f"최근 {opts['recent_days']}일 기록 {len(records)}건과 겹치지 않음"
                            if records else "기록 0건 — 비교할 최근 기록이 없어 통과 처리"),
                "segments": [], "details": {"records": len(records), "source": rec_src},
            })

    # 판정
    fails = [i for i in items if i["status"] == "FAIL"]
    warns = [i for i in items if i["status"] == "WARN"]
    skips = [i for i in items if i["status"] == "SKIP"]
    passed = not fails and (not warns or not args.strict)
    return {
        "video": os.path.abspath(path),
        "passed": passed,
        "exit_code": 0 if passed else 1,
        "strict": bool(args.strict),
        "counts": {"FAIL": len(fails), "WARN": len(warns), "SKIP": len(skips),
                   "PASS": sum(1 for i in items if i["status"] == "PASS")},
        "media": info,
        "script": os.path.abspath(args.script) if args.script else None,
        "subs": os.path.abspath(args.subs) if args.subs else None,
        "recent": os.path.abspath(args.recent) if args.recent else None,
        "recent_source": rec_src,
        "thresholds": opts,
        "items": items,
        "script_error": script_err if args.script else None,
    }


def fmt_secs(a, b):
    return f"{a:.1f}~{b:.1f}초"


def one(t):
    """한 줄 표시용 — 자막 안 줄바꿈을 ' / '로."""
    return str(t).replace("\n", " / ")


def render_text(rep):
    L = []
    m = rep["media"]
    badge = "✅ 통과" if rep["passed"] else "❌ 불합격"
    c = rep["counts"]
    L.append("■ 쇼츠 발행 전 검사")
    L.append(f"영상: {os.path.basename(rep['video'])}")
    L.append(f"  {m['duration']:.2f}초 · {m['width']}x{m['height']} · {m['fps']:g}fps · "
             f"오디오 {'있음' if m['has_audio'] else '없음'} · {m['size']/1024/1024:.1f}MB")
    L.append(f"대본: {os.path.basename(rep['script']) if rep['script'] else '없음'}")
    L.append(f"자막파일: {os.path.basename(rep['subs']) if rep['subs'] else '없음'}")
    if rep["recent"]:
        L.append(f"최근기록: {os.path.basename(rep['recent'])} ({rep['recent_source']})")
    if rep["script_error"]:
        L.append(f"※ {rep['script_error']}")
    L.append("")
    L.append(f"판정: {badge}  (불합격 {c['FAIL']} · 경고 {c['WARN']} · 합격 {c['PASS']} · 확인불가 {c['SKIP']})"
             + ("   [--strict: 경고도 불합격]" if rep["strict"] else ""))
    L.append("")
    for n, (key, label) in enumerate(ITEM_ORDER, 1):
        item = next((i for i in rep["items"] if i["key"] == key), None)
        if item is None:
            continue
        mark = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌", "SKIP": "➖"}[item["status"]]
        L.append(f"[{n}] {label} · {mark} {LEVEL_TEXT[item['status']]}")
        L.append(f"    {item['summary']}")
        d = item.get("details") or {}
        if key == "subtitles" and d.get("cues"):
            for h in d.get("hard_lines", [])[:5]:
                L.append(f"    - {d['thresholds']['hard_line_chars']}자 초과({h['chars']}자): {one(h['text'])}")
            for h in d.get("long_lines", [])[:5]:
                L.append(f"    - {d['thresholds']['max_line_chars']}자 초과({h['chars']}자): {one(h['text'])}")
            for h in d.get("dup_lines", [])[:5]:
                if one(h["text"]) == one(h["first"]):
                    L.append(f"    - 같은 문장이 두 번: '{one(h['text'])}'")
                else:
                    L.append(f"    - 중복: '{one(h['text'])}' (앞 문장 '{one(h['first'])}')")
            for h in d.get("translation", [])[:5]:
                L.append(f"    - 번역투({h['pattern']}): {one(h['text'])}")
            for h in d.get("subjectless", [])[:5]:
                L.append(f"    - 주어 의심: {one(h['text'])}")
            for h in d.get("bad_alignment", [])[:5]:
                L.append(f"    - 정렬 {h['alignment']}(중앙 2·5가 아님): {one(h['text'])}")
            for h in d.get("incomplete", [])[:5]:
                L.append(f"    - 문장이 끊김({h['reason']}): {one(h['text'])}")
            if d.get("tone_mix"):
                L.append("    - 말투 혼용: " + ", ".join(row["text"] for row in d["tone_mix"])
                         + " — 한 편은 '~해요/~하세요'체 하나로")
            if d.get("fake_experience"):
                L.append("    - 지어낸 체험담: "
                         + ", ".join(row["word"] for row in d["fake_experience"]))
            if d.get("hospital"):
                L.append("    - 병원·치료 언급: " + ", ".join(row["word"] for row in d["hospital"]))
            if len(d.get("numbers") or []) > 1:
                L.append("    - 숫자 " + str(len(d["numbers"])) + "개: " + ", ".join(d["numbers"])
                         + " (영상 전체 1개까지)")
            for note in d.get("notes", [])[:3]:
                L.append(f"    · {note}")
        if key == "repetition" and d.get("hits"):
            for h in d["hits"][:5]:
                tag = "중복" if h.get("level", "FAIL") == "FAIL" else "참고"
                L.append(f"    - [{tag}] {h['source']} {h['date'] or ''} {'/'.join(h['reasons'])}")
        if key == "safety":
            for word in d.get("banned") or []:
                L.append(f"    - 금지어: {word}")
            for word in d.get("exaggeration") or []:
                L.append(f"    - 과장·공포 표현: {word}")
        if key == "cut_consistency":
            groups = d.get("distinct_scene_groups") or []
            if groups:
                L.append(f"    - 화면 묶음: " + " | ".join(",".join(g) for g in groups))
            fd = d.get("face_detection") or {}
            if fd.get("used"):
                L.append("    - 얼굴 검출(참고): " + ", ".join(f"{k} {v}" for k, v in (fd.get("counts") or {}).items()))
            elif fd.get("note"):
                L.append(f"    - 얼굴 검출: 안 함 ({fd['note']})")
            L.append("    · 인물 동일성은 자동 판정하지 않는다 — 색·구조 차이만 참고로 본다.")
        if key == "flat_background" and d.get("segments"):
            for s in d["segments"]:
                L.append(f"    - {fmt_secs(s['start'], s['end'])} ({s['duration']}초, 평균밝기 {s['mean']})")
        L.append("")
    if rep["counts"]["FAIL"]:
        names = [label for key, label in ITEM_ORDER
                 if any(i["key"] == key and i["status"] == "FAIL" for i in rep["items"])]
        L.append("발행 금지 — 불합격 항목: " + ", ".join(names))
    elif rep["counts"]["WARN"] and not rep["strict"]:
        names = [label for key, label in ITEM_ORDER
                 if any(i["key"] == key and i["status"] == "WARN" for i in rep["items"])]
        L.append(f"발행 가능(경고 있음: {', '.join(names)}) — 경고는 발행을 막지 않는다.")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="유엠스포츠 쇼츠 발행 전 검사기 (통과 0 / 불합격 1)")
    ap.add_argument("video", help="검사할 mp4 경로")
    ap.add_argument("--subs", help="자막 파일(.srt/.ass/.ssa)")
    ap.add_argument("--script", help="대본 json (quote/beat_windows 등)")
    ap.add_argument("--recent", help="최근 발행 기록 폴더 (대본 json / recent_quotes.txt)")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    ap.add_argument("--out", help="사람이 읽는 리포트를 파일로도 저장")
    ap.add_argument("--strict", action="store_true", help="경고(WARN)도 불합격으로 처리")
    ap.add_argument("--quiet", action="store_true", help="사람용 요약을 출력하지 않음")
    ap.add_argument("--black-d", type=float, dest="black_d")
    ap.add_argument("--black-pix", type=float, dest="black_pix")
    ap.add_argument("--black-pic", type=float, dest="black_pic")
    ap.add_argument("--freeze-n", type=float, dest="freeze_n")
    ap.add_argument("--freeze-d", type=float, dest="freeze_d")
    ap.add_argument("--max-line-chars", type=int, dest="max_line_chars")
    ap.add_argument("--hard-line-chars", type=int, dest="hard_line_chars")
    ap.add_argument("--max-lines-per-cue", type=int, dest="max_lines_per_cue")
    ap.add_argument("--recent-sim", type=float, dest="recent_sim")
    ap.add_argument("--recent-days", type=int, dest="recent_days", default=DEFAULTS["recent_days"])
    ap.add_argument("--cuts", type=int, dest="cuts")
    ap.add_argument("--min-seconds", type=float, dest="min_seconds")
    ap.add_argument("--max-seconds", type=float, dest="max_seconds")
    ap.add_argument("--min-cuts", type=int, dest="min_cuts")
    ap.add_argument("--max-cuts", type=int, dest="max_cuts")
    ap.add_argument("--face-model", default=DEFAULT_FACE_MODEL)
    args = ap.parse_args(argv)

    try:
        rep = build_report(args)
    except FileNotFoundError as e:
        print(f"파일 없음: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"검사 실패: {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    text = render_text(rep)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception as e:  # noqa: BLE001
            print(f"리포트 저장 실패: {e}", file=sys.stderr)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    elif not args.quiet:
        print(text)
    return rep["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
