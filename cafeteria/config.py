"""식당 목록과 실행 설정. 파일 로딩과 로그 설정은 initialize()에서 수행한다."""
import logging
from pathlib import Path

from lib import env
from lib.logging_utils import configure_logging
from cafeteria.dae_theirum import DAE_THEIRUM
from cafeteria.imeal import IMEAL
from cafeteria.menu import Menu
from cafeteria.raonfood import RAONFOOD
from cafeteria.starvalleyfoodforyou import STARVALLEYFOODFORYOU
from cafeteria.thefoodsketch import THEFOODSKETCH

PROJECT_DIR = Path(__file__).resolve().parent.parent
LOG_DIR = PROJECT_DIR / "log"
LOG_PATH = LOG_DIR / "kakao_menu.log"
BOT_TOKEN_ENV = "FSBOT"
CHAT_ID_ENV = "FSBOT_CHATID"
MAX_RETRIES = 3
logger = logging.getLogger("cafeteria")
MENUS = (IMEAL, THEFOODSKETCH, STARVALLEYFOODFORYOU, DAE_THEIRUM, RAONFOOD)
POLL_EXTRA_OPTION = "기타(외식 등)"
POLL_DURATION_SECONDS = 20 * 60


def initialize():
    env.load_env_file(PROJECT_DIR / ".env")
    configure_logging(LOG_PATH)
