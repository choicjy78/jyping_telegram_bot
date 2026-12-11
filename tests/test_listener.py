import datetime
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch

import requests

from cafeteria import config, handlers, image_cache, run_listener
from cafeteria.business_hours import CLOSED_MESSAGE, SEOUL
from cafeteria.image_cache import MenuImageCache
from cafeteria.lunch_schedule import LunchSchedule
from cafeteria.raonfood import RAONFOOD
from lib import telegram


class ListenerTests(unittest.TestCase):
    now = datetime.datetime(2026, 11, 30, 10, 0, tzinfo=SEOUL)

    def test_menu_request_and_button_send_the_selected_photo(self):
        command = {"update_id": 4, "message": {
            "chat": {"id": -123}, "text": "/menu@TestBot", "date": int(self.now.timestamp()),
        }}
        callback = {
            "update_id": 5,
            "callback_query": {
                "id": "BUTTON", "message": {"chat": {"id": -123}},
                "data": "menu:_Rxkrxfn",
            },
        }
        response = Mock()
        second_callback = {**callback, "update_id": 6, "callback_query": {**callback["callback_query"], "id": "SECOND"}}
        response.json.return_value = {"result": [command, callback, second_callback]}
        photo_response = Mock()
        photo_response.json.return_value = {"result": {"message_id": 7, "photo": [{"file_id": "CACHED_PHOTO"}]}}
        http_responses = [response, Mock(), Mock(), photo_response, Mock(), photo_response, KeyboardInterrupt]
        image_url = "https://example.invalid/raonfood.jpg"
        photo = ("menu.jpg", b"menu photo", "image/jpeg")
        schedule = Mock()
        schedule.poll_timeout.return_value = 30
        with patch.object(telegram.requests, "post", side_effect=http_responses) as post, \
                patch.object(config, "initialize"), patch.dict(os.environ, FSBOT="TEST", FSBOT_CHATID="-123"), \
                patch.object(RAONFOOD.source, "find_image_url", return_value=image_url) as find_image, \
                patch("cafeteria.image_cache._download_image", return_value=photo), \
                patch.object(run_listener, "datetime", Mock(datetime=Mock(now=Mock(return_value=self.now)))):
            cache = MenuImageCache()
            cache.get_image(RAONFOOD, day=self.now.date())
            with patch.object(cache, "refresh_if_due"), self.assertRaises(KeyboardInterrupt):
                run_listener.listen("TEST", -123, "testbot", schedule, cache, lambda fn, *args: fn(*args))

        first_poll, send_text, acknowledge, send_photo, _, resend_photo, next_poll = post.call_args_list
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
            "chat_id": "-123", "caption": RAONFOOD.caption,
        })
        self.assertEqual(send_photo.kwargs["files"], {"photo": photo})
        self.assertTrue(resend_photo.args[0].endswith("/sendPhoto"))
        self.assertEqual(resend_photo.kwargs["data"]["photo"], "CACHED_PHOTO")
        self.assertNotIn("files", resend_photo.kwargs)
        self.assertEqual(next_poll.kwargs["json"]["offset"], 7)
        schedule.publish_if_due.assert_called_once()
        self.assertEqual([record[0] for record in schedule.mock_calls],
                         ["publish_if_due", "poll_timeout"])

    def test_ignores_other_chats_other_bots_and_unknown_menus(self):
        updates = [
            {"message": {"chat": {"id": 456}, "text": "/menu"}},
            {"message": {"chat": {"id": 123}, "text": "/menu@OtherBot"}},
            {"callback_query": {"id": "OTHER", "message": {"chat": {"id": 456}}, "data": "menu:_Rxkrxfn"}},
            {"callback_query": {"id": "UNKNOWN", "message": {"chat": {"id": 123}}, "data": "menu:unknown"}},
        ]
        submit_photo = Mock()
        with patch.object(telegram, "send_text") as send_text, \
                patch.object(telegram, "answer_callback_query") as acknowledge:
            for update in updates:
                handlers.handle_update(update, "TEST", 123, "testbot", now=self.now,
                                       cache=Mock(), submit_photo=submit_photo)

        send_text.assert_not_called()
        submit_photo.assert_not_called()
        acknowledge.assert_called_once_with("TEST", "UNKNOWN")

    def test_commands_and_buttons_receive_closed_response_outside_hours(self):
        command = {"message": {"chat": {"id": 123}, "text": "/menu", "date": int(self.now.timestamp())}}
        callback = {"callback_query": {"id": "BUTTON", "message": {"chat": {"id": 123}}, "data": "menu:_Rxkrxfn"}}
        for now in (self.now - datetime.timedelta(seconds=1), self.now.replace(hour=13)):
            submit_photo = Mock()
            options = {"now": now, "cache": Mock(), "submit_photo": submit_photo}
            with self.subTest(now=now), patch.object(telegram, "send_text") as send_text, \
                    patch.object(telegram, "answer_callback_query") as acknowledge:
                handlers.handle_update(command, "TEST", 123, "testbot", **options)
                handlers.handle_update(callback, "TEST", 123, "testbot", **options)
                send_text.assert_called_once_with("TEST", 123, CLOSED_MESSAGE)
                acknowledge.assert_called_once_with("TEST", "BUTTON", text=CLOSED_MESSAGE)
                submit_photo.assert_not_called()

    def test_friday_serves_menu_requests_without_sending_lunch_poll(self):
        friday = self.now.replace(day=4, month=12, hour=11, minute=30)
        updates = [
            {"update_id": 4, "message": {"chat": {"id": 123}, "text": "/menu", "date": int(friday.timestamp())}},
            {"update_id": 5, "callback_query": {
                "id": "BUTTON", "message": {"chat": {"id": 123}}, "data": "menu:_Rxkrxfn",
            }},
        ]
        directory = self.enterContext(tempfile.TemporaryDirectory())
        schedule = LunchSchedule(Path(directory) / "lunch.state")
        cache = MenuImageCache()
        submit_photo = Mock()
        with patch.object(telegram, "get_updates", side_effect=[updates, KeyboardInterrupt]) as poll, \
                patch.object(telegram.requests, "post") as post, \
                patch.object(image_cache, "Thread") as refresh, \
                patch.object(run_listener, "datetime", Mock(datetime=Mock(now=Mock(return_value=friday)))):
            with self.assertRaises(KeyboardInterrupt):
                run_listener.listen("TEST", 123, "testbot", schedule, cache, submit_photo)

        self.assertEqual(poll.call_args_list, [call("TEST", None, timeout=1), call("TEST", 6, timeout=30)])
        self.assertEqual([request.args[0].rsplit("/", 1)[-1] for request in post.call_args_list],
                         ["sendMessage", "answerCallbackQuery"])
        self.assertEqual(refresh.call_args_list, [
            call(target=cache._refresh_menu, args=(menu, friday.date()), daemon=True) for menu in config.MENUS
        ])
        submit_photo.assert_called_once_with(cache.send_photo, RAONFOOD, friday.date())

    def test_queued_commands_sent_yesterday_or_before_opening_do_not_open_menu(self):
        for sent_at in (self.now - datetime.timedelta(days=1), self.now - datetime.timedelta(minutes=1)):
            update = {"message": {"chat": {"id": 123}, "text": "/menu", "date": int(sent_at.timestamp())}}
            with self.subTest(sent_at=sent_at), patch.object(telegram, "send_text") as send_text:
                handlers.handle_update(update, "TEST", 123, "testbot", now=self.now,
                                       cache=Mock(), submit_photo=Mock())
                send_text.assert_called_once_with("TEST", 123, CLOSED_MESSAGE)

    def test_poll_retries_connection_errors_and_continues_after_handler_failure(self):
        updates = [{"update_id": 4}, {"update_id": 5}]
        schedule = Mock()
        schedule.poll_timeout.return_value = 30
        with patch.object(telegram, "get_updates", side_effect=[requests.ConnectionError(), updates, KeyboardInterrupt]) as poll, \
                patch.object(handlers, "handle_update", side_effect=[RuntimeError(), None]) as handle, \
                patch.object(config, "logger"), patch.object(run_listener.time, "sleep") as sleep, \
                patch.object(run_listener, "datetime", Mock(datetime=Mock(now=Mock(return_value=self.now)))):
            with self.assertRaises(KeyboardInterrupt):
                run_listener.listen("TEST", 123, "testbot", schedule, Mock(), Mock())

        sleep.assert_called_once_with(run_listener.POLL_RETRY_SECONDS)
        self.assertEqual(poll.call_args_list, [
            call("TEST", None, timeout=1), call("TEST", None, timeout=1), call("TEST", 6, timeout=30),
        ])
        self.assertEqual(handle.call_count, 2)
