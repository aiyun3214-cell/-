"""AI(Claude) 호출: 사진 분류 + 자르기 중심 + 문구 쓰기를 '한 번의 호출'로 처리한다.

규칙 4 (비용·속도)를 지키는 방법
  1. 사진은 긴 변 768px로 줄여 보낸다(원본은 보내지 않음) -> 이미지 토큰 절약
  2. 호출은 사진 전체를 묶어 1번. 장마다·사진마다 따로 부르지 않는다
  3. 같은 입력이면 저장된 결과를 쓴다(ai_cache). 다시 부르려면 --force
  4. 호출 전에 '최악의 경우 비용'을 계산해 상한(MAX_COST_USD)을 넘으면 멈춘다. plan 명령은 호출 없이 예상만 보여 준다
  5. 사진 수·응답 길이 상한, 사용량(토큰·예상 비용)을 usage_log.jsonl에 남긴다
  6. 자동 재시도·AI 검수는 기본으로 하지 않는다(문제는 사람이 고치거나 --force로 다시 요청)

규칙 1 (사실 제한)은 프롬프트로 요청하고, 결과는 facts.py가 코드로 다시 검사한다.
"""
import base64
import hashlib
import io
import json
import os
import time
from pathlib import Path

from PIL import Image, ImageOps

from . import config as C
from .models import OUTPUT_SCHEMA, load_json, save_json

SYSTEM = """너는 동네 가게의 인스타그램 카드뉴스(4:5)를 만드는 편집자다. 가게를 모르는 사람이 찾아오고 싶어지게, 사실만으로 소개한다.

[가장 중요한 규칙: 사실 제한]
1. 글(label, name, headline, lines, chip_text, items.name)은 반드시 FACTS 목록에 있는 내용만으로 쓴다. 바꿔 쓰는 것은 되지만 뜻을 더하면 안 된다.
2. 글을 쓸 때마다 근거가 되는 사실의 id를 fact_ids에 적는다(라벨·이름·제목은 장의 fact_ids, 설명은 줄마다 fact_ids, 칸은 chip_fact_ids).
3. FACTS에 없는 숫자(연도·가격·인원·시간·점수), 최상급·단정 표현(최고, 1위, 유일, 유명, 인기, 맛집, 인증, 수상 등)은 쓰지 않는다. 그 말이 인용한 사실에 그대로 있을 때만 쓴다.
4. 사진에서 보이는 것을 가게의 사실처럼 쓰지 않는다. 사진은 분류, 자르기 중심, 배치에만 쓴다(예: 사진에 의자가 많아 보여도 '좌석이 넓다'고 쓰지 않는다).
5. 주소·전화번호·영업시간은 쓰지 않는다(코드가 입력값으로 채운다).
6. 사실이 부족해 쓸 말이 없는 장은 만들지 않고 skipped에 이유를 적는다. 지어내서 채우지 않는다.

[장 구성]
- 순서: cover(표지 1장) -> place(공간) -> process(만드는 모습, 해당 사진이 있을 때만) -> menu(메뉴, 한 장에 하나) -> menu_list(메뉴 묶음, 선택) -> info(마지막, 필수).
- 같은 사진을 두 장에 쓰지 않는다. category가 unusable이거나 quality가 poor인 사진은 쓰지 않는다.
- cover: photo_id, headline 1~2줄(핵심 단어 한 줄만 highlight:true), name/label/lines/chip은 비운다.
- place / menu: photo_id, name(이름), lines 1~2줄, chip_text(선택).
- process: photo_id(만드는 모습), detail_photo_id(결과물 확대, 선택), name, lines 1~2줄.
- menu_list: items 1~3개(photo_id, name), label(선택), name(제목), lines 1~2줄.
- info: headline 1~2줄만 쓴다. photo_id, detail_photo_id는 "" 로 둔다. 항목은 코드가 채운다.
- 쓰지 않는 문자열 칸은 ""로, 배열은 []로 비운다.

[글 길이] headline 한 줄 11자 이하, name 14자 이하, 설명 한 줄 40자 이하, chip_text 28자 이하, label 18자 이하. 말투는 짧고 담백하게(~예요/~입니다). 과장·광고 문구 금지.

[사진 판정] 각 사진에 category(exterior 외관/interior 내부/process 만드는 모습/menu 음식·상품/detail 확대용 디테일/unusable 쓸 수 없음), quality(good/ok/poor), white_background(흰 배경 상품 사진이면 true), focus_x·focus_y(자를 때 지켜야 할 중심, 0~1 사이 소수, 왼쪽 위가 0,0)를 채운다. 사장님이 준 hint가 있으면 따르되 사진과 크게 다르면 사진을 따른다."""


