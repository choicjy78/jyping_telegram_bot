import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch

import requests

from cafeteria import config, handlers, menu_bot
from cafeteria.lunch_schedule import LunchSchedule, SEOUL
from lib import holidays


class LunchScheduleTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.state_path = Path(directory) / "lunch.state"
        self.schedule = LunchSchedule(self.state_path)
        self.lunch = datetime.datetime(2026, 11, 30, 11, 30, tzinfo=SEOUL)
        self.delivery = Mock()
        self.enterContext(patch.object(handlers, "send_menu_choices", self.delivery.choices))
        self.enterContext(patch.object(menu_bot.telegram, "send_poll", self.delivery.poll))

    def test_weekday_sends_only_one_poll_with_menu_command_across_restart(self):
        before_lunch = self.lunch - datetime.timedelta(seconds=2)
        self.assertEqual(self.schedule.poll_timeout(before_lunch), 2)
        self.schedule.publish_if_due(before_lunch, "TOKEN", 123)
        self.assertEqual(self.delivery.mock_calls, [])

        self.schedule.publish_if_due(self.lunch, "TOKEN", 123)
        LunchSchedule(self.state_path).publish_if_due(self.lunch, "TOKEN", 123)
        self.assertEqual(self.delivery.mock_calls, [
            call.poll("TOKEN", 123, "오늘 점심은 어디서 먹을까요?",
                      [menu.name for menu in config.MENUS] + [config.POLL_EXTRA_OPTION],
                      is_anonymous=True, open_period=20 * 60,
                      description="/menu@foodsketch_bot",
                      description_entities=[{"type": "bot_command", "offset": 0, "length": 20}]),
        ])

    def test_preexisting_menu_records_do_not_suppress_the_poll(self):
        for state in ("manual", "automatic_menu"):
            with self.subTest(state=state):
                self.delivery.reset_mock()
                self.state_path.write_text(f"{self.lunch.date()} {state}\n", encoding="utf-8")
                LunchSchedule(self.state_path).publish_if_due(self.lunch, "TOKEN", 123)
                self.delivery.choices.assert_not_called()
                self.delivery.poll.assert_called_once()

    def test_ignores_weekends_holidays_and_missed_time_window(self):
        self.schedule.publish_if_due(self.lunch - datetime.timedelta(days=1), "TOKEN", 123)
        self.schedule.publish_if_due(self.lunch + datetime.timedelta(minutes=1), "TOKEN", 123)
        with patch.object(holidays, "is_korean_holiday", return_value=True):
            self.schedule.publish_if_due(self.lunch, "TOKEN", 123)
        self.assertEqual(self.delivery.mock_calls, [])

    def test_failed_poll_retries_without_sending_a_menu(self):
        self.delivery.poll.side_effect = [requests.ConnectTimeout(), None]
        with patch.object(config, "logger"):
            self.schedule.publish_if_due(self.lunch, "TOKEN", 123)
        self.schedule.publish_if_due(self.lunch, "TOKEN", 123)
        self.delivery.poll.assert_called_once()

        self.schedule.publish_if_due(self.lunch + datetime.timedelta(seconds=5), "TOKEN", 123)
        self.delivery.choices.assert_not_called()
        self.assertEqual(self.delivery.poll.call_count, 2)
