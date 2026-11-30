import json
import os
import unittest
from unittest.mock import Mock, call, patch

import requests

from cafeteria import config, handlers, run_listener
from cafeteria.raonfood import RAONFOOD
from lib import telegram


class ListenerTests(unittest.TestCase):
    def test_menu_request_and_button_send_the_selected_photo(self):
        command = {"update_id": 4, "message": {"chat": {"id": -123}, "text": "/menu@TestBot"}}
        callback = {
            "update_id": 5,
            "callback_query": {
                "id": "BUTTON", "message": {"chat": {"id": -123}},
                "data": "menu:_Rxkrxfn",
            },
        }
        response = Mock()
        response.json.return_value = {"result": [command, callback]}
        photo_response = Mock()
        photo_response.json.return_value = {"result": {"message_id": 6}}
        http_responses = [response, Mock(), Mock(), photo_response, KeyboardInterrupt]
        image_url = "https://example.invalid/raonfood.jpg"
        schedule = Mock()
        schedule.poll_timeout.return_value = 30
        with patch.object(telegram.requests, "post", side_effect=http_responses) as post, \
                patch.object(config, "initialize"), patch.dict(os.environ, FSBOT="TEST", FSBOT_CHATID="-123"), \
                patch.object(RAONFOOD.source, "find_image_url", return_value=image_url) as find_image:
            with self.assertRaises(KeyboardInterrupt):
                run_listener.listen("TEST", -123, "testbot", schedule)

        first_poll, send_text, acknowledge, send_photo, next_poll = post.call_args_list
        self.assertTrue(first_poll.args[0].endswith("/getUpdates"))
        self.assertEqual(first_poll.kwargs["json"]["allowed_updates"], ["message", "callback_query"])
        self.assertEqual(first_poll.kwargs["json"]["timeout"], 1)
        self.assertTrue(send_text.args[0].endswith("/sendMessage"))
        keyboard = json.loads(send_text.kwargs["data"]["reply_markup"])["inline_keyboard"]
        self.assertEqual([row[0]["text"] for row in keyboard], [menu.name for menu in config.MENUS])
        self.assertEqual(keyboard[-1][0]["callback_data"], "menu:_Rxkrxfn")
        self.assertTrue(acknowledge.args[0].endswith("/answerCallbackQuery"))
        self.assertEqual(acknowledge.kwargs["data"], {"callback_query_id": "BUTTON"})
        find_image.assert_called_once_with(RAONFOOD.source_id, timeout=10)
        self.assertTrue(send_photo.args[0].endswith("/sendPhoto"))
        self.assertEqual(send_photo.kwargs["data"], {
            "chat_id": "-123", "photo": image_url, "caption": RAONFOOD.caption,
        })
        self.assertEqual(next_poll.kwargs["json"]["offset"], 6)
        schedule.mark_manual.assert_called_once()
        schedule.publish_if_due.assert_called_once()
        self.assertEqual([record[0] for record in schedule.mock_calls],
                         ["mark_manual", "publish_if_due", "poll_timeout"])

    def test_ignores_other_chats_other_bots_and_unknown_menus(self):
        updates = [
            {"message": {"chat": {"id": 456}, "text": "/menu"}},
            {"message": {"chat": {"id": 123}, "text": "/menu@OtherBot"}},
            {"callback_query": {"id": "OTHER", "message": {"chat": {"id": 456}}, "data": "menu:_Rxkrxfn"}},
            {"callback_query": {"id": "UNKNOWN", "message": {"chat": {"id": 123}}, "data": "menu:unknown"}},
        ]
        with patch.object(telegram, "send_text") as send_text, \
                patch.object(telegram, "answer_callback_query") as acknowledge, \
                patch.object(handlers.menu_bot, "send_menu_photo") as send_photo:
            for update in updates:
                handlers.handle_update(update, "TEST", 123, "testbot")

        send_text.assert_not_called()
        send_photo.assert_not_called()
        acknowledge.assert_called_once_with("TEST", "UNKNOWN")

    def test_poll_retries_connection_errors_and_continues_after_handler_failure(self):
        updates = [{"update_id": 4}, {"update_id": 5}]
        schedule = Mock()
        schedule.poll_timeout.return_value = 30
        with patch.object(telegram, "get_updates", side_effect=[requests.ConnectionError(), updates, KeyboardInterrupt]) as poll, \
                patch.object(handlers, "handle_update", side_effect=[RuntimeError(), None]) as handle, \
                patch.object(config, "logger"), patch.object(run_listener.time, "sleep") as sleep:
            with self.assertRaises(KeyboardInterrupt):
                run_listener.listen("TEST", 123, "testbot", schedule)

        sleep.assert_called_once_with(run_listener.POLL_RETRY_SECONDS)
        self.assertEqual(poll.call_args_list, [
            call("TEST", None, timeout=1), call("TEST", None, timeout=1), call("TEST", 6, timeout=30),
        ])
        self.assertEqual(handle.call_count, 2)
