# 블로그 글 생성·게시 (실행 방법)

1. 글 생성: `python generate.py` (샘플 3개) 또는 `python generate.py --input 신청건.json` → `출력\`에 `*_post.html`, `*_post.meta.json`, 카드 PNG
2. 하단 AI 활용 문구를 빼려면 `--no-ai-note`. 점주 사진은 입력 JSON의 `store.photos`에 경로로 넣는다.
3. 게시(browser, 기본): `python login_chrome.py`로 띄운 Chrome 창에서 네이버에 직접 로그인 → `python publish.py 출력\sample1_post.html --route browser [--sticker 4]`. 글쓰기 화면에 제목·본문·이미지·스티커를 채우고 발행 직전에서 멈춘다. 발행은 창에서 직접 누르거나 `--auto-publish --allow-sample`(테스트 블로그만).
4. 게시(반자동 대안): `python publish.py 출력\sample1_post.html --url <글쓰기 화면 주소>` → 클립보드 복사 후 화면 열기. 주소는 `--url` 또는 `데이터\.env`의 `NAVER_BLOG_WRITE_URL`.
5. 웹사이트에서 부를 때: `publish_post(html_path, route="browser", stickers=[4], auto_publish=False)` → `{route,status,prepared,success,post_url,timestamp,message,warnings}`. 로그인용 Chrome이 없으면 status=failed와 안내 문구가 온다. 샘플 글은 시연용이므로 실제 블로그에 올리지 않는다.
