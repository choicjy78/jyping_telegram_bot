"""메뉴 조회 명령과 식당 버튼 처리."""
from cafeteria import config, menu_bot
from lib import telegram

MENU_CALLBACK_PREFIX = "menu:"


def send_menu_choices(bot_token, chat_id):
    buttons = [
        [{"text": menu.name, "callback_data": f"{MENU_CALLBACK_PREFIX}{menu.source_id}"}]
        for menu in config.MENUS
    ]
    telegram.send_text(
        bot_token, chat_id, "어느 식당의 메뉴를 볼까요?",
        reply_markup={"inline_keyboard": buttons},
    )


def handle_update(update, bot_token, chat_id, bot_username):
    """선택창을 보냈으면 True를 반환한다."""
    callback = update.get("callback_query")
    message = callback.get("message", {}) if callback else update.get("message", {})
    if message.get("chat", {}).get("id") != chat_id:
        return

    if callback:
        data = callback.get("data", "")
        if data.startswith(MENU_CALLBACK_PREFIX):
            telegram.answer_callback_query(bot_token, callback["id"])
            source_id = data.removeprefix(MENU_CALLBACK_PREFIX)
            for menu in config.MENUS:
                if menu.source_id == source_id:
                    menu_bot.send_menu_photo(menu)
                    break
        return

    text = message.get("text", "").split(maxsplit=1)
    if not text or text[0].lower() not in ("/menu", f"/menu@{bot_username.lower()}"):
        return

    send_menu_choices(bot_token, chat_id)
    return True
