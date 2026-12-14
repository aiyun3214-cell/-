"""승인: 사이트에 로그인한 사람(가게 주인 또는 팀 담당자)이 만들어진 카드를 확인하고 승인한다.

- 승인한 사람은 사이트의 로그인 정보로 정해진다(이름을 따로 입력하지 않음). 이 모듈은 사이트가 넘겨 준 who를 기록만 한다.
  who = {"member_id": 번호, "name": 이름, "email": 이메일, "role": "owner"(가게 주인) | "staff"(팀 담당자)}
- 명령줄에는 승인 기능이 없다(누가 실행했는지 알 수 없기 때문).
- 승인에는 내용의 지문(해시)이 저장된다. 승인 뒤에 문구·사진·주소가 바뀌면 승인이 무효가 되고,
  다시 승인해야 한다. 카드 그림에는 승인 상태를 적지 않는다.
승인 기록은 작업 폴더의 approval.json에 남는다.
"""
import time
from pathlib import Path

from . import facts as F
from .models import content_hash, load_json, save_json

ROLES = {"owner": "사장님", "staff": "팀 담당자"}


def read(job: Path):
    p = Path(job) / "approval.json"
    return load_json(p) if p.exists() else None


def state(job: Path, copy: dict, job_input: dict) -> dict:
    """{'status': 'none'|'approved'|'changed', 'record': 승인 기록 또는 None}"""
    rec = read(job)
    if not rec:
        return {"status": "none", "record": None}
    if rec.get("hash") != content_hash(copy, job_input):
        return {"status": "changed", "record": rec}
    return {"status": "approved", "record": rec}


def is_approved(job: Path, copy: dict, job_input: dict) -> bool:
    return state(job, copy, job_input)["status"] == "approved"


def approve(job: Path, copy: dict, job_input: dict, photos_meta: dict, who: dict) -> dict:
    """승인을 기록한다. 사실 검사에서 차단 문제가 있으면 승인할 수 없다."""
    if who.get("role") not in ROLES or not who.get("member_id"):
        raise PermissionError("승인할 수 있는 사람이 아닙니다.")
    blockers = [i for i in F.validate(copy, job_input, photos_meta) if i[0] == "blocker"]
    if blockers:
        raise ValueError(f"해결되지 않은 문제 {len(blockers)}건이 있어 승인할 수 없습니다.")
    rec = {"member_id": who["member_id"], "name": who.get("name", ""), "email": who.get("email", ""), "role": who["role"],
           "at": time.strftime("%Y-%m-%d %H:%M"), "hash": content_hash(copy, job_input)}
    save_json(Path(job) / "approval.json", rec)
    return rec


def revoke(job: Path) -> None:
    p = Path(job) / "approval.json"
    if p.exists():
        p.unlink()
