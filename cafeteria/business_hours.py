"""메뉴봇 운영시간과 캐시 준비 시각."""
import datetime
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")
OPEN_TIME = datetime.time(11, 0)
CLOSE_TIME = datetime.time(13, 30)
CLOSED_MESSAGE = "오늘 점심 봇 영업 끝났습니다"


def is_open(now):
    return OPEN_TIME <= now.time() < CLOSE_TIME


def prefetch_at(day):
    return datetime.datetime.combine(day, OPEN_TIME, SEOUL) - datetime.timedelta(minutes=5)
