# 매일공모 — 공모전 매일 알림 (무료)

매일 아침 8시(한국시간)에 위비티 공모전 목록을 읽어서, `config.json`에 켜 둔 관심 카테고리(AI·로고·디자인·제안서·기획·소설·문학·영상·영화제)의
**새 공고**와 **3일 안에 마감되는 공고**를 이메일과 카카오톡(나에게 보내기)으로 보내줍니다.

| 구성 | 쓰는 것 | 비용 |
|---|---|---|
| 매일 자동 실행 | GitHub Actions 예약 실행 | 무료 (하루 1분 안팎) |
| 이메일 | Gmail SMTP + 앱 비밀번호 | 무료 |
| 카카오톡 | 카카오 디벨로퍼스 ‘나에게 보내기’ API | 무료 (본인에게만) |

## 1. GitHub 저장소 만들기
1. github.com에서 새 저장소를 만듭니다(비공개도 됨). 예: `daily-contest`
2. 이 폴더의 파일을 전부 올립니다. `.github/workflows/daily.yml`도 꼭 같이 올려야 해요.

## 2. Gmail 앱 비밀번호
1. Google 계정 → 보안 → 2단계 인증을 켭니다.
2. Google 계정 → 보안 → ‘앱 비밀번호’에서 16자리 비밀번호를 만듭니다.

## 3. 카카오톡 나에게 보내기 (선택)
1. developers.kakao.com → 내 애플리케이션 → 앱 만들기
2. [카카오 로그인]을 켭니다(활성화 ON). 리다이렉트 URI에 `https://localhost`를 등록합니다.
3. [동의항목]에서 ‘카카오톡 메시지 전송(talk_message)’을 켭니다.
4. 앱의 REST API 키를 복사해 두고, 내 컴퓨터에서 `pip install requests` 후 `python get_kakao_token.py`를 실행합니다.
   출력된 리프레시 토큰을 복사해 둡니다.
5. 리프레시 토큰은 약 2개월간 유효합니다. 만료가 다가오면 Actions 로그에 새 토큰이 찍히니 Secret을 그 값으로 바꿔 주세요.
   놓쳤다면 4번을 다시 하면 됩니다.

## 4. GitHub Secrets 등록
저장소 → Settings → Secrets and variables → Actions → New repository secret

| 이름 | 값 |
|---|---|
| `GMAIL_USER` | 보내는 Gmail 주소 |
| `GMAIL_APP_PASSWORD` | 16자리 앱 비밀번호 |
| `MAIL_TO` | 받을 주소 (여러 개면 쉼표로 구분) |
| `KAKAO_REST_KEY` | 카카오 REST API 키 |
| `KAKAO_REFRESH_TOKEN` | 3번에서 받은 토큰 |
| `KAKAO_CLIENT_SECRET` | Client Secret을 켰을 때만 |

카톡이나 이메일 중 하나만 쓰려면 나머지 Secret은 비워 두면 됩니다.

## 5. 처음 실행
저장소 → Actions → ‘매일공모 알림’ → Run workflow.
첫 실행에서는 지금 올라와 있는 공고를 전부 ‘본 것’으로 기록하고, 마감 임박 공고만 보냅니다. 다음 날부터는 새 공고만 와요.

## 관심 카테고리 바꾸기
`config.json`에서 각 카테고리의 `"on"`을 `true`/`false`로 바꾸고, `keywords`에 단어를 넣거나 빼면 됩니다.
`exclude_keywords`에 넣은 단어가 제목에 있으면 제외돼요(기본: 서포터즈, 기자단 등).

## 주의
- 수집 대상 사이트의 HTML 구조가 바뀌면 수집이 0건이 될 수 있어요. 이 경우 Actions 로그에 경고가 찍힙니다.
- 하루 1회, 5페이지만 천천히 읽도록 해 두었어요. 개인 알림 용도로만 쓰고, 수집한 공고를 그대로 다른 서비스에 다시 게시하지는 마세요.
