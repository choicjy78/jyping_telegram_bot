"""롱 폴링으로 텔레그램 메뉴 조회 요청을 받는다."""
from concurrent.futures import ThreadPoolExecutor
import datetime
import math
import sys
import time

import requests

from cafeteria import business_hours, config, handlers
from cafeteria.business_hours import SEOUL
from cafeteria.image_cache import MenuImageCache
from cafeteria.lunch_schedule import LunchSchedule
from lib import env, telegram
from lib.retry import is_retryable

POLL_RETRY_SECONDS = 5


def listen(bot_token, chat_id, bot_username, schedule, cache, submit_photo):
    offset = None
    ready = False
    while True:
        now = datetime.datetime.now(SEOUL)
        cache.refresh_if_due(now)
        timeout = schedule.poll_timeout(now) if ready else 1
        until_prefetch = (business_hours.prefetch_at(now.date()) - now).total_seconds()
        if until_prefetch > 0:
            timeout = min(timeout, math.ceil(until_prefetch))

        try:
            updates = telegram.get_updates(bot_token, offset, timeout=timeout)
        except requests.RequestException as exc:
            if not is_retryable(exc):
                raise
            config.logger.warning("텔레그램 업데이트 수신 재시도: %s", type(exc).__name__)
            time.sleep(POLL_RETRY_SECONDS)
            continue

        if not ready:
            print(f"@{bot_username} 메뉴 요청 수신 대기 중", flush=True)
            ready = True

        schedule.publish_if_due(datetime.datetime.now(SEOUL), bot_token, chat_id)
        for update in updates:
            update_id = update["update_id"]
            now = datetime.datetime.now(SEOUL)
            try:
                handlers.handle_update(
                    update, bot_token, chat_id, bot_username, now=now, cache=cache,
                    submit_photo=submit_photo,
                )
            except Exception as exc:
                config.logger.error(
                    "텔레그램 업데이트 처리 실패: update_id=%s error_type=%s",
                    update_id, type(exc).__name__,
                )
            offset = update_id + 1


def main():
    config.initialize()
    try:
        bot_token = env.get_required_env(config.BOT_TOKEN_ENV)
        chat_id = int(env.get_required_env(config.CHAT_ID_ENV))
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    except ValueError:
        print(f"{config.CHAT_ID_ENV}에는 숫자 채팅 ID를 입력하세요.", file=sys.stderr)
        return 1

    try:
        bot_username = telegram.get_bot_username(bot_token)
        state_path = config.LOG_DIR / f"lunch_{bot_username.lower()}_{chat_id}.state"
        schedule = LunchSchedule(state_path)
        with ThreadPoolExecutor(max_workers=len(config.MENUS)) as photo_workers:
            listen(bot_token, chat_id, bot_username, schedule, MenuImageCache(), photo_workers.submit)
    except KeyboardInterrupt:
        return 0
    except requests.RequestException as exc:
        status = getattr(exc.response, "status_code", None)
        error = f"HTTP {status}" if status else type(exc).__name__
        print(f"텔레그램 입력 수신을 중단합니다 ({error}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
