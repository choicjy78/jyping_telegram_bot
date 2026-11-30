from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from cafeteria.menu import Menu
from lib import kakao_images

RAONFOOD = Menu(
    "라온푸드", kakao_images, "_Rxkrxfn", "오늘의 라온푸드 메뉴 입니다!!!😋",
    "카카오 프로필 메뉴 조회", "프로필 메뉴 조회 실패",
)


def send_photo():
    from cafeteria import menu_bot

    return menu_bot.send_menu_photo(RAONFOOD)


def main():
    from cafeteria import menu_bot

    return menu_bot.run_menu(RAONFOOD)


if __name__ == "__main__":
    main()
