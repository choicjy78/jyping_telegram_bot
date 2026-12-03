"""토템봇의 텔레그램 명령을 처리한다."""
import requests

from lib import telegram
from totemStock.broker import BrokerError, StockBroker
from totemStock.stock_codes import STOCK_CODE, StockCodeError, resolve_stock_code

STOCK_CALLBACK_PREFIX = "stock:"
STOCK_INPUT_CALLBACK = "stock:input"
STOCK_INPUT_PROMPT = "종목명이나 종목코드를 이 메시지에 답장으로 보내 주세요. 예시: 셀트리온 또는 068270"
TOP_STOCK_COUNT = 10
USAGE = (
    "📉 토템봇 사용법\n\n"
    "/stock — 시가총액 상위 10개 종목\n"
    "종목 버튼을 누르면 현재가를 바로 조회해요.\n"
    "목록에 없으면 ‘종목 직접 입력’을 누르고 종목명이나 코드를 답장해 주세요.\n"
    "예시: /stock 삼성전자우 또는 /stock 005935\n\n"
    "/kospi — 코스피 종합지수\n"
    "/kosdaq — 코스닥 종합지수\n"
    "/fx — 환율 목록\n"
    "/help 또는 /start — 사용법 보기"
)


def format_market_cap(won: int | None) -> str:
    if won is None:
        return "조회 불가"
    if won < 100_000_000:
        return f"{won:,}원"

    trillion, hundred_million = divmod(won // 100_000_000, 10_000)
    units = []
    if trillion:
        units.append(f"{trillion:,}조")
    if hundred_million:
        units.append(f"{hundred_million:,}억")
    return " ".join(units) + " 원"


def stock_quote_reply(broker: StockBroker, stock_code: str) -> str:
    try:
        quote = broker.get_stock_quote(stock_code)
    except BrokerError as exc:
        return str(exc)

    daily_change = "전일 대비: 조회 불가"
    if quote.change_amount is not None and quote.change_rate is not None:
        daily_change = f"전일 대비: {quote.change_amount:+,}원 ({quote.change_rate:+.2f}%)"
        if quote.change_amount == 0 and quote.change_rate == 0:
            daily_change = "전일 대비: 0원 (0.00%)"
    volume = f"{quote.volume:,}주" if quote.volume is not None else "조회 불가"
    return (
        f"📉 {quote.name} ({stock_code})\n"
        f"현재가: {quote.price:,}원\n"
        f"{daily_change}\n"
        f"시가총액: {format_market_cap(quote.market_cap_won)}\n"
        f"누적 거래량: {volume}\n"
        f"시장: {quote.market}\n"
        f"출처: {quote.source}"
    )


def stock_search_reply(broker: StockBroker, query: str) -> str:
    try:
        stock_code = resolve_stock_code(query)
    except StockCodeError as exc:
        return str(exc)
    return stock_quote_reply(broker, stock_code)


def send_stock_suggestions(bot_token, chat_id, broker: StockBroker):
    input_row = [{"text": "⌨️ 종목 직접 입력", "callback_data": STOCK_INPUT_CALLBACK}]
    try:
        stocks = broker.get_top_market_cap(TOP_STOCK_COUNT)
    except BrokerError as exc:
        telegram.send_text(bot_token, chat_id, f"{USAGE}\n\n{exc}", reply_markup={"inline_keyboard": [input_row]})
        return

    buttons = [
        {"text": f"{rank}. {stock.name}", "callback_data": f"{STOCK_CALLBACK_PREFIX}{stock.code}"}
        for rank, stock in enumerate(stocks, start=1)
        if stock.name and STOCK_CODE.fullmatch(stock.code)
    ]
    if not buttons:
        telegram.send_text(
            bot_token, chat_id, f"{USAGE}\n\n시가총액 순위에 표시할 종목이 없어요.",
            reply_markup={"inline_keyboard": [input_row]},
        )
        return

    keyboard = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    keyboard.append(input_row)
    telegram.send_text(
        bot_token, chat_id,
        f"📊 시가총액 상위 {len(buttons)}개 · KB증권\n종목을 눌러 현재가를 조회하세요.",
        reply_markup={"inline_keyboard": keyboard},
    )


def handle_update(update, bot_token, chat_id, bot_username, *, broker: StockBroker):
    callback = update.get("callback_query")
    message = callback.get("message", {}) if callback else update.get("message", {})
    if message.get("chat", {}).get("id") != chat_id:
        return

    if callback:
        data = callback.get("data", "")
        stock_code = data.removeprefix(STOCK_CALLBACK_PREFIX)
        if not data.startswith(STOCK_CALLBACK_PREFIX):
            return
        if data != STOCK_INPUT_CALLBACK and not STOCK_CODE.fullmatch(stock_code):
            return
        try:
            telegram.answer_callback_query(bot_token, callback["id"])
        except requests.HTTPError as exc:
            if getattr(exc.response, "status_code", None) != 400:
                raise
            return
        if data == STOCK_INPUT_CALLBACK:
            user_id = callback["from"]["id"]
            telegram.send_text(
                bot_token, chat_id,
                f'{STOCK_INPUT_PROMPT}\n<a href="tg://user?id={user_id}">입력 요청한 팀원</a>',
                parse_mode="HTML",
                reply_markup={"force_reply": True, "selective": True, "input_field_placeholder": "종목명 또는 종목코드"},
            )
        else:
            telegram.send_text(bot_token, chat_id, stock_quote_reply(broker, stock_code))
        return

    query = message.get("text", "").strip()
    if not query:
        return

    if not query.startswith("/"):
        original = message.get("reply_to_message", {})
        sender = original.get("from", {})
        if (
            sender.get("is_bot")
            and sender.get("username", "").lower() == bot_username.lower()
            and original.get("text", "").partition("\n")[0] == STOCK_INPUT_PROMPT
        ):
            telegram.send_text(bot_token, chat_id, stock_search_reply(broker, query))
        return

    parts = query.split(maxsplit=1)
    command, _, recipient = parts[0].lower().partition("@")
    if recipient and recipient != bot_username.lower():
        return

    if command in ("/start", "/help"):
        reply = USAGE
    elif command == "/fx":
        try:
            summary = broker.get_exchange_rates()
        except BrokerError as exc:
            reply = str(exc)
        else:
            lines = [f"💱 환율 {len(summary.rates)}개 통화쌍", "기준 통화 1단위당"]
            lines.extend(f"{rate.pair}  {rate.value:,.4f}" for rate in summary.rates)
            lines.append(f"출처: {summary.source}")
            reply = "\n".join(lines)
    elif command in ("/kospi", "/kosdaq"):
        try:
            index = broker.get_index_quote(command[1:].upper())
        except BrokerError as exc:
            reply = str(exc)
        else:
            daily_change = "조회 불가"
            if index.change_points is not None and index.change_rate is not None:
                daily_change = f"{index.change_points:+,.2f}p ({index.change_rate:+.2f}%)"
                if index.change_points == 0 and index.change_rate == 0:
                    daily_change = "0.00p (0.00%)"
            reply = (
                f"📊 {index.name} 종합지수\n"
                f"최근 일봉 지수: {index.value:,.2f}p\n"
                f"전일 대비: {daily_change}\n"
                f"기준 거래일: {index.trading_date:%Y-%m-%d}\n"
                f"출처: {index.source}"
            )
    elif command == "/stock" and len(parts) == 1:
        send_stock_suggestions(bot_token, chat_id, broker)
        return
    elif command == "/stock":
        reply = stock_search_reply(broker, parts[1])
    else:
        return

    telegram.send_text(bot_token, chat_id, reply)
