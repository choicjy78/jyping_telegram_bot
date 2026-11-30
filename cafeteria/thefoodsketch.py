from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from cafeteria.menu import Menu
from lib import kakao_images

THEFOODSKETCH = Menu(
    "담은(구 푸드스케치)", kakao_images, "_GmGxiX", "오늘의 담은(구 푸드스케치) 메뉴 입니다!!!😋",
    "카카오 프로필 메뉴 조회", "프로필 메뉴 조회 실패",
)


def send_photo():
    from cafeteria import menu_bot

    return menu_bot.send_menu_photo(THEFOODSKETCH)


def main():
    from cafeteria import menu_bot

    return menu_bot.run_menu(THEFOODSKETCH)


if __name__ == "__main__":
    main()
