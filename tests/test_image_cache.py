import datetime
import unittest
from unittest.mock import MagicMock, call, patch

import requests

from cafeteria import config, image_cache
from cafeteria.business_hours import SEOUL
from cafeteria.raonfood import RAONFOOD


class MenuImageCacheTests(unittest.TestCase):
    def setUp(self):
        self.cache = image_cache.MenuImageCache()
        self.prepare_at = datetime.datetime(2026, 11, 30, 10, 55, tzinfo=SEOUL)
        self.url = "https://example.invalid/menu.jpg"

    def test_prefetch_starts_once_per_day_at_1055(self):
        with patch.object(image_cache, "Thread") as thread:
            self.cache.warm_if_due(self.prepare_at - datetime.timedelta(seconds=1))
            thread.assert_not_called()
            self.cache.warm_if_due(self.prepare_at)
            self.cache.warm_if_due(self.prepare_at + datetime.timedelta(minutes=1))
            self.assertEqual(thread.call_args_list, [
                call(target=self.cache._warm_menu, args=(menu, self.prepare_at.date()), daemon=True)
                for menu in config.MENUS
            ])
            self.assertEqual(thread.return_value.start.call_count, len(config.MENUS))

    def test_original_bytes_are_reused_for_the_same_day_only(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.headers = {"Content-Type": "image/jpeg; charset=binary"}
        response.iter_content.side_effect = [[b"first", b" photo"], [b"second photo"]]
        with patch.object(image_cache.menu_bot, "find_menu_image_url", return_value=self.url) as lookup, \
                patch.object(image_cache.requests, "get", return_value=response) as download:
            today = self.prepare_at.date()
            photo = self.cache.get_image(RAONFOOD, day=today)
            self.assertEqual(photo[1:], (b"first photo", "image/jpeg"))
            self.assertIs(self.cache.get_image(RAONFOOD, day=today), photo)
            lookup.assert_called_once_with(RAONFOOD, timeout=10)
            download.assert_called_once_with(self.url, stream=True, timeout=10)

            tomorrow = today + datetime.timedelta(days=1)
            self.assertEqual(self.cache.get_image(RAONFOOD, day=tomorrow)[1], b"second photo")

    def test_failed_download_can_use_url_and_later_populate_cache(self):
        photo = ("menu.jpg", b"photo", "image/jpeg")
        day = self.prepare_at.date()
        with patch.object(image_cache.menu_bot, "find_menu_image_url", return_value=self.url), \
                patch.object(image_cache, "_download_image", side_effect=[requests.Timeout(), photo]) as download, \
                patch.object(config, "logger"):
            self.assertEqual(self.cache.get_image(RAONFOOD, day=day), self.url)
            self.assertIs(self.cache.get_image(RAONFOOD, day=day), photo)
            self.assertIs(self.cache.get_image(RAONFOOD, day=day), photo)
            self.assertEqual(download.call_count, 2)
