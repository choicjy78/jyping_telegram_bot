"""메뉴봇 운영시간과 캐시 준비 시각."""
import datetime
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")
FRIDAY = 4
OPEN_TIME = datetime.time(10, 0)
CLOSE_TIME = datetime.time(13, 0)
CLOSED_MESSAGE = "지금은 메뉴 조회 시간이 아니에요. 오전 10시부터 오후 1시 사이에 /menu를 보내주세요."


def is_open(now):
    return OPEN_TIME <= now.time() < CLOSE_TIME


def prefetch_at(day):
    return datetime.datetime.combine(day, OPEN_TIME, SEOUL) - datetime.timedelta(minutes=5)
