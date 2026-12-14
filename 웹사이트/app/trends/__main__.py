"""명령줄.
  python -m app.trends add <URL> [--field 패션] [--rank 1] [--title ...] [--thumbnail https://...]
  python -m app.trends list
  python -m app.trends frames <id>                       분석용 근거 이미지 받기(유튜브 전용)
  python -m app.trends import-analysis <id> <json 경로>
  python -m app.trends export-list                       영상 목록을 data/trend_videos.json으로 저장
  python -m app.trends import-list                       그 파일의 영상을 DB에 넣기(받은 사람용)
"""
import argparse
import json
import sys

from ..db import SessionLocal
from . import net, service


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.trends")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="영상 URL 추가(같은 영상이면 갱신)")
    a.add_argument("url")
    a.add_argument("--field")
    a.add_argument("--rank", type=int)
    a.add_argument("--title", help="자동 수집이 안 될 때 직접 넣는 제목")
    a.add_argument("--thumbnail", help="자동 수집이 안 될 때 직접 넣는 썸네일 주소")
    a.add_argument("--no-embed", action="store_true", help="임베드가 막힌 영상으로 표시(모달에 원본 링크만 보임)")
    a.add_argument("--embed", action="store_true", help="임베드 가능으로 되돌림")
    sub.add_parser("list", help="저장된 영상 목록")
    f = sub.add_parser("frames", help="분석용 근거 이미지 받기")
    f.add_argument("id", type=int)
    i = sub.add_parser("import-analysis", help="분석 JSON을 검사하고 저장")
    i.add_argument("id", type=int)
    i.add_argument("json_path")
    sub.add_parser("export-list", help="영상 목록을 data/trend_videos.json으로 저장")
    sub.add_parser("import-list", help="data/trend_videos.json의 영상을 DB에 넣기")
    args = ap.parse_args(argv)

    service.ensure_table()
    with SessionLocal() as db:
        try:
            if args.cmd == "add":
                row = service.upsert(db, args.url, args.field, args.rank, args.title, args.thumbnail,
                                 False if args.no_embed else (True if args.embed else None))
                print(f"저장: id={row.id} 순위={row.rank} 분야={row.field} 플랫폼={row.platform}/{row.kind}")
                print(f"  제목: {row.title}")
                print(f"  썸네일: {row.thumbnail_url}")
                print(f"  임베드: {'가능' if row.embeddable else '막힘(모달에 원본 링크만 표시)'}")
            elif args.cmd == "list":
                for it in service.list_items(db):
                    print(f"{it['id']:>3} 순위={it['rank']} [{it['field']}] {it['platform_label']} "
                          f"분석={'있음' if it['analysis'] else '없음'} | {it['title']}")
            elif args.cmd == "frames":
                row = db.get(service.TrendVideo, args.id)
                if row is None:
                    raise ValueError(f"id {args.id} 영상이 없습니다.")
                paths = service.fetch_youtube_frames(row)
                print(f"{len(paths)}장 저장: {service.ANALYSIS_INPUT_DIR / row.video_id}")
                for p in paths:
                    print("  ", p)
            elif args.cmd == "export-list":
                print(f"{service.export_list(db)}개 저장: {service.LIST_PATH}")
            elif args.cmd == "import-list":
                added, skipped = service.import_list(db)
                print(f"{added}개 넣음, {skipped}개는 이미 있어 건너뜀")
            elif args.cmd == "import-analysis":
                row = service.import_analysis(db, args.id, args.json_path)
                print(f"분석 저장: id={row.id} 모델={row.analysis_model}")
        except service.NeedManual as e:
            print(f"[직접 입력 필요] {e}")
            for n in e.notes:
                print("  -", n)
            print("  다시 실행: add <URL> --title \"제목\" --thumbnail \"https://이미지주소\"")
            return 2
        except (ValueError, net.UrlNotAllowed, net.FetchError, OSError, json.JSONDecodeError) as e:
            print(f"[오류] {e}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