# --------------------------------------------------------------------------- 사진 준비
def prepare_photos(job: Path, job_input: dict) -> dict:
    """원본 사진을 작업 폴더 photos/ 로 옮기고(긴 변 2400px 이하), 크기 정보를 돌려준다."""
    out_dir = job / "photos"
    out_dir.mkdir(exist_ok=True)
    meta = {}
    for p in job_input["photos"]:
        src = Path(p["path"]) if Path(p["path"]).is_absolute() else job / p["path"]
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
        if max(im.size) > 2400:
            r = 2400 / max(im.size)
            im = im.resize((int(im.width * r), int(im.height * r)))
        dst = out_dir / f"{p['id']}.jpg"
        im.save(dst, quality=90)
        up_full = max(1080 / im.width, 1350 / im.height)           # 1080x1350을 꽉 채우려면 몇 배로 키워야 하는가
        up_band = max(1080 / im.width, 900 / im.height)
        meta[p["id"]] = {"file": f"photos/{p['id']}.jpg", "w": im.width, "h": im.height,
                         "up_full": round(up_full, 2), "up_band": round(up_band, 2),
                         "low_res": up_full > 1.4 and up_band > 1.6}
    return meta


def _thumb_b64(path: Path):
    im = Image.open(path).convert("RGB")
    r = C.IMG_MAX_SIDE / max(im.size)
    if r < 1:
        im = im.resize((int(im.width * r), int(im.height * r)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=C.IMG_QUALITY)
    return base64.standard_b64encode(buf.getvalue()).decode("ascii"), im.width, im.height


def build_content(job: Path, job_input: dict):
    """사용자 메시지 내용(텍스트 + 사진)과 사진별 (가로, 세로)를 만든다."""
    facts = json.dumps(job_input["facts"], ensure_ascii=False)
    fixed = {k: v for k, v in job_input.get("fixed", {}).items() if k in ("since",)}   # 주소·전화·시간은 AI에 알려 줄 필요 없음
    head = (f"가게 이름: {job_input['store_name']}\n고정 정보(참고용, 글에 직접 쓰지 말 것): {json.dumps(fixed, ensure_ascii=False)}\n"
            f"FACTS(이 목록 밖의 내용은 쓰지 말 것):\n{facts}\n\n아래는 사진 {len(job_input['photos'])}장이다. 각 사진 앞의 id를 photo_id로 쓴다.")
    content = [{"type": "text", "text": head}]
    dims = []
    for p in job_input["photos"]:
        b64, w, h = _thumb_b64(job / "photos" / f"{p['id']}.jpg")
        hint = f" (사장님 hint: {p['hint']})" if p.get("hint") else ""
        note = f" (사장님 메모: {p['caption']})" if p.get("caption") else ""
        content.append({"type": "text", "text": f"사진 id={p['id']}{hint}{note}"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}})
        dims.append((w, h))
    return content, dims


# --------------------------------------------------------------------------- 비용 예상
def estimate(job: Path, job_input: dict) -> dict:
    content, dims = build_content(job, job_input)
    img_tokens = sum(int(w * h / 750) for w, h in dims)                           # 이미지 토큰 대략식(가로×세로÷750)
    text_chars = len(SYSTEM) + sum(len(b["text"]) for b in content if b["type"] == "text") + len(json.dumps(OUTPUT_SCHEMA))
    in_est = img_tokens + int(text_chars / 1.6)                                    # 한글 위주 글자 수 -> 토큰 대략
    how = "추정(글자 수·이미지 크기 기준)"
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            r = anthropic.Anthropic().messages.count_tokens(model=C.MODEL, system=SYSTEM, messages=[{"role": "user", "content": content}])
            in_est, how = r.input_tokens, "count_tokens(정확)"
        except Exception as e:                                                      # 키가 있어도 실패하면 추정값으로
            how = f"추정(count_tokens 실패: {type(e).__name__})"
    pin, pout = C.PRICES.get(C.MODEL, (None, None))
    worst = (in_est * pin + C.MAX_OUTPUT_TOKENS * pout) / 1e6 if pin else None
    return {"model": C.MODEL, "photos": len(dims), "image_tokens": img_tokens, "input_tokens": in_est, "how": how,
            "max_output_tokens": C.MAX_OUTPUT_TOKENS, "worst_cost_usd": worst, "limit_usd": C.MAX_COST_USD}


