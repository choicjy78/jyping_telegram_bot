# Jinyeop's Telegram Bot

파이썬으로 개발한 텔레그램 봇.

## Environment

봇 토큰과 채팅 ID는 저장소 루트의 `.env`에서 관리합니다.

```env
# 푸드스케치 봇
FSBOT=
FSBOT_CHATID=

# 토템봇
TOTEMBOT=
TOTEMBOT_CHATID=
KB_OPENAPI_APP_KEY=
KB_OPENAPI_APP_SECRET=
DATA_GO_KR_SERVICE_KEY=

# 더이룸 인스타그램 조회용 Apify 토큰
APIFY_TOKEN=
```

`.env` 파일은 저장소에 포함되지 않습니다.
계정 정보는 별도 문의 부탁 드립니다.

## 가상 환경 설치

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 토템봇 실행

`.env`에 토템봇 토큰(`TOTEMBOT`)과 팀 채팅 ID(`TOTEMBOT_CHATID`)를 설정하고 저장소 루트에서 실행합니다.

```bash
.venv/bin/python -m totemStock.run_listener
```

KB증권에서 발급받은 앱 키와 앱 시크릿을 `.env`의 `KB_OPENAPI_APP_KEY`, `KB_OPENAPI_APP_SECRET`에 설정합니다.
종목명으로 조회하려면 `.env`에 `DATA_GO_KR_SERVICE_KEY`를 설정합니다. 공공데이터포털에서 서울 시간 기준 어제부터 최대 7일 전까지 종목명이 정확히 일치하는 종목을 찾습니다. 결과가 없는 우선주 등은 한국투자증권이 공개한 코스피·코스닥 종목 마스터에서 다시 찾습니다.
토큰은 실행 중인 프로세스의 메모리에만 보관하고, KB증권 응답의 `expires_in`을 기준으로 만료 1분 전부터 다음 요청에 재발급합니다.

### 토템봇 사용법

| 명령 | 동작 |
| --- | --- |
| `/stock` | 시가총액 상위 10개 종목을 버튼으로 표시합니다. 목록에 없는 종목은 **종목 직접 입력** 버튼을 누르고 안내에 답장해 주세요. |
| `/stock 삼성전자우` 또는 `/stock 005935` | KB증권의 KRX·NXT 통합 현재가, 전일 대비 금액·등락률, 시가총액, 누적 거래량을 표시합니다. |
| `/kospi` | KB증권 최신 일봉의 코스피 종합지수, 전일 대비 등락, 기준 거래일을 표시합니다. |
| `/kosdaq` | KB증권 최신 일봉의 코스닥 종합지수, 전일 대비 등락, 기준 거래일을 표시합니다. |
| `/fx` | KB증권 환율종합 API(`IVA60190`)가 반환한 통화쌍별 환율을 표시합니다. |
| `/help` 또는 `/start` | 사용법을 표시합니다. |

BotFather에서 명령 메뉴를 다시 등록할 때는 `/setcommands`로 토템봇을 선택하고 전체 목록을 붙여넣습니다.

```text
stock - 시가총액 상위 10개 보기 및 종목 조회
kospi - 코스피 종합지수 조회
kosdaq - 코스닥 종합지수 조회
fx - 통화쌍별 환율 조회
help - 토템봇 사용법 보기
start - 토템봇 시작 및 사용법 보기
```

## 봇 실행 방법

```bash
.venv/bin/python -m cafeteria.run_listener
```

`FSBOT_CHATID`에 지정한 채팅에서 한국 시간 10:00부터 13:00 전까지 `/menu`를 보내면 식당을 고를 수 있습니다. 버튼을 누르면 해당 식당의 메뉴 사진을 보냅니다.
운영시간 밖의 `/menu`와 식당 버튼에는 `지금은 메뉴 조회 시간이 아니에요. 오전 10시부터 오후 1시 사이에 /menu를 보내주세요.`라고 응답합니다. 이 응답은 리스너가 실행 중일 때 받을 수 있습니다.
오전 09:55에 식당별 이미지를 미리 가져옵니다. 운영시간 중 카카오는 5분마다, Apify를 사용하는 더이룸은 30분마다 원본을 확인합니다.
같은 주소에 올라온 파일도 내용이 바뀌면 캐시를 갱신합니다. 이미지가 그대로인 동안에는 첫 전송에서 받은 텔레그램 파일 ID를 재사용합니다.
한국 시간 기준 금요일에는 `/menu`와 식당 버튼에 응답하지 않고 이미지도 갱신하지 않습니다.
한국 시간 기준 월요일부터 목요일까지 오전 11시 30분에 20분 익명 점심 투표를 올립니다. 투표 설명의 `/menu@foodsketch_bot` 명령으로 식당 메뉴를 열 수 있습니다.
한국 공휴일에는 자동 투표를 건너뜁니다. 예약 투표를 올리려면 리스너가 오전 11시 30분대에 실행 중이어야 합니다.

