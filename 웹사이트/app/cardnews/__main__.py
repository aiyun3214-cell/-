"""카드뉴스 자동 제작 명령. 작업 폴더(JOB)에는 input.json과 사진이 있어야 한다.

  python -m app.cardnews plan    JOB                    # AI를 부르지 않고 예상 비용만 보여 줌
  python -m app.cardnews brief   JOB                    # 바이브 코딩용: 작업 안내서(brief.md)와 사진 목록판(photo_sheet.png) 만들기
  python -m app.cardnews draft   JOB --from response.json  # 바이브 코딩: 코딩 에이전트가 쓴 응답을 초안으로 가져옴(API 호출 없음)
  python -m app.cardnews draft   JOB [--force] [--allow-cost] [--mock 응답.json]
                                                    # AI 초안(사진 분류 + 장 구성 + 문구) -> copy.json, review.html
  python -m app.cardnews check   JOB                    # 사실 검사를 다시 실행(문구를 고친 뒤)
  python -m app.cardnews render  JOB                    # 차단 문제가 없으면 카드로 그림 -> JOB/out/*.png
                                                    # 카드에는 승인 상태를 적지 않음. 게시 전에 사이트에서 승인

승인은 명령줄에서 할 수 없다. 사이트에 로그인한 사장님 또는 팀 담당자가 /app/c/<번호>/cards 에서 한다.
명령은 웹사이트 폴더에서 실행한다(작업 폴더 예: data/cardnews/c12).
"""
import argparse
import json
import sys
from pathlib import Path

from . import ai, approval as A, config as C, facts as F, review as R
from .models import check_shape, load_json, save_json


def _load(job: Path):
    inp_path = job / "input.json"
    if not inp_path.exists():
        raise SystemExit(f"[중단] {inp_path} 가 없습니다.")
    inp = load_json(inp_path)
    for k in ("store_id", "store_name", "facts", "photos"):
        if k not in inp:
            raise SystemExit(f"[중단] input.json에 '{k}'가 없습니다.")
    ids = [p["id"] for p in inp["photos"]]
    if len(ids) != len(set(ids)):
        raise SystemExit("[중단] 사진 id가 겹칩니다.")
    meta = ai.prepare_photos(job, inp)
    return inp, meta


