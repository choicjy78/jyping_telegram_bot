"""한국 시간 기준 점심 선택창과 투표를 하루 한 번 안내한다."""
import datetime
import math
from zoneinfo import ZoneInfo

import requests

from cafeteria import config, handlers, menu_bot
from lib import holidays
from lib.retry import is_retryable

SEOUL = ZoneInfo("Asia/Seoul")
LUNCH_TIME = datetime.time(11, 30, tzinfo=SEOUL)
LUNCH_WINDOW = datetime.timedelta(minutes=1)
RETRY_DELAY = datetime.timedelta(seconds=5)


class LunchSchedule:
    def __init__(self, state_path):
        self.state_path = state_path
        self.state = ""
        self.date = None
        self.retry_at = None
        try:
            date, state = state_path.read_text(encoding="utf-8").split()
            self.date = datetime.date.fromisoformat(date)
            self.state = state
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            config.logger.warning("점심 안내 기록 읽기 실패: %s", type(exc).__name__)

    def _save(self, date, state):
        self.date = date
        self.state = state
        temporary_path = self.state_path.with_suffix(".tmp")
        try:
            temporary_path.write_text(f"{date.isoformat()} {state}\n", encoding="utf-8")
            temporary_path.replace(self.state_path)
        except OSError as exc:
            config.logger.warning("점심 안내 기록 쓰기 실패: %s", type(exc).__name__)

    def mark_manual(self, now):
        if self.date != now.date():
            self._save(now.date(), "manual")

    @staticmethod
    def _seconds_from_lunch(now):
        lunch = datetime.datetime.combine(now.date(), LUNCH_TIME)
        return (now - lunch).total_seconds()

    def _is_pending(self, now):
        return self.date != now.date() or self.state == "automatic_menu"

    def poll_timeout(self, now):
        seconds = self._seconds_from_lunch(now)
        if not self._is_pending(now) or now.weekday() >= 5:
            return 30
        if -30 < seconds < 0:
            return math.ceil(-seconds)
        if 0 <= seconds < LUNCH_WINDOW.total_seconds():
            if self.retry_at is not None and now < self.retry_at:
                return math.ceil((self.retry_at - now).total_seconds())
            return 1
        return 30

    def publish_if_due(self, now, bot_token, chat_id):
        today = now.date()
        if not 0 <= self._seconds_from_lunch(now) < LUNCH_WINDOW.total_seconds():
            return
        if not self._is_pending(now) or today.weekday() >= 5:
            return
        if self.retry_at is not None and now < self.retry_at:
            return
        if holidays.is_korean_holiday(today):
            return

        try:
            if self.date != today:
                handlers.send_menu_choices(bot_token, chat_id)
                self._save(today, "automatic_menu")
            menu_bot.send_lunch_poll(bot_token, chat_id)
        except requests.RequestException as exc:
            config.logger.warning("점심 안내 전송 실패: %s", type(exc).__name__)
            if is_retryable(exc, photo=True):
                self.retry_at = now + RETRY_DELAY
            else:
                self._save(today, "failed")
            return

        self.retry_at = None
        self._save(today, "done")