### 전체 메뉴 수동 발송

다섯 식당(아이밀 → 담은 → 스타밸리푸드포유 → 더이룸 → 라온푸드) 메뉴를 순서대로 보냅니다.
모든 메뉴가 전송되면 같은 채팅에 다섯 식당과 `기타(외식 등)`를 선택지로 넣은 익명 단일 선택 투표를 올립니다.
투표는 생성 후 20분이 지나면 텔레그램이 자동으로 마감합니다. 투표 시간은 `cafeteria/config.py`의 `POLL_DURATION_SECONDS`에서 초 단위로 설정합니다.
한 식당이 실패해도 나머지 메뉴는 계속 보내고, 투표를 건너뛰며 종료 코드 1을 반환합니다.
투표 전송에 실패하면 같은 채팅에 오류 알림을 시도하고 종료 코드 1을 반환합니다.
한국 시간 기준 금요일과 한국 공휴일에는 전체·개별 메뉴 수동 발송을 건너뜁니다.

```bash
.venv/bin/python cafeteria/run_all.py
```

식당을 개별 실행할 수도 있습니다.

푸드스케치 메뉴 이미지를 보냅니다.

```bash
.venv/bin/python cafeteria/thefoodsketch.py
```

아이밀 메뉴 이미지만 보냅니다.

```bash
.venv/bin/python cafeteria/imeal.py
```

스타밸리푸드포유 메뉴 이미지를 보냅니다.

```bash
.venv/bin/python cafeteria/starvalleyfoodforyou.py
```

