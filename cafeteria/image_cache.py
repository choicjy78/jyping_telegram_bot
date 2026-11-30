"""식당별 메뉴 이미지 원본을 한국 시간 기준 하루 동안 캐시한다."""
import mimetypes
from threading import Lock, Thread

import requests

from cafeteria import business_hours, config, menu_bot

MAX_PHOTO_BYTES = 10_000_000


def _download_image(url, timeout):
    with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if not content_type.startswith("image/"):
            raise ValueError("메뉴 이미지 응답 형식이 올바르지 않습니다.")

        content = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            if len(content) + len(chunk) > MAX_PHOTO_BYTES:
                raise ValueError("메뉴 이미지가 최대 전송 크기를 초과했습니다.")
            content.extend(chunk)
        if not content:
            raise ValueError("메뉴 이미지가 비어 있습니다.")

    extension = mimetypes.guess_extension(content_type) or ""
    return f"menu{extension}", bytes(content), content_type


class MenuImageCache:
    def __init__(self):
        self._images = {}
        self._locks = {menu.source_id: Lock() for menu in config.MENUS}
        self._last_warm_day = None

    def get_image(self, menu, *, day, timeout=10):
        with self._locks[menu.source_id]:
            cached_day, photo = self._images.get(menu.source_id, (None, None))
            if cached_day == day:
                return photo

            image_url = menu_bot.find_menu_image_url(menu, timeout=timeout)
            try:
                photo = _download_image(image_url, timeout)
            except (requests.RequestException, ValueError) as exc:
                config.logger.warning("메뉴 이미지 캐시 다운로드 실패: source_id=%s error_type=%s",
                                      menu.source_id, type(exc).__name__)
                return image_url

            self._images[menu.source_id] = day, photo
            return photo

    def _warm_menu(self, menu, day):
        try:
            self.get_image(menu, day=day)
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            config.logger.warning("메뉴 이미지 사전 조회 실패: source_id=%s error_type=%s",
                                  menu.source_id, type(exc).__name__)

    def warm_if_due(self, now):
        day = now.date()
        if self._last_warm_day == day or now.time() >= business_hours.CLOSE_TIME:
            return
        if now < business_hours.prefetch_at(day):
            return

        self._last_warm_day = day
        for menu in config.MENUS:
            Thread(target=self._warm_menu, args=(menu, day), daemon=True).start()