def _print_issues(issues):
    for lv, w, m in issues:
        print(f"  [{'차단' if lv == 'blocker' else '확인'}] {w}: {m}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cardnews", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["plan", "brief", "draft", "check", "render"])
    ap.add_argument("job")
    ap.add_argument("--force", action="store_true", help="저장된 결과가 있어도 AI를 다시 부름")
    ap.add_argument("--allow-cost", action="store_true", help="비용 상한을 넘어도 허용")
    ap.add_argument("--mock", help="시험용: 녹화한 응답 파일을 쓰고 API는 부르지 않음")
    ap.add_argument("--from", dest="from_file", help="바이브 코딩: 코딩 에이전트가 쓴 response.json을 초안으로 가져옴(API 호출 없음)")
    a = ap.parse_args(argv)
    job = Path(a.job).resolve()
    inp, meta = _load(job)

    if a.cmd == "plan":
        e = ai.estimate(job, inp)
        print(f"모델 {e['model']} · 사진 {e['photos']}장 (긴 변 {C.IMG_MAX_SIDE}px로 줄여 전송)")
        print(f"입력 토큰 약 {e['input_tokens']:,} (그중 이미지 약 {e['image_tokens']:,}) · {e['how']}")
        print(f"출력 상한 {e['max_output_tokens']:,}토큰 · 호출 1회")
        if e["worst_cost_usd"] is not None:
            print(f"최악 예상 비용 ${e['worst_cost_usd']:.3f} (상한 ${e['limit_usd']:.2f}) · {C.PRICE_NOTE}")
            print("상한 안: 호출 가능" if e["worst_cost_usd"] <= e["limit_usd"] else "상한 초과: --allow-cost 가 필요합니다")
        cache_hit = any((job / "ai_cache").glob("*.json")) if (job / "ai_cache").exists() else False
        print("저장된 결과가 있으면 호출하지 않고 그것을 씁니다." if cache_hit else "저장된 결과 없음: draft를 실행하면 1회 호출합니다.")
        return 0

    if a.cmd == "brief":
        b, s = ai.make_brief(job, inp, meta)
        print(f"작업 안내서: {b}\n사진 목록판: {s}")
        print("코딩 에이전트는 이 두 파일을 읽고 response.json을 쓴 뒤 'draft --from response.json'을 실행합니다.")
        return 0

    if a.cmd == "draft":
        if a.from_file:                                  # 바이브 코딩: 에이전트가 쓴 응답(API 호출 없음)
            src = Path(a.from_file)
            if not src.is_absolute() and not src.exists():
                src = job / a.from_file
            if not src.exists():
                raise SystemExit(f"[중단] 응답 파일이 없습니다: {a.from_file}")
            result, source = load_json(src), "agent"
            ai._log(job, {"kind": "agent", "note": "코딩 에이전트가 쓴 응답을 가져옴, API 호출 없음"})
        else:
            result = ai.draft(job, inp, mock=Path(a.mock) if a.mock else None, force=a.force, allow_cost=a.allow_cost)
            source = "mock" if a.mock else "api"
        shape = check_shape(result)
        if shape:
            print("[중단] 응답 형식이 맞지 않습니다:")
            for e in shape[:15]:
                print("  -", e)
            raise SystemExit(2)
        old = load_json(job / "copy.json") if (job / "copy.json").exists() else None
        copy = {"source": source, "photos": result["photos"], "slides": result["slides"], "skipped": result.get("skipped", [])}
        save_json(job / "copy.json", copy)           # 새 초안으로 copy.json을 덮어쓴다
        issues = F.validate(copy, inp, meta)
        log = job / "usage_log.jsonl"
        usage = ""
        if log.exists():
            calls = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
            real = [c for c in calls if c.get("kind") == "call"]
            usage = f"API 호출 누적 {len(real)}회 · 예상 비용 ${sum(c.get('est_cost_usd', 0) for c in real):.4f}"
        p = R.build_review(job, copy, inp, meta, usage)
        print(f"초안 {len(copy['slides'])}장 -> {job / 'copy.json'}")
        print(f"문구·근거 화면: {p}")
        _print_issues(issues)
        print(f"차단 {sum(1 for i in issues if i[0] == 'blocker')}건 · 확인 {sum(1 for i in issues if i[0] == 'warn')}건")
        return 0

    if not (job / "copy.json").exists():
        raise SystemExit("[중단] copy.json이 없습니다. 먼저 draft를 실행하세요.")
    copy = load_json(job / "copy.json")

    if a.cmd == "check":
        issues = F.validate(copy, inp, meta)
        R.build_review(job, copy, inp, meta)
        _print_issues(issues)
        ok, why = R.gate(copy, inp, meta, job)
        print(("제작 가능: " if ok else "제작 불가: ") + why)
        return 0

    if a.cmd == "render":
        ok, why = R.gate(copy, inp, meta, job)
        if not ok:
            raise SystemExit(f"[제작 불가] {why}")
        from . import render as RD
        approved = A.is_approved(job, copy, inp)
        out = RD.render(job, copy, inp, meta)
        print(why)
        print(f"카드 {len(copy['slides'])}장 -> {out} ({'승인됨' if approved else '승인 전'})")
        warns = [x for x in F.validate(copy, inp, meta) if x[0] == "warn"]
        if warns:
            print("남은 경고(승인하는 사람이 사실과 맞는지 확인):")
            _print_issues(warns)
        if not approved:
            print("※ 승인은 사이트 로그인 후 /app/c/<번호>/cards 에서 합니다. 승인 전 카드는 올리지 않습니다.")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