[구내식당라온푸드](https://pf.kakao.com/_Rxkrxfn)의 카카오 채널 프로필에서 점심 메뉴 이미지를 가져와 보냅니다.

```bash
.venv/bin/python cafeteria/raonfood.py
```

더이룸(`dae_theirum`) 메뉴 이미지는 [Apify Instagram Post Scraper](https://apify.com/apify/instagram-post-scraper)로 조회합니다.
최대 5개 게시물을 요청하고, 응답 순서에서 고정 게시물을 제외한 첫 게시물의 `displayUrl`을 전송합니다.
여러 장인 게시물은 대표 이미지, 영상은 표지 이미지를 사용합니다.

```bash
.venv/bin/python cafeteria/dae_theirum.py
```

`.env`의 `APIFY_TOKEN`을 사용하며, Apify 실행 시 사용량에 따라 비용이 발생할 수 있습니다.
인스타그램 로그인 세션(`INSTAGRAM_SESSIONID`)은 사용하지 않습니다.
기존 봇과 같은 `FSBOT`·`FSBOT_CHATID`를 사용합니다.
게시물 조회 실패 시 같은 채팅에 오류를 알리며, 마지막 원문 응답은 `log/apify_last_response.json`에 저장합니다.

메뉴 조회와 텔레그램 사진 전송 로그는 저장소 루트의 `log/kakao_menu.log`에 기록됩니다.
두 단계에서 오류가 발생하면 같은 텔레그램 채팅에 한 줄로 알립니다.
일시적 오류는 최초 시도 후 최대 3번 더 재시도하며(1초·2초·4초 대기), 최종 실패할 때만 알림을 보냅니다.

### Mac에서 메뉴 요청 테스트

테스트 봇과 1:1 채팅에서 **시작**을 누르고, `getUpdates` 응답의 `message.chat.id`를 확인합니다.
저장소 루트에서 아래 명령을 실행합니다. 입력한 테스트 봇 토큰과 채팅 ID가 `.env`보다 우선 적용됩니다.

```zsh
read -rs 'FSBOT?테스트 봇 토큰: '
printf '\n'
read -r 'FSBOT_CHATID?테스트 채팅 ID: '
FSBOT="$FSBOT" FSBOT_CHATID="$FSBOT_CHATID" .venv/bin/python -m cafeteria.run_listener
```

운영시간에 테스트 채팅으로 `/menu`를 보내고 `라온푸드`를 누르면 라온푸드 사진 한 장을 받습니다. `Ctrl+C`로 종료합니다.
리스너는 `FSBOT_CHATID`에 지정한 채팅의 명령과 메뉴 버튼만 처리합니다. 봇 토큰당 리스너를 하나 실행합니다.

### 코드 구성

| 파일 | 역할 |
| --- | --- |
| `cafeteria/run_all.py` | 전체 식당 통합 실행 진입점 |
| `cafeteria/run_listener.py` | 텔레그램 업데이트 수신과 예약 실행 진입점 |
| `cafeteria/handlers.py` | `/menu` 명령과 식당 버튼 처리 |
| `cafeteria/business_hours.py`, `cafeteria/image_cache.py` | 메뉴 운영시간과 식당별 이미지 캐시 |
| `cafeteria/lunch_schedule.py` | 한국 시간 기준 점심 안내 예약과 발송 기록 |
| `cafeteria/config.py` | 식당 목록, 환경변수명·로그 경로, 명시적 초기화 |
| `cafeteria/menu.py` | 공통 식당 메뉴 설정 클래스 |
| `cafeteria/menu_bot.py` | 조회·전송 연결, 메뉴 오류 알림·재시도·공휴일 처리 |
| `lib/kakao_images.py` | 카카오 채널 이미지 조회 |
| `lib/instagram_images.py` | Apify 인스타그램 이미지 조회 |
| `lib/telegram.py` | 텔레그램 전송·수신 API |
| `lib/env.py`, `lib/holidays.py` | 환경 파일·환경변수, 한국 공휴일 조회 |
| `lib/retry.py`, `lib/logging_utils.py` | 재시도 판단·대기, 파일 로그 설정 도구 |
| `cafeteria/imeal.py`, `thefoodsketch.py`, `starvalleyfoodforyou.py`, `dae_theirum.py`, `raonfood.py` | 식당별 설정과 개별 실행 진입점 |

채널·계정·문구는 해당 식당의 모듈에서 수정합니다. 새 식당은 별도 모듈을 만든 뒤 `config.MENUS`에 등록합니다.
기존 `common.py`와 `runtime.py`의 기능은 위 모듈들로 분리했습니다.
라이브러리를 import하는 것만으로 `.env`를 읽거나 로그 파일을 설정하지 않습니다.
봇 실행 시 `config.initialize()`가 초기화하며, 기존 로그 경로를 유지합니다.

이미지 라이브러리는 식당 설정에 의존하지 않습니다. 인스타그램의 토큰·고정 게시물 제외·
최대 조회 개수·원문 저장 경로는 호출할 때 지정합니다. 원문 저장은 `debug_path`가 있을 때만 수행합니다.

```python
from lib import instagram_images, kakao_images

kakao_url = kakao_images.find_image_url("_vygYn")
instagram_url = instagram_images.find_image_url(
    "dae_theirum", token=apify_token, skip_pinned=True, results_limit=5,
)
```

`lib/telegram.py`는 API 호출만 수행하며, 실패 재시도와 메뉴봇 오류 알림은 `menu_bot.py`가 담당합니다.

### 메뉴 오류 알림 수동 테스트

다음 명령은 카카오 조회 또는 사진 전송 실패를 강제로 만들고, 로그를 기록하며 알림 문구를 터미널에 보여줍니다. 실제 메뉴 사진은 보내지 않습니다.
기본 실행의 오류 알림 전송 성공 로그는 모의 전송 결과입니다.

```bash
.venv/bin/python tests/manual_error_test.py profile
.venv/bin/python tests/manual_error_test.py photo
tail -n 20 log/kakao_menu.log
```

각 테스트 명령에 `--send`를 붙이면 저장소 루트의 `.env`에 설정된 채팅으로 테스트 오류 알림을 실제로 보냅니다.

```bash
.venv/bin/python tests/manual_error_test.py profile --send
.venv/bin/python tests/manual_error_test.py photo --send
```

## 운영 환경 전환

서울 리전의 기존 EC2가 실행 중이고 AWS Systems Manager의 관리 노드 상태가 `Online`이어야 합니다.
EC2의 `/home/ubuntu/jyping_telegram_bot/.env`에 식당봇과 토템봇 운영 설정을 두고, SSM Agent와 Telegram·카카오·Apify·KB증권·공공데이터포털·GitHub로 나가는 HTTPS 연결을 유지합니다. 토템봇의 KB증권 Open API는 TCP 32484 포트를 사용합니다.
토템봇을 처음 배포할 때 `TOTEMBOT_DEPLOY_ENV` Actions 시크릿에 토템봇 설정 5개를 JSON으로 넣으면 EC2의 `.env`에서 비어 있는 항목만 채웁니다. 설정은 암호화해서 전달되며, 배포 확인 후 시크릿을 제거할 수 있습니다.

`main`에 푸시하면 GitHub Actions가 테스트를 거쳐 EC2에 배포합니다. 워크플로를 `main`에서 수동 실행할 수도 있습니다.
배포는 `jyping-telegram-bot.service`와 `jyping-totem-stock.service`를 설치하고 각 리스너의 시작을 확인한 뒤, EC2가 부팅될 때 자동 실행되도록 등록합니다.
배포 후 EC2에서 `systemctl is-active jyping-telegram-bot.service jyping-totem-stock.service`로 상태를 확인할 수 있습니다.
