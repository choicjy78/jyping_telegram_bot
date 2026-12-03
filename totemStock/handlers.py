"""토템봇의 텔레그램 명령을 처리한다."""
from lib import telegram

USAGE = "📉 토템봇\n종목코드나 종목명으로 조회하세요.\n예시: /stock 005930 또는 /stock 삼성전자"


def handle_update(update, bot_token, chat_id, bot_username):
    message = update.get("message", {})
    if message.get("chat", {}).get("id") != chat_id:
        return

    parts = message.get("text", "").split(maxsplit=1)
    if not parts:
        return

    command, _, recipient = parts[0].lower().partition("@")
    if recipient and recipient != bot_username.lower():
        return

    if command in ("/start", "/help") or (command == "/stock" and len(parts) == 1):
        reply = USAGE
    elif command == "/stock":
        query = parts[1].strip()
        reply = f"📉 조회 요청을 받았어요.\n검색어: {query}\n현재가 조회 기능은 준비 중이에요."
    else:
        return

    telegram.send_text(bot_token, chat_id, reply)
