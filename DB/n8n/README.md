# n8n 워크플로: 인구 월간 갱신

행정안전부 **행정동 성별·연령별 주민등록 인구현황**(공공데이터포털 15097972)을 매달 받아, 광주 5개 구 96개 동을 10세 단위 연령대로 묶어 Supabase `dong_population_age`에 저장합니다.

- 파일: [인구_월간_갱신.json](인구_월간_갱신.json) (n8n에서 불러오기)
- 만드는 코드: `tools/build_n8n_workflow.py` (수정 후 다시 실행하면 JSON이 새로 만들어집니다)
- 상태: **내 PC의 로컬 n8n(2.50.6)에서 실행해 검증했습니다(2026-12-03).** 노드 9개가 모두 성공했고, 만든 96행(기준월 2026-10, 총인구 1,382,316명, 모든 동에서 연령별 합 = 총인구)이 DB의 값과 같았습니다. 저장 노드까지 실제로 실행해 쓰기 경로(인증·주소·형식)도 확인했습니다. 아직 **매달 자동 실행은 켜지 않았습니다**(아래 "로컬에서 돌리는 법").

## 흐름
```
수동 시험 ┐
          ├→ Swagger 문서 받기 → 최신 월 파일 고르기 → 페이지 목록 만들기(5쪽) → 인구 데이터 받기(쪽마다 1,000행)
매달 실행 ┘   → 광주 96개 동으로 정리(연령대 묶기·합계 검증) → 96개 동 묶음 만들기 → Supabase에 저장(upsert) → 결과 남기기
```

- 월별 파일 주소가 매달 달라서, 첫 노드가 Swagger 문서에서 가장 최근 월을 찾습니다(`_YYYYMMDD`).
- 광주 5개 구 행정동이 96개가 아니거나 연령별 합이 총인구와 다르면 **멈추고 오류를 냅니다.** 코드 체계나 동 수가 바뀐 것을 조용히 넘기지 않기 위해서입니다.
- 같은 달을 다시 돌려도 (`adong_code`, `base_month`) 기준으로 덮어쓰므로 중복이 생기지 않습니다.

## 처음 한 번 할 일
1. **테이블 만들기**: Supabase SQL Editor에서 `supabase/migrations/20261203_c_create_dong_population_age.sql`을 실행합니다.
2. **n8n에서 불러오기**: 워크플로 화면 오른쪽 위 `…` → Import from File → `인구_월간_갱신.json`
3. **인증 정보 2개 만들기** (JSON의 노드는 고정 ID `ssg-data-go-kr`, `ssg-supabase-secret`로 연결되어 있어, 같은 ID로 만들거나 아래 CLI로 가져오면 자동 연결됩니다) (키 값은 n8n 인증 정보에만 넣고, 채팅·문서·저장소에 붙이지 마세요)
   | 쓰는 노드 | 인증 종류 | 이름 | 값 |
   |---|---|---|---|
   | 인구 데이터 받기 | Query Auth | `serviceKey` | 공공데이터포털 일반 인증키 (`.env`의 `DATA_GO_KR_SERVICE_KEY`와 같은 값) |
   | Supabase에 저장 | Header Auth | `apikey` | Supabase secret 키 (`.env`의 `SUPABASE_SERVICE_ROLE_KEY`와 같은 값) |
4. **주소 고치기**: 'Supabase에 저장' 노드의 주소에서 `여기에_프로젝트참조`를 내 프로젝트 참조로 바꿉니다(`https://프로젝트참조.supabase.co`까지만, 뒤에 `/rest/v1/`을 붙이지 않습니다. 노드가 뒤쪽 경로를 이미 가지고 있습니다).
5. **시험**: '수동 시험' 노드에서 Execute workflow. 끝나면 Supabase Table Editor에서 `dong_population_age`가 96행인지 확인합니다.
6. **켜기**: 오른쪽 위 Active를 켭니다. 매달 5일 06시에 실행됩니다.

## 알아 둘 것
- **Supabase 키는 `apikey` 헤더 하나로 충분합니다.** 새 방식의 secret 키(`sb_secret_...`)로 읽기 요청을 시험했을 때 `apikey` 헤더만으로 통과했고, `Authorization` 헤더만 보내면 거부됐습니다. 쓰기(upsert)는 n8n에서 처음 돌릴 때 확인됩니다.
- **세대수는 이 API에 없어서** 웹사이트의 `dong_population`(총인구·세대수)은 이 워크플로가 바꾸지 않습니다. 그 표는 웹사이트의 `python -m app.loader`가 CSV로 채웁니다.
- **n8n 클라우드의 실행 횟수**: 한 번 실행에 노드가 여러 개 돌지만 요금은 실행 1회 단위입니다(검색 자료 기준, 가격 페이지 확인 필요). 이 워크플로는 월 1회입니다.
- **호출 한도**는 공공데이터포털 페이지에서 확인하지 못했습니다. 한 번에 5회 호출합니다.
- 실패 알림(메일·Slack)은 아직 없습니다. '결과 남기기' 뒤에 알림 노드를 붙이거나, 워크플로 설정의 Error Workflow를 연결하세요.

## 로컬에서 돌리는 법 (검증함)
n8n 클라우드 계정 없이 내 PC에서 돌립니다. 이 PC에서는 `C:\Users\user\n8n-local`에 설치했고(프로젝트 밖), n8n의 설정·인증 정보는 `C:\Users\user\.n8n`에 암호화되어 저장됩니다(저장소에 올라가지 않음).

1. 설치(한 번): `npm install n8n` (Node 20 이상, 약 6분)
2. 인증 정보와 워크플로 가져오기(키 값은 `.env`에서 읽어 임시 JSON을 만들고 가져온 뒤 지웁니다):
   `node node_modules/n8n/bin/n8n import:credentials --input=creds.json`
   `node node_modules/n8n/bin/n8n import:workflow --input=wf.json` (`Supabase에 저장` 노드의 주소는 실제 프로젝트 주소로 바꾼 사본)
3. 실행: `node node_modules/n8n/bin/n8n execute --id=<워크플로 ID> --rawOutput`
   - **먼저 `Supabase에 저장` 노드를 끈(disabled) 사본으로 실행**해 결과(96행, 기준월, 합계)를 확인한 뒤 저장 노드를 켠 워크플로를 실행하는 순서를 권합니다.
4. 화면에서 보려면 `node node_modules/n8n/bin/n8n start` 후 브라우저에서 `http://localhost:5678`(처음에는 계정 만들기). **매달 자동 실행(Active)은 PC가 켜져 있고 n8n이 실행 중일 때만 돌아갑니다.**
- 이번 검증에서 기준월은 2026-10이 최신이었고, 같은 값을 다시 덮어썼습니다(키가 (행정동 코드, 기준월)이라 중복이 생기지 않음). 새 달이 올라오면 96행이 새로 쌓입니다.
