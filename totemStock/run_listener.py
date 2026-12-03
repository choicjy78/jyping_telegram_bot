"""롱 폴링으로 토템봇의 조회 요청을 받는다."""
import sys
import time
from pathlib import Path

import requests

from lib import env, telegram
from lib.retry import is_retryable
from totemStock import handlers, kb_quotes
from totemStock.broker import StockBroker

BOT_TOKEN_ENV = "TOTEMBOT"
CHAT_ID_ENV = "TOTEMBOT_CHATID"
POLL_RETRY_SECONDS = 5


def listen(bot_token, chat_id, bot_username, *, broker: StockBroker):
    offset = None
    ready = False
    while True:
        try:
            updates = telegram.get_updates(bot_token, offset, timeout=30 if ready else 1)
        except requests.RequestException as exc:
            if not is_retryable(exc):
                raise
            print("텔레그램 업데이트 수신을 재시도합니다.", file=sys.stderr)
            time.sleep(POLL_RETRY_SECONDS)
            continue

        if not ready:
            print(f"@{bot_username} 주식 조회 요청 수신 대기 중", flush=True)
            ready = True

        for update in updates:
            update_id = update["update_id"]
            try:
                handlers.handle_update(update, bot_token, chat_id, bot_username, broker=broker)
            except requests.RequestException as exc:
                if not is_retryable(exc):
                    raise
                print(f"텔레그램 응답 전송 실패 (update_id={update_id}).", file=sys.stderr)
            offset = update_id + 1


def main():
    env.load_env_file(Path(__file__).resolve().parent.parent / ".env")
    try:
        bot_token = env.get_required_env(BOT_TOKEN_ENV)
        chat_id = int(env.get_required_env(CHAT_ID_ENV))
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    except ValueError:
        print(f"{CHAT_ID_ENV}에는 숫자 채팅 ID를 입력하세요.", file=sys.stderr)
        return 1

    try:
        bot_username = telegram.get_bot_username(bot_token)
        listen(bot_token, chat_id, bot_username, broker=kb_quotes)
    except KeyboardInterrupt:
        return 0
    except requests.RequestException as exc:
        status = getattr(exc.response, "status_code", None)
        error = f"HTTP {status}" if status else type(exc).__name__
        print(f"텔레그램 입력 수신을 중단합니다 ({error}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
