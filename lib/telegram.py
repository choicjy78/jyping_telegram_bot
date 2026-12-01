"""텔레그램 API 호출. 봇별 오류 알림·재시도 정책은 호출자가 결정한다."""
import json

import requests


def api_url(bot_token, method):
    return f"https://api.telegram.org/bot{bot_token}/{method}"


def get_bot_username(bot_token):
    response = requests.get(api_url(bot_token, "getMe"), timeout=10)
    response.raise_for_status()
    return response.json()["result"]["username"]


def get_updates(bot_token, offset=None, timeout=30):
    payload = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
    if offset is not None:
        payload["offset"] = offset
    response = requests.post(
        api_url(bot_token, "getUpdates"),
        json=payload,
        timeout=(10, timeout + 10),
    )
    response.raise_for_status()
    return response.json()["result"]


def answer_callback_query(bot_token, callback_query_id, timeout=10, *, text=None):
    data = {"callback_query_id": callback_query_id}
    if text is not None:
        data["text"] = text
    requests.post(
        api_url(bot_token, "answerCallbackQuery"),
        data=data,
        timeout=timeout,
    ).raise_for_status()


def send_text(bot_token, chat_id, text, timeout=10, parse_mode=None, *, reply_markup=None):
    data = {
        "chat_id": chat_id,
        "text": text,
    }
    if parse_mode:
        data["parse_mode"] = parse_mode
    if reply_markup is not None:
        data["reply_markup"] = json.dumps(reply_markup)

    requests.post(
        api_url(bot_token, "sendMessage"),
        data=data,
        timeout=timeout,
    ).raise_for_status()


def send_poll(
    bot_token,
    chat_id,
    question,
    options,
    poll_type="regular",
    is_anonymous=False,
    allows_revoting=True,
    allows_multiple_answers=False,
    timeout=10,
    *,
    open_period=None,
    description=None,
    description_entities=None,
):
    payload = {
        "chat_id": chat_id,
        "question": question,
        "options": [{"text": option} for option in options],
        "type": poll_type,
        "is_anonymous": is_anonymous,
        "allows_revoting": allows_revoting,
        "allows_multiple_answers": allows_multiple_answers,
    }
    if open_period is not None:
        payload["open_period"] = open_period
    if description is not None:
        payload["description"] = description
    if description_entities is not None:
        payload["description_entities"] = description_entities
    response = requests.post(
        api_url(bot_token, "sendPoll"),
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()["result"]


def stop_poll(bot_token, chat_id, message_id, timeout=10):
    response = requests.post(
        api_url(bot_token, "stopPoll"),
        data={
            "chat_id": chat_id,
            "message_id": message_id,
        },
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()["result"]


def send_photo(bot_token, chat_id, image_url, caption="", timeout=10):
    data = {"chat_id": chat_id, "caption": caption}
    upload = {}
    if isinstance(image_url, tuple):
        upload["files"] = {"photo": image_url}
    else:
        data["photo"] = image_url
    response = requests.post(
        api_url(bot_token, "sendPhoto"),
        data=data,
        timeout=timeout,
        **upload,
    )
    response.raise_for_status()
    result = response.json().get("result")
    if result is None:
        raise RuntimeError("텔레그램 API 응답에 result가 없습니다.")
    return result
