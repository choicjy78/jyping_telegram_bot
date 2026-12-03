"""식당별 메뉴 이미지와 텔레그램 파일 ID를 당일 캐시한다."""
from functools import partial
import mimetypes
from threading import RLock, Thread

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
        self._locks = {menu.source_id: RLock() for menu in config.MENUS}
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
                photo = image_url

            self._images[menu.source_id] = day, photo
            return photo

    def send_photo(self, menu, day):
        # 같은 식당의 동시 요청은 첫 업로드가 발급한 파일 ID를 공유한다.
        with self._locks[menu.source_id]:
            try:
                result = menu_bot.send_menu_photo(menu, load_image=partial(self.get_image, day=day))
            except (requests.RequestException, RuntimeError, ValueError) as exc:
                if getattr(getattr(exc, "response", None), "status_code", None) == 400:
                    self._images.pop(menu.source_id, None)
                config.logger.warning("메뉴 요청 전송 실패: source_id=%s error_type=%s",
                                      menu.source_id, type(exc).__name__)
                return

            photos = result.get("photo", [])
            if photos:
                self._images[menu.source_id] = day, photos[-1]["file_id"]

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