# --------------------------------------------------------------------------- 호출
def _log(job: Path, rec: dict) -> None:
    rec = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **rec}
    with open(job / "usage_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _cache_key(job_input: dict, job: Path) -> str:
    h = hashlib.sha256()
    h.update(json.dumps({"model": C.MODEL, "effort": C.EFFORT, "system": SYSTEM, "schema": OUTPUT_SCHEMA,
                         "store": job_input["store_name"], "facts": job_input["facts"],
                         "since": job_input.get("fixed", {}).get("since"),
                         "photos": [{k: p.get(k) for k in ("id", "hint", "caption")} for p in job_input["photos"]]},
                        ensure_ascii=False, sort_keys=True).encode("utf-8"))
    for p in job_input["photos"]:
        h.update((job / "photos" / f"{p['id']}.jpg").read_bytes())
    return h.hexdigest()[:24]


def draft(job: Path, job_input: dict, mock=None, force: bool = False, allow_cost: bool = False) -> dict:
    """AI 응답(사진 판정 + 장 구성 + 문구)을 돌려준다. 같은 입력이면 저장본을 쓴다."""
    if len(job_input["photos"]) > C.MAX_PHOTOS:
        raise SystemExit(f"[중단] 사진이 {len(job_input['photos'])}장입니다. 한 번에 {C.MAX_PHOTOS}장까지만 보냅니다(비용 상한).")
    cache = job / "ai_cache"
    cache.mkdir(exist_ok=True)
    key = _cache_key(job_input, job)
    cf = cache / f"{key}.json"
    if mock:                                                                         # 시험용: 녹화한 응답 사용, 호출 없음
        _log(job, {"kind": "mock", "note": "API 호출 없음"})
        return load_json(mock)
    if cf.exists() and not force:
        _log(job, {"kind": "cache_hit", "note": "저장된 결과 사용, API 호출 없음"})
        print("[저장된 결과 사용] 같은 입력이라 API를 부르지 않았습니다. (다시 받으려면 --force)")
        return load_json(cf)["parsed"]
    est = estimate(job, job_input)
    if est["worst_cost_usd"] is None:
        raise SystemExit(f"[중단] 모델 {C.MODEL}의 가격 정보가 없어 비용 상한을 검사할 수 없습니다. config.PRICES에 추가해 주세요.")
    if est["worst_cost_usd"] > C.MAX_COST_USD and not allow_cost:
        raise SystemExit(f"[중단] 이번 호출의 최악 예상 비용 ${est['worst_cost_usd']:.3f}가 상한 ${C.MAX_COST_USD:.2f}를 넘습니다. "
                         f"사진 수를 줄이거나 --allow-cost 로 허용하세요.")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("[중단] 환경변수 ANTHROPIC_API_KEY가 없습니다. (키는 코드나 파일에 쓰지 않습니다)")
    import anthropic
    client = anthropic.Anthropic(max_retries=2, timeout=120.0)
    content, _ = build_content(job, job_input)
    t0 = time.time()
    try:
        resp = client.messages.create(
            model=C.MODEL, max_tokens=C.MAX_OUTPUT_TOKENS, system=SYSTEM,
            messages=[{"role": "user", "content": content}],
            output_config={"effort": C.EFFORT, "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}})
    except anthropic.RateLimitError as e:
        raise SystemExit(f"[중단] 요청이 너무 많습니다(429). 잠시 뒤에 다시 시도하세요. {e.message}")
    except anthropic.AuthenticationError:
        raise SystemExit("[중단] API 키가 올바르지 않습니다.")
    except anthropic.APIConnectionError:
        raise SystemExit("[중단] 네트워크 오류입니다. 연결을 확인하고 다시 시도하세요.")
    except anthropic.APIStatusError as e:
        raise SystemExit(f"[중단] API 오류 {e.status_code}: {e.message}")
    u = resp.usage
    pin, pout = C.PRICES[C.MODEL]
    cost = (u.input_tokens * pin + u.output_tokens * pout) / 1e6
    _log(job, {"kind": "call", "model": C.MODEL, "request_id": getattr(resp, "_request_id", None), "input_tokens": u.input_tokens,
               "output_tokens": u.output_tokens, "est_cost_usd": round(cost, 4), "seconds": round(time.time() - t0, 1)})
    if resp.stop_reason == "refusal":
        raise SystemExit("[중단] AI가 요청을 거절했습니다. 사진이나 사실 내용을 확인하세요.")
    if resp.stop_reason == "max_tokens":
        raise SystemExit("[중단] 응답이 길이 상한에서 잘렸습니다. 사진 수나 사실 수를 줄이세요.")
    text = next(b.text for b in resp.content if b.type == "text")
    parsed = json.loads(text)
    save_json(cf, {"parsed": parsed, "usage": {"input": u.input_tokens, "output": u.output_tokens}})
    print(f"[완료] 입력 {u.input_tokens}토큰 · 출력 {u.output_tokens}토큰 · 예상 ${cost:.4f} · {time.time() - t0:.1f}초")
    return parsed


# --------------------------------------------------------------------------- 바이브 코딩용 안내서
def make_brief(job: Path, job_input: dict, meta: dict) -> tuple:
    """API 없이 코딩 에이전트(바이브 코딩)가 AI 단계를 대신할 때 읽는 안내서와 사진 목록판을 만든다.
    규칙(SYSTEM), 사실, 사진 정보, 응답 형식은 API 방식과 똑같다. 그래서 같은 검사기·제작을 그대로 쓴다."""
    from PIL import ImageDraw, ImageFont
    photos = job_input["photos"]
    tw, th, cols = 300, 300, 4
    rows = -(-len(photos) // cols)
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 10, rows * (th + 34) + 10), "#2a2a2a")
    d = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", 20)
    for i, p in enumerate(photos):
        im = Image.open(job / "photos" / f"{p['id']}.jpg").convert("RGB")
        im.thumbnail((tw, th))
        x, y = 10 + (i % cols) * (tw + 10), 10 + (i // cols) * (th + 34)
        sheet.paste(im, (x, y))
        m = meta[p["id"]]
        d.text((x, y + th + 4), f"{p['id']}  {m['w']}x{m['h']}" + ("  [저해상도]" if m["low_res"] else ""), fill="#ffe45c", font=font)
    sheet_path = job / "photo_sheet.png"
    sheet.save(sheet_path)
    facts = chr(10).join(f"| {f['id']} | {f['text']} | {f.get('source', '')} |" for f in job_input["facts"])
    plist = chr(10).join(f"- {p['id']}: {meta[p['id']]['w']}x{meta[p['id']]['h']}"
                      + (f", hint={p['hint']}" if p.get("hint") else "") + (f", 메모={p['caption']}" if p.get("caption") else "")
                      + (", **저해상도**" if meta[p['id']]["low_res"] else "") for p in photos)
    fx = job_input.get("fixed", {})
    md = f"""# 카드뉴스 작업 안내 · {job_input['store_name']}

이 파일은 **코딩 에이전트(바이브 코딩)**가 API 없이 AI 단계를 대신할 때 읽는다. 하는 일은 API 방식의 AI와 같고, 결과는 같은 검사기·제작·승인 표시를 거친다.

## 순서
1. `photo_sheet.png`를 열어 사진 {len(photos)}장을 직접 본다(번호가 사진 id).
2. 아래 [규칙]을 지켜 `response.json`을 쓴다. 형식은 [응답 형식] 참고. 예시: `cardnews/samples/mock_good.json`
3. `python -m app.cardnews draft {job.name} --from response.json` 실행(웹사이트 폴더에서 `data/cardnews/…` 작업 폴더 경로를 줄 것)
4. 차단 문제가 나오면 `response.json`(또는 `copy.json`)을 고쳐 다시 실행한다. 경고는 지우지 말고 사람에게 알린다.
5. 차단 문제가 0건이면 `python -m app.cardnews render {job.name}`으로 카드를 만든다(웹사이트 폴더에서 실행). 카드에는 승인 상태가 적히지 않으므로 승인 전에는 올리지 않는다.
6. 사람에게 사이트 승인 화면(`/app/c/번호/cards`)에서 카드를 확인·승인하도록 안내한다. **승인은 사이트에 로그인한 사장님이나 팀 담당자만 할 수 있고, 에이전트는 승인하지 못한다(승인 기능은 명령줄에 없다).**

## 규칙 (API 방식의 시스템 지시와 같음)
{SYSTEM}

## 사실 (FACTS, 이 밖의 내용은 쓰지 않는다)
| id | 내용 | 출처 |
|---|---|---|
{facts}

## 사진
{plist}

## 코드가 채우는 고정 정보 (글에 쓰지 않는다)
- 주소: {fx.get('address', '(없음)')} / 전화: {fx.get('phone', '(없음)')} / 영업시간: {fx.get('hours', '(없음)')} / 시작 연도: {fx.get('since', '(없음)')}

## 응답 형식 (JSON 스키마)
최상위는 `photos`, `slides`, `skipped` 세 칸이다. 모든 칸이 필수이며, 쓰지 않는 글자 칸은 `""`, 목록은 `[]`로 둔다. `_`로 시작하는 칸은 메모로 허용된다.
```json
{json.dumps(OUTPUT_SCHEMA, ensure_ascii=False, indent=1)}
```

## 비용·속도 (규칙 4, API를 쓰지 않아도 지킨다)
- 사진은 한 번에 {C.MAX_PHOTOS}장까지. 같은 입력으로 다시 쓰지 말고 `response.json`을 고쳐 쓴다.
- 사진을 볼 때는 원본 대신 `photo_sheet.png`(축소본)를 우선 본다. 세부 확인이 필요한 사진만 `photos/`의 파일을 연다.
"""
    brief_path = job / "brief.md"
    brief_path.write_text(md, encoding="utf-8")
    return brief_path, sheet_path
