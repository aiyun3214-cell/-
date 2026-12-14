/* Supabase 연결 설정 (상권 보고서 화면이 DB를 직접 읽을 때 씁니다)
 *
 * 여기에는 공개용 키만 넣습니다.
 *   - url:  Supabase 대시보드 > Project Settings > API 의 Project URL (https://프로젝트참조.supabase.co)
 *   - anonKey: 같은 화면의 anon public 키(또는 sb_publishable_ 로 시작하는 publishable 키)
 *
 * service_role 키(또는 sb_secret_ 키)와 DB 비밀번호는 절대 넣지 마세요. 브라우저에 넣으면 누구나 DB 전체를 고칠 수 있습니다.
 * anon 키는 원래 공개되는 키라 저장소에 올려도 됩니다. 이 키로 할 수 있는 일은
 * DB/supabase/migrations/20261214_a_landing_report_rpc.sql 의 집계 함수 landing_report 실행뿐입니다.
 *
 * 두 값이 비어 있으면 화면은 지금까지처럼 동구 예시 숫자를 보여 줍니다.
 */
window.SSG_SUPABASE = {
  url: 'https://wgkbpjhcnevlewqcavya.supabase.co',   // -데이터 분석 실전프로젝트 최종
  anonKey: 'sb_publishable_IeMWLyTtDczwzOzkY3QlWQ_9JIRhOoL'   // publishable(공개) 키
};
