from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from cafeteria.menu import Menu
from lib import instagram_images

DAE_THEIRUM = Menu(
    "더이룸", instagram_images, "dae_theirum", "오늘의 더이룸 메뉴 입니다!!!😋",
    "인스타그램 피드 조회", "인스타그램 피드 조회 실패",
    options={
        "skip_pinned": True,
        "results_limit": 5,
        "debug_path": PROJECT_DIR / "log" / "apify_last_response.json",
    },
    token_env="APIFY_TOKEN",
    refresh_interval_minutes=30,
)


def send_photo():
    from cafeteria import menu_bot

    return menu_bot.send_menu_photo(DAE_THEIRUM)


def main():
    from cafeteria import menu_bot

    return menu_bot.run_menu(DAE_THEIRUM)


if __name__ == "__main__":
    main()
