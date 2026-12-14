"""산출문서 3종을 양식(hwpx)에서 만든다.

  산출문서양식/테이블명세서_팀명.hwpx              → 산출문서/테이블명세서_개치네쒜.hwpx
  산출문서양식/데이터베이스요구사항분석서_팀명.hwpx  → 산출문서/데이터베이스요구사항분석서_개치네쒜.hwpx
  산출문서양식/데이터_명세서_양식.hwpx              → 산출문서/데이터_명세서_개치네쒜.hwpx

테이블·컬럼은 supabase/migrations/*.sql 과 docs/DB설계서.md 를 읽어 만든다(손으로 옮겨 적지 않는다).
요구사항·데이터 목록은 이 파일의 REQS, DATASETS 를 고친 뒤 다시 실행한다. 원본 양식은 수정하지 않는다.

실행:  .venv\\Scripts\\python.exe -I tools\\build_deliverables.py [--team 팀명] [--author 이름] [--only table|req|data]
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schema_spec as S  # noqa: E402
from hwpx_forms import Form, Table, dump_text  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FORMS = ROOT / "산출문서양식"
OUT = ROOT / "산출문서"

DEFAULT_TEAM = "개치네쒜"   # 양식 파일 이름의 "_팀명" 자리와 데이터 명세서의 팀 명 칸에 쓴다
PROJECT_NAME = "상권·재고·트렌드 데이터 기반 소상공인 AI 마케팅 지원 서비스"  # 팀 기획서의 과제명
PRESENT_DATE = "2026. 12. 10. ~ 12. 16."   # 팀 문서 표지의 날짜(발표 기간)
MENTEES = "조윤혁, 정우석, 윤영남, 윤순관"   # 팀이 문서에 적은 멘티 이름

import design_content as D  # noqa: E402

# 테이블 이름·한글 이름·설명·컬럼 한글 이름은 tools/design_content.py 에 있다(설계서와 같은 원본).
ORDER = D.ORDER
TABLE_META = {t["name"]: (t["kr"], t["purpose"].replace("`", "")) for t in D.TABLES}  # 테이블명(한글), 설명
LOGICAL: dict[str, str] = {}
LOGICAL_BY_TABLE = {(t["name"], c[0]): c[1] for t in D.TABLES for c in t["cols"]}

# 요구사항 정의서: (ID, 구분, 요구사항명, 상세 내용, 출처, 관련 테이블)
# ID·이름은 팀의 요구사항정의서(산출문서/요구사항정의서_*.hwpx)와 같게 둔다. 상세·관련 테이블은 지금 DB(31개 표)에 맞춘다.
REQS = [
    ("FR-AD-001", "기능", "회원가입·로그인", "이메일로 가입하고 로그인한다. 가입 확인 메일과 비밀번호 확인은 인증 서비스(Supabase Auth)를 쓸 수 있고, DB에는 이름·이메일·Auth 사용자 ID만 둔다. 로그인 상태는 쿠키와 맞춰 본다. 웹사이트는 아직 이 DB에 연결하지 않았다.", "웹사이트", "members, member_sessions"),
    ("FR-AD-002", "기능", "가게 정보 등록", "지역(구·행정동), 업종, 홍보할 플랫폼, 가게 이름·메뉴를 등록하고 사진·영상을 올린다. 올린 파일은 서버 폴더에 두고 DB(campaigns, campaign_files)에는 이름·크기만 둔다. 가게 메뉴를 담을 칸은 화면 설계에 맞춰 추가한다.", "웹사이트", "members(내 가게 칸), campaigns, campaign_files"),
    ("FR-MA-001", "기능", "상권 데이터 적재", "상가(상권)정보, 행정동 인구·연령, 유동인구, 사업체·종사자, 폐업자 자료를 기준 시점과 함께 DB에 저장한다. 상가는 공공데이터 API로 매달 비교해 달라진 것만 반영하는 n8n 워크플로를 시험했고, 유동인구(소상공인365)는 자동 수집이 안 돼 파일을 직접 적재한다. 자료 활용 범위: 상가는 2026-09 최신 기준 현황(분기 자료를 더하면 추세로 확장), 유동인구는 한 달 자료로 동 사이 상대 비교, 폐업은 구 단위 연 합계로 구별 규모 비교, 사업체는 2020~2024년 동 단위 추세(2024년 남구 제외)에 활용한다.", "기획서", "stores, store_road, dong_population, dong_population_age, dong_floating_population, dong_business_stats, gu_closure_stats, data_meta"),
    ("FR-MA-002", "기능", "상권 지표 계산", "250m 격자 밀집, 반경 300m 같은 업종 경쟁 수와 등급(세부 업종 14종), 중분류 업종 다양성, 시군구 입지계수를 계산해 저장한다. 점포 수나 지표가 바뀌면 다시 계산한다.", "기획서", "metric_store_grid, metric_grid, metric_competition, metric_comp_summary, metric_diversity, metric_lq"),
    ("FR-MA-003", "기능", "동·업종 상권 보고서", "행정동과 업종을 고르면 점포 구성, 경쟁, 밀집, 인구·유동인구를 요약과 상세 보고서로 보여 준다. 점포가 있는 동×업종 1,266개 보고서를 n8n이 미리 만들어 저장했다(본문은 DB 통계로 규칙대로, 끝의 AI 해설만 OpenAI). 상세 보고서의 열람 조건(로그인한 회원 전체 또는 열람 권한을 받은 사람)은 서비스 정책이 정해지면 반영한다.", "기획서, 웹사이트", "analysis_reports, stores, store_road, dong_population, dong_population_age, dong_floating_population, dong_business_stats, gu_closure_stats, metric_*"),
    ("FR-PO-001", "기능", "홍보 게시글 작성", "확인된 가게 사실과 사진으로 인스타그램 카드뉴스·캡션, 네이버 블로그 글을 만든다. 글을 쓸 때 참고하는 자료(업종별 SNS 관심도, 인기 해시태그, 트렌드 요약)는 n8n이 주기적으로 모으도록 만들었으나 업종 수집은 구성을 마쳤고 끝까지 도는지 보완하는 중이라 해당 표는 곧 채워진다. 신청 내용은 content_requests에 저장한다(표는 있고 비어 있음).", "기획서", "content_requests, content_references, sns_keyword_stats, sns_trend_posts"),
    ("FR-PO-002", "기능", "사실 검사와 승인", "근거 없는 숫자·단정 표현을 걸러 내고, 점주 또는 담당자가 승인한 결과만 게시용으로 쓴다. 승인 이력은 신청 상태 이력 표에 남기며, 점주 승인자·동의 기록을 담을 칸은 서비스 연결 단계에서 추가한다.", "기획서", "content_request_events, content_requests"),
    ("FR-PO-003", "기능", "게시 지원", "게시는 점주가 직접 한다. 블로그는 글쓰기 화면에 내용을 채운 뒤 발행 전에 멈춘다. 공식 블로그 API가 없어 Chrome 로그인 자동화를 쓰는데, 네이버 약관에 맞는 사용 범위는 확인해 정한다.", "기획서", "content_requests"),
    ("FR-EV-001", "기능", "매출·재고 입력", "지난주 매출·손님 수와 주요 재료의 남은 양·사용 기한을 직접 입력한다. 재고표·메모 사진을 올리면 AI(GPT)가 읽어 칸을 채우고, 점주가 확인한 값만 저장한다. 이 입력을 담는 표는 화면 설계에 맞춰 추가할 예정이다.", "기획서, 웹사이트", "(추가 예정) 매출·재고 입력 표"),
    ("FR-EV-002", "기능", "이벤트 시안과 손익 계산", "남는 재료·넉넉한 재료·손님 유치 시안을 내고, 손님이 늘지 않을 때의 손해와 본전 손님 수를 계산한다. 손해 한도(예상 순이익의 10% 등)와 시안 규칙은 시연용 기본값이며 실제 가게 자료로 보정한다. 시안을 담는 표는 화면 설계에 맞춰 추가할 예정이다.", "기획서, 화면 시안", "(추가 예정) 이벤트 시안 표"),
    ("FR-EV-003", "기능", "이벤트 알림 글", "점주가 고른 시안의 내용·기간·조건으로 게시글과 매장 안내문을 만든다.", "기획서, 화면 시안", "(추가 예정) 이벤트 시안 표"),
    ("FR-SF-001", "기능", "트렌드 영상 랭킹", "트렌드 영상의 순위·분야·플랫폼과 형식(훅·컷 리듬·전환·구도·자막)을 보여 준다. 지금 표에는 팀이 고른 영상 10건과 n8n이 모은 인스타그램 영상 146건이 있고 모두 검수 대기 중이며, 유튜브 쇼츠 자동 수집은 일일 호출 한도가 초기화되면 이어서 수집한다. 영상 파일은 저장하지 않고 주소·썸네일 주소만 둔다.", "기획서, 웹사이트", "trend_videos, video_trend_reports"),
    ("FR-SF-002", "기능", "촬영 가이드", "고른 형식을 컷별 촬영 순서와 구도 안내로 보여 준다. 가이드·실루엣은 DB가 아니라 파일로 관리한다.", "웹사이트", "trend_videos"),
    ("FR-SF-003", "기능", "영상 올리기와 편집", "올린 원본으로 컷 편집·세로 화면·자막을 적용한 릴스를 만든다. 올린 영상과 결과 파일은 서버 폴더에 두고 DB에는 이름·크기만 둔다.", "웹사이트", "파일 저장소, campaign_files"),
    ("FR-MG-001", "기능", "관리자 화면", "회원·신청·트렌드 영상을 관리하고 열람 권한 부여와 작업 기록을 남긴다. 화면은 아직 없고 표만 만들어 두었다(관리자 계정, 작업 기록, 열람 권한, 신청 상태 이력, 영상 검수 칸).", "기획서", "admin_users, admin_audit_log, access_grants, content_request_events, trend_videos, content_requests"),
    ("NFR-AN-001", "비기능", "데이터 출처·기준 시점 기록", "자료마다 출처와 기준 시점을 문서에 기록하고 보고서에 기준 시점을 밝힌다. DB의 data_meta에는 적재 시각을 두고, 이용 조건은 문서에 함께 기록한다. 유동인구·KOSIS·SNS 수집기의 이용 조건은 확인이 끝나는 대로 반영한다.", "기획서", "data_meta"),
    ("NFR-AN-002", "비기능", "플랫폼·저작권 준수", "참고 영상·글은 주소와 형식 정보를 중심으로 쓰고 원본을 재사용하지 않는다. SNS 게시물은 작성자 이름·계정 아이디를 저장하지 않고 본문은 앞 500자만 분석용으로 둔다. 방문 후기 형식의 글은 만들지 않는다. 수집기·유튜브 API의 이용 조건은 확인 중이다.", "기획서", "trend_videos, sns_trend_posts, content_references"),
    ("NFR-DE-001", "비기능", "개인정보 보호와 접근 통제", "비밀번호는 해시 또는 인증 서비스에만 두고, 모든 표에 RLS를 켜서(마이그레이션 SQL로 설정) 서버·n8n만 서버 키로 접근하게 한다. 서버 키는 화면 코드에 넣지 않는다. CSV로 넣은 점포명(stores.name)에는 개인 이름 상호가 있어 서비스 공개 전에 가릴지 정해야 한다.", "설계", f"(전체 {len(D.ORDER)}개)"),
    ("NFR-DE-002", "비기능", "쉬운 사용", "휴대폰 화면에서 한 단계에 한 가지만 묻고, 입력 항목을 최소로 한다. 입력 칸 수 같은 측정 기준은 화면 시험 때 정한다.", "설계", "-"),
    ("NFR-DV-001", "비기능", "AI 사실 제한", "AI는 통계·가게 사실에 있는 숫자만 쓰며, 효과를 보장하는 표현을 만들지 않는다. 보고서는 본문과 숫자를 규칙으로 만들고 AI는 해설만 쓰며, 통계에 없는 숫자(두 자리 이상)가 있으면 그 글을 버린다(2026-12-03 보고서 1,266개 중 AI 해설 1,209개).", "기획서", "analysis_reports, content_references, video_trend_reports"),
    ("NFR-DV-002", "비기능", "AI 비용 관리", "AI 호출 전 예상 비용을 계산하고 건당·기간별 상한을 둔다. OpenAI 사용량 한도를 먼저 걸어 비용을 관리하고, 앱 안의 상한은 서비스 연결 단계에서 구현한다. API 키는 n8n 인증 정보·환경변수로만 전달한다.", "기획서", "-"),
    ("NFR-TS-001", "비기능", "지표 검증", "상권 지표는 다른 방식(n8n의 같은 수식 재계산)으로 대조해 DB 값과 같음을 확인했고, 적재 행 수와 합계를 확인한다. 팀이 미리 계산한 값과는 격자 수가 2,629 대 2,620으로 소폭 달라 원인을 확인한 뒤 정리한다.", "설계", "stores, metric_*, dong_business_stats"),
    ("NFR-TS-002", "비기능", "콘텐츠 검증", "게시글 문장과 근거 사실의 대응, 금지 표현, 영상 편집 결과를 점검한다.", "기획서", "content_request_events"),
]

# 데이터 명세서: 이름, 출처, 유형, 형식, 규모, 주요 구성, 샘플, 활용 목적, 활용 방법, 현재 단계, 활용 여부
DATASETS = [
    ("소상공인시장진흥공단 상가(상권)정보",
     "공공데이터포털 파일데이터 15083033(분기 갱신, CSV)과 오픈API 15012005(실시간). 이용허락범위 제한 없음, 무료.",
     "정형 데이터 (업소 위치·업종)", "CSV (파일), JSON·XML (API)",
     "전국 CSV 16개 지역 파일(약 1.4GB, 기준 2026-09). 웹사이트는 광주·전남을 적재하며, 지금 DB에는 광주 5개 구 76,445곳만 넣었다. 2026-09 최신 기준 현황이며, 이후 분기 자료를 더하면 변화·추세 분석으로 확장할 수 있다. 2026-12-03 API(행정동별)로 광주 96개 동을 다시 받아 DB와 비교한 결과 76,445곳이 모두 같았다.",
     "상호, 지점명, 업종 대·중·소 코드·이름, 시군구·행정동 코드, 주소, 좌표(위도·경도), 상가업소번호. API는 개인 이름 상호를 '***'로 가려 준다.",
     "광주 동구 업소 수 9,490곳(API 시험 호출 1건, 상호 생략)",
     "동 단위 상권 분석 보고서의 기본 재료. 점포 수, 밀집, 경쟁 강도, 입지계수 계산",
     "분석 (격자·반경·입지계수) / 서비스 구현", "DB 적재 완료 (2026-12-02, 광주 5개 구 76,445행). API로 매달 비교·갱신하는 n8n 워크플로 시험 완료(2026-12-03)", "활용 중"),
    ("행정동별 주민등록 인구 및 세대현황",
     "행정안전부 주민등록 인구통계(jumin.mois.go.kr), 기준 2026-10. 웹사이트 data/dong_population.csv.",
     "정형 데이터 (인구·세대)", "CSV",
     "광주 행정동 96개 (같은 자료의 다른 폴더 파일 기준 합계 인구 1,382,316명).",
     "행정동 코드, 시군구 코드, 동 이름, 인구, 세대수, 기준월. 거주지 기준이며 유동인구가 아니다.",
     "없음 (동별 합계 값만 있어 개인 식별 정보 없음)",
     "인구 1,000명당 점포 수, 상권 규모 대비 경쟁 지표",
     "분석 / 서비스 구현", "DB 적재 완료 (2026-12-02, 96행)", "활용 중"),
    ("행정동별 성별·연령별 주민등록 인구",
     "행정안전부 행정동 성별·연령별 인구현황(공공데이터포털 15097972, odcloud API, 월별 파일). 인증키는 공공데이터포털 일반 인증키.",
     "정형 데이터 (인구)", "JSON (API)",
     "월별 파일마다 전국 행정동 약 3,600개. 광주 5개 구 96개 동만 사용(2026-10, 합계 인구 1,382,316명).",
     "행정기관코드, 읍면동명, 계·남·여, 0~110세 이상 남녀별 인구. 10세 단위로 묶어 저장하고 연령별 합이 총인구와 같은지 검사.",
     "없음 (동별 집계 값만 있어 개인 식별 정보 없음)",
     "동네의 연령대 구성(예: 20대가 많은 동)을 보여 주고 업종·콘텐츠 추천에 활용",
     "분석 / 서비스 구현", "DB 적재 완료 (2026-12-02, 96행)", "활용 예정"),
    ("소상공인365 지역별 유동인구현황 (팀이 받은 파일)",
     "소상공인365 빅데이터(bigdata.sbiz.or.kr) > 통계 > 지역별 유동인구현황, 행정동 기준(통신사 제공 데이터). 팀이 화면에서 받아 정리한 파일 data/광주_동별_유동인구.xlsx(2026-12-02 조회). 저장·재가공·공개 허용 범위는 확인 필요.",
     "정형 데이터 (유동인구)", "XLSX (시트 2개: 동별, 구별 합계)",
     "광주 5개 구 96개 동, 2026-09 한 달 한 번뿐. 광주 합계 8,463,570. 동 사이 상대 비교에 활용하고 거주 인구(주민등록)와 구분해 보여 준다.",
     "구, 행정동, 유동인구수, 업소수, 남·여, 10대~60대 이상 6개 연령대. 행정동 코드는 없어 구·동 이름으로 코드를 붙임. 10세 미만은 없음.",
     "없음 (동별 집계 값만 있어 개인 식별 정보 없음)",
     "동 단위 보고서에 유동인구와 연령 구성을 더하고, 주민등록 인구(거주지)와 구분해 보여 줌",
     "분석 / 서비스 구현", "DB 적재 완료 (2026-12-02, 96행, 합계 검증 완료). API가 데이터를 주지 않아 자동 수집은 불가, 매달 파일 적재", "활용 예정"),
    ("숏폼 영상 원자료 (팀 제공 엑셀)",
     "팀 제공 파일 '숏폼_최근2주_원자료.xlsx'. 저장소의 숏폼분석 폴더에 수집 스크립트가 있음. 수집 방법과 서비스 이용 조건은 확인 필요(일부 행의 수집 경로에 로그인 계정 추천이 있음).",
     "정형 데이터 (영상 링크·통계) / 텍스트", "XLSX (시트 3개)",
     "유튜브 쇼츠 476건, 인스타 릴스 27건, 틱톡 38건 (총 541건). 게시 기간 2026-11-11 ~ 2026-11-26.",
     "영상 ID·링크, 작성자, 게시시각, 길이, 조회·좋아요·댓글·공유·저장 수, 해시태그, 캡션·제목. 순위·분야·형식 분석은 없음.",
     "유튜브 쇼츠 1건 예: 길이 25초, 조회 9,738, 좋아요 272, 댓글 6 (작성자·제목은 생략)",
     "랭킹의 재료로 보관하고, 점수 순으로 골라 분야·형식 분석을 붙여 랭킹 작성. 해시태그는 키워드 집계에 활용 가능",
     "분석 (점수·순위 계산) / 서비스 구현", "확보 완료 (DB 표는 비어 있어 지웠음, 적재 전)", "활용 예정"),
    ("행정동별 산업별 사업체수·종사자수",
     "KOSIS \"산업별 동별 사업체수 및 종사자수\" CSV 5개(구별). 발표 기관과 이용 조건(저장·재가공·공개)은 확인 필요.",
     "정형 데이터 (사업체·종사자 통계)", "CSV (cp949)",
     "광주 5개 구 96개 동, 2020~2024년(남구는 2020~2023), 산업 대분류 20종. 값이 비어 있는 셀 약 2,300개(비밀보장·해당 없음).",
     "행정동, 연도, 산업, 사업체수, 종사자수(남·여는 합계 산업만), 여성 대표자 사업체수.",
     "없음 (동별 집계 값만 있음)",
     "낮에 일하는 사람(직장인구 대용)으로 일터형·거주형 동 구분, 음식·숙박 사업체로 상가정보 교차 검증(순위상관 0.99), 5년 추세. 행정동 개편 구간은 주의",
     "분석 / 서비스 구현", "DB 적재 완료 (2026-12-02, 8,438행)", "활용 예정"),
    ("구별 폐업자 현황",
     "KOSIS 폐업자 현황(시·군·구) CSV(표 번호 9.8.16). 발표 기관과 이용 조건은 확인 필요.",
     "정형 데이터 (폐업자 수)", "CSV (cp949)",
     "광주 5개 구, 2023~2025년 연 단위·전 업종 합계. 법인·개인사업자(일반·간이·면세)별. 2025년 값의 확정 여부는 갱신 때 확인한다.",
     "구, 연도, 폐업자 총계, 법인, 개인사업자 소계와 유형별 폐업자 수.",
     "없음 (구 단위 집계 값만 있음)",
     "발표의 폐업 현황과 구별 폐업 규모 비교. 폐업률이 아니며 사업체 100곳당 폐업자는 참고 비율로만 사용",
     "분석 / 서비스 구현", "DB 적재 완료 (2026-12-02, 15행)", "활용 예정"),
    ("트렌드 영상 목록",
     "팀이 고른 영상 주소 10건과 oEmbed로 받은 제목·썸네일 주소. 웹사이트 data/trend_videos.json. 영상 파일은 저장하지 않음.",
     "정형 데이터 (영상 주소·메타 정보)", "JSON",
     "팀이 고른 10건 + n8n으로 모은 인스타그램 영상 146건 = 156행(2026-12-03).",
     "영상 주소, 플랫폼, 영상 ID, 제목, 썸네일 주소, 분야, 순위, 형식 분석(JSON), 분석 모델·시각, 조회수·좋아요·댓글·길이·올린 일시·검색어(n8n이 모은 영상).",
     "없음 (공개 영상 주소의 메타 정보만 있음)",
     "랭킹 화면, 촬영 가이드, 콘텐츠 신청의 형식 선택",
     "서비스 구현", "DB 적재 완료 (2026-12-03, 156행)", "활용 중"),
    ("SNS 게시물 (데이터 수집기: 네이버 블로그·인스타그램)",
     "데이터 수집기(sns-data-collector.vercel.app)가 쓰는 SOMETREND 문서 검색 API(qt.some.co.kr, GetKeywordDocuments, 인증키 없음). 공개 안내문이 없는 주소이며 저장·재가공·공개 허용 범위는 확인 필요.",
     "텍스트 + 정형 데이터 (게시물 정보)", "JSON (API)",
     "업종 14개(광주 한정, 최근 14일, 2주마다)와 트렌드 키워드(예: 치이카와, 최근 7일, 매주). 시험: 치이카와 7일간 블로그 11,796건·인스타그램 3,453건 중 반응 상위 20건씩 정리.",
     "게시일, 제목(블로그), 본문 앞 500자, 태그·해시태그, 좋아요·댓글, 계정 규모(방문자·팔로워), 계정 분야, 영상 여부. 작성자 이름·계정 아이디는 저장하지 않음.",
     "인스타그램 게시물 1건 예: 좋아요 15,851, 댓글 81, 태그 5개, 영상 게시물 (작성자·본문 생략)",
     "게시글을 만들 때 참고하는 자료(자주 쓰는 해시태그, 트렌드 요약, 작성 아이디어)와 보고서의 SNS 관심도",
     "분석 (게시물 수·해시태그 집계) / OpenAI 요약 / 서비스 구현", "수집·정리 시험 완료, DB 표 생성 완료(0행). 업종 수집은 n8n에서 끝나지 않아 보류, 저장 전", "활용 예정"),
    ("유튜브 쇼츠 (YouTube Data API v3)",
     "Google YouTube Data API v3(search.list, videos.list), 지역 KR. API 키 사용. 검색은 하루 한도(쿼터)가 있어 시험 중 한도를 넘겼음. 영상 내용의 저장·재사용 조건은 확인 필요.",
     "정형 데이터 (영상 정보·통계)", "JSON (API)",
     "주제(업종 14개 + 트렌드 키워드)마다 최근 14일 조회수 상위 25건 중 길이 60초 이하 최대 10건. 시험 실행에서 20~28개 확인.",
     "영상 ID·주소, 제목, 조회수·좋아요·댓글, 길이(초), 올린 일시, 검색어, 썸네일 주소. 영상 파일은 저장하지 않음.",
     "쇼츠 1건 예: 길이 18초, 조회 약 305만, 좋아요 약 1.2만 (제목·채널 생략)",
     "주간 쇼츠 트렌드 분석(주제·제목 패턴·길이)과 촬영 가이드의 재료",
     "분석 (OpenAI 트렌드 요약) / 서비스 구현", "수집·분석 시험 완료. 일일 검색 한도 초과로 DB 저장은 못 함(2026-12-03)", "활용 예정"),
    ("인스타그램 영상 게시물 (수집기)",
     "데이터 수집기(SOMETREND)의 인스타그램 게시물 중 영상 여부(isVideo)가 참인 것. 릴스 전용 공식 API가 없어 릴스인지는 알 수 없음. 이용 조건 확인 필요.",
     "정형 데이터 (영상 게시물 정보)", "JSON (API)",
     "주제별 최근 14일 게시물 100건 중 영상 게시물 반응 상위 10건. 2026-12-03 실행에서 146건 저장.",
     "게시물 주소·ID, 본문 앞부분(제목 칸), 썸네일 주소, 좋아요·댓글, 올린 일시, 해시태그, 검색어. 조회수·길이는 알 수 없음.",
     "영상 게시물 1건 예: 좋아요 약 5,650, 댓글 21 (작성자·본문 생략)",
     "주간 릴스 트렌드 분석과 영상 아이디어",
     "분석 (OpenAI 트렌드 요약) / 서비스 구현", "DB 적재 완료 (2026-12-03, trend_videos 146행, 분석 1건)", "활용 중"),
    ("자동 생성 상권분석보고서 (n8n)",
     "DB의 통계(점포·경쟁·입지·인구·유동인구·사업체·폐업)에서 규칙으로 만든 본문 + OpenAI(gpt-4o-mini)가 쓴 해설. n8n 워크플로 '상권분석보고서 자동 생성'.",
     "텍스트 (마크다운)·정형 데이터", "DB 표(analysis_reports), 마크다운",
     "행정동 96개 × 업종 14개 중 점포가 있는 1,266개(기준 2026-09). AI 해설 1,209개, 점포 5곳 미만 277개는 주의 문구 포함.",
     "동·업종, 점포 수, 경쟁 등급·백분위, 요약, 보고서 본문, 사용한 숫자(JSON), AI 해설·모델.",
     "충장동 카페: 점포 160곳, 경쟁 강도 높음(백분위 95.2) (요약 한 줄)",
     "서비스의 동 단위 상권 분석 보고서 화면과 PDF의 본문",
     "서비스 구현", "DB 저장 완료 (2026-12-03, 1,266행)", "활용 예정"),
    ("유튜브 자영업 마케팅 영상 댓글 (팀 자체 분석)",
     "유튜브 자영업 마케팅 영상의 댓글. 랜딩페이지에 '팀 자체 분석(고민·질문 댓글 197건)'으로 인용됨. 영상과 수집 방법은 확인 필요.",
     "텍스트", "미확인", "고민·질문 댓글 197건 (랜딩페이지 기재 기준)",
     "댓글 본문과 고민·질문 분류",
     "없음 (작성자 식별 정보는 익명화 필요)",
     "사장님의 고민 파악, 랜딩 문구('인스타 스레드 블로그 유튜브 다 어려워요')의 근거",
     "분석", "분석 (랜딩에 인용됨)", "활용 중"),
]


def logical(table: str, col: str) -> str:
    return LOGICAL_BY_TABLE.get((table, col)) or LOGICAL.get(col, col)


def scale(ratios: list[int], total: int) -> list[int]:
    w = [round(total * r / sum(ratios)) for r in ratios]
    w[-1] += total - sum(w)
    return w


def table_width(t: Table) -> int:
    return int(re.search(r'<hp:sz width="(\d+)"', t.head).group(1))


def load_specs():
    specs = S.parse_migrations()
    S.fill_notes(specs)
    missing = [t for t in ORDER if t not in specs]
    if missing:
        raise SystemExit(f"마이그레이션에서 못 찾은 테이블: {missing}")
    extra = [t for t in specs if t not in ORDER]
    if extra:
        print(f"[주의] ORDER에 없는 테이블이 있어 산출문서에서 빠집니다: {extra}")
    return specs


def fill_header(form: Form, project_cell_para_idx: int, project: str) -> None:
    t = form.table(project_cell_para_idx)
    t.set(0, 1, project)
    form.put(project_cell_para_idx, t)
    tp = form.table_paras()
    di = tp[tp.index(project_cell_para_idx) + 1]   # 과제명 표 다음 표: 날짜 칸
    # 날짜 칸에는 "발표회 날짜로 작성" 한글 메모(주석)가 붙어 있다. 메모를 떼고 날짜 글만 바꾼다.
    para = form.paras[di]
    para = re.sub(r"<hp:ctrl><hp:fieldBegin .*?</hp:fieldBegin></hp:ctrl>", "", para, flags=re.S)
    para = re.sub(r'<hp:ctrl><hp:fieldEnd [^>]*/></hp:ctrl>', "", para)
    para, n = re.subn(r"<hp:t>2026\. 00\. 00\. ?</hp:t>", f"<hp:t>{PRESENT_DATE}</hp:t>", para)
    if n != 1:
        raise SystemExit("양식 구조가 달라졌습니다: 날짜 칸을 찾지 못했습니다.")
    form.paras[di] = para


# ───────────────────────── 테이블 명세서 ─────────────────────────
def script_text(spec) -> str:
    """표를 만드는 SQL(CREATE TABLE + 이 표에 더한 칸·인덱스). 줄 끝 주석(--)은 빼서 짧게 한다."""
    parts = [spec.create_sql]
    if getattr(spec, "extra_sql", ""):
        parts.append(spec.extra_sql)
    out = []
    for block in parts:
        for line in block.splitlines():
            line = re.sub(r"\s*--.*$", "", line).rstrip()
            if line.strip():
                out.append(line)
    return "\n".join(out)


def _is_blank_para(p: str) -> bool:
    return "<hp:tbl" not in p and not "".join(re.findall(r"<hp:t>([^<]*)</hp:t>", p)).strip()


def tidy_table_spec_pages(form: Form) -> dict:
    """빈 쪽이 생기지 않게 정리한다(양식은 빈 문단을 잔뜩 넣어 쪽을 채우고, 쪽 나눔 설정이 하나도 없다).
    - 표지 끝의 빈 문단을 지우고 "1. 테이블 목록" 앞에서 쪽을 나눈다(빈 문단이 쪽을 넘치면 빈 쪽이 생김).
    - "2. 테이블 정의서" 앞의 빈 문단을 지우고 그 앞에서 쪽을 나눈다.
    - 문서 맨 끝의 빈 문단을 지운다(쪽이 가득 차면 그 문단 하나가 새 쪽이 됨).
    여러 번 실행해도 결과가 같다."""
    removed = 0
    for title in ("2. 테이블 정의서", "1. 테이블 목록"):   # 뒤쪽 제목부터(앞쪽 문단 번호가 안 밀리게)
        i = form.find(title)
        j = i
        while j > 0 and _is_blank_para(form.paras[j - 1]):
            j -= 1
        removed += i - j
        del form.paras[j:i]
        form.paras[j] = Form.with_page_break(form.paras[j])
    while form.paras and _is_blank_para(form.paras[-1]):
        form.paras.pop()
        removed += 1
    return {"removed_blank_paragraphs": removed}


def build_table_spec(specs, args) -> Path:
    form = Form(FORMS / "테이블명세서_팀명.hwpx")
    tp = form.table_paras()  # 0 제목, 1 과제명, 2 날짜, 3 목록, 4 정의서
    fill_header(form, tp[1], PROJECT_NAME)

    lst = form.table(tp[3])
    lst.resize_body(1, 4, len(ORDER))
    for i, name in enumerate(ORDER, start=1):
        kr = TABLE_META[name][0]
        lst.set_row(i, [kr, name, f"컬럼 {len(specs[name].columns)}개. " + D.BY_NAME[name]["card"]], col_pr=[None, None, "21"])
    form.put(tp[3], lst)

    base_idx = tp[4]
    blank = form.paras[base_idx + 1]
    blocks: list[str] = []
    for n, name in enumerate(ORDER):
        spec = specs[name]
        t = form.clone_table(base_idx)
        t.set(0, 3, args.date)
        t.set(0, 5, args.author)
        t.set(1, 1, TABLE_META[name][0])
        t.set(1, 3, name)
        t.set(2, 1, TABLE_META[name][1], para_pr="21")
        cols = spec.columns
        t.resize_body(4, 11, len(cols))
        for i, c in enumerate(cols):
            length = c.length or ""
            t.set_row(4 + i, [logical(name, c.name), c.name, c.type, length, S.yn(c.nn), S.yn(c.pk),
                              S.yn(bool(c.fk)), S.yn(c.uk), S.yn(c.ck), S.remark(c)],
                      col_pr=[None] * 9 + ["21"])
        # 양식의 "Table 생성 스크립트" 칸(제목 행 + 내용 행)에 CREATE 문을 넣는다(주석은 뺀다).
        # 양식 구조가 달라졌다면 엉뚱한 행에 쓰지 않도록 멈춘다.
        if not t.text(len(t.rows) - 2, 0).startswith("Table 생성 스크립트"):
            raise SystemExit("양식 구조가 달라졌습니다: 'Table 생성 스크립트' 행을 찾지 못했습니다.")
        t.set(len(t.rows) - 1, 0, script_text(spec), para_pr="21")
        # 쪽 나눔 없이 앞 표 뒤에 이어 붙인다(표마다 새 쪽에서 시작하면 반쯤 빈 쪽이 생김)
        blocks += [t.to_para(), blank]
    form.paras[base_idx:base_idx + 2] = blocks
    tidy_table_spec_pages(form)
    out = form.save(OUT / f"테이블명세서_{args.team}.hwpx")
    return out


# ───────────────────────── 데이터베이스 요구사항 분석서 ─────────────────────────
def relations(specs):
    """테이블 사이의 연결. DB의 외래키 제약은 없고 웹사이트 코드가 지키므로 설계 내용(design_content.RELATIONS)을 쓴다."""
    kr = {n: f"{TABLE_META[n][0]} ({n})" for n in ORDER}
    return [[kr.get(p, p), kr.get(c, c), rel, link, note] for p, c, rel, link, note in D.RELATIONS]


def build_requirements(specs, args) -> Path:
    form = Form(FORMS / "데이터베이스요구사항분석서_팀명.hwpx")
    tp = form.table_paras()  # 0 제목, 1 과제명, 2 날짜, 3 객체 정의서
    base_idx = tp[3]
    fill_header(form, tp[1], PROJECT_NAME)
    total = table_width(Table(form.paras[base_idx]))

    # 새 표 두 개는 객체 표(2열)를 바탕으로 만든다. 객체 표를 고치기 전에 복사해 둔다.
    req = form.clone_table(base_idx)
    req.reshape(scale([7, 7, 16, 38, 9, 23], total),
                ["요구사항 ID", "구분", "요구사항명", "상세 내용", "출처", "관련 테이블"],
                [list(r) for r in REQS], col_pr=["22", "22", "21", "21", "22", "21"])
    er = form.clone_table(base_idx)
    er_rows = relations(specs)
    er.reshape(scale([22, 22, 10, 30, 16], total),
               ["부모 객체", "자식 객체", "관계", "연결 컬럼", "비고"],
               er_rows, col_pr=["21", "21", "22", "21", "21"])

    obj = form.table(base_idx)
    obj.resize_body(1, 5, len(ORDER))
    for i, name in enumerate(ORDER, start=1):
        obj.set_row(i, [f"{TABLE_META[name][0]} ({name})", ", ".join(c.name for c in specs[name].columns)],
                    col_pr=[None, "21"])

    h1, h2, h3 = form.find("1. 요구사항 정의서"), form.find("2. 객체 정의서"), form.find("3. E-R Diagram")
    blank = form.paras[h3 - 1]  # 양식의 빈 문단
    # 뒤쪽부터 고쳐야 앞쪽 번호가 밀리지 않는다.
    form.paras[h3 + 1:h3 + 1] = [er.to_para(), blank, blank]
    form.set_text_para(h3 + 3, "※ E-R 다이어그램 그림은 이 문서에 넣지 못했습니다. 위 관계표를 기준으로 한글에서 그림을 삽입해 주세요.")
    form.put(base_idx, obj)
    form.paras[h1 + 1:h2] = [req.to_para(), blank]  # 양식의 빈 줄을 요구사항 표로 바꾼다
    out = form.save(OUT / f"데이터베이스요구사항분석서_{args.team}.hwpx")
    return out


# ───────────────────────── 데이터 명세서 ─────────────────────────
def build_data_spec(args) -> Path:
    form = Form(FORMS / "데이터_명세서_양식.hwpx")
    tp = form.table_paras()  # 0 빈 표, 1 제목, 2 과정명 등, 3 본문 표
    head = form.table(tp[2])
    head.set(1, 1, PROJECT_NAME)
    if args.team:
        head.set(2, 1, args.team)
    head.set(2, 3, MENTEES)
    form.put(tp[2], head)

    base_idx = tp[3]
    # 표 바로 뒤 문단은 "※ 데이터가 1개 이상이라면..." 안내문이다. 안내문은 빼고, 서식만 따서 빈 문단으로 쓴다.
    after = form.paras[base_idx + 1]
    if "※ 데이터가 1개 이상" not in "".join(re.findall(r"<hp:t>([^<]*)</hp:t>", after)):
        raise SystemExit("양식 구조가 달라졌습니다: 표 뒤의 안내문을 찾지 못했습니다.")
    blank = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", re.sub(r"<hp:t>[^<]*</hp:t>", "", after), flags=re.S)

    blocks: list[str] = []
    for n, d in enumerate(DATASETS):
        t = form.clone_table(base_idx)
        rows = {1: d[0], 2: d[1], 3: d[2], 4: d[3], 5: d[4], 6: d[5], 7: d[6], 9: d[7], 10: d[8], 11: d[9], 12: d[10]}
        for r, v in rows.items():
            t.set(r, 1, v, char_id="13")  # 13 = 검은색 11pt. 양식의 안내 글(회색 11번)을 바꾼다
        if n:
            blocks.append(Form.with_page_break(blank))
        blocks += [t.to_para(), blank]
    form.paras[base_idx:base_idx + 2] = blocks
    out = form.save(OUT / f"데이터_명세서_{args.team}.hwpx")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default=DEFAULT_TEAM)
    ap.add_argument("--author", default="")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--only", choices=["table", "req", "data"])
    ap.add_argument("--dump", action="store_true", help="만든 문서의 글을 출력해 확인")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    specs = load_specs()
    made = []
    if args.only in (None, "table"):
        made.append(build_table_spec(specs, args))
    if args.only in (None, "req"):
        made.append(build_requirements(specs, args))
    if args.only in (None, "data"):
        made.append(build_data_spec(args))
    for p in made:
        print("만듦:", p.relative_to(ROOT))
        if args.dump:
            print(dump_text(p))
            print("-" * 60)


if __name__ == "__main__":
    main()
