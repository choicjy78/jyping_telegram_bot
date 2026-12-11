"""식당별 메뉴 이미지와 텔레그램 파일 ID를 당일 캐시한다."""
from dataclasses import dataclass
from datetime import date, timedelta
import mimetypes
from threading import Lock, Thread

import requests

from cafeteria import business_hours, config, menu_bot

MAX_PHOTO_BYTES = 10_000_000


@dataclass
class CachedImage:
    day: date
    photo: tuple[str, bytes, str] | str
    file_id: str | None = None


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
        self._cache_lock = Lock()
        self._source_locks = {menu.source_id: Lock() for menu in config.MENUS}
        self._send_locks = {menu.source_id: Lock() for menu in config.MENUS}
        self._next_refresh = {}

    def _current_image(self, source_id, day):
        with self._cache_lock:
            image = self._images.get(source_id)
            if image is not None and image.day == day:
                return image

    def _fetch_image(self, menu, day, timeout):
        source_id = menu.source_id
        image_url = menu_bot.find_menu_image_url(menu, timeout=timeout)
        try:
            photo = _download_image(image_url, timeout)
        except (requests.RequestException, ValueError) as exc:
            config.logger.warning("메뉴 이미지 다운로드 실패: source_id=%s error_type=%s",
                                  source_id, type(exc).__name__)
            photo = image_url

        with self._cache_lock:
            current = self._images.get(source_id)
            if current is not None and current.day == day:
                if current.photo == photo or isinstance(photo, str):
                    return current
            image = CachedImage(day, photo)
            if current is None or current.day <= day:
                self._images[source_id] = image
            return image

    def _get_image(self, menu, day, timeout):
        source_id = menu.source_id
        current = self._current_image(source_id, day)
        if current is not None:
            return current
        with self._source_locks[source_id]:
            return self._current_image(source_id, day) or self._fetch_image(menu, day, timeout)

    def get_image(self, menu, *, day, timeout=10):
        image = self._get_image(menu, day, timeout)
        return image.file_id or image.photo

    def send_photo(self, menu, day):
        source_id = menu.source_id
        image = None

        def load_image(menu, timeout):
            nonlocal image
            image = self._get_image(menu, day, timeout)
            return image.file_id or image.photo

        # 같은 식당의 동시 요청은 첫 업로드가 발급한 파일 ID를 공유한다.
        with self._send_locks[source_id]:
            try:
                result = menu_bot.send_menu_photo(menu, load_image=load_image)
            except (requests.RequestException, RuntimeError, ValueError) as exc:
                if getattr(getattr(exc, "response", None), "status_code", None) == 400:
                    with self._cache_lock:
                        if image is not None and self._images.get(source_id) is image:
                            if image.file_id is not None:
                                image.file_id = None
                            else:
                                self._images.pop(source_id)
                config.logger.warning("메뉴 요청 전송 실패: source_id=%s error_type=%s",
                                      source_id, type(exc).__name__)
                return

            photos = result.get("photo", [])
            if photos:
                with self._cache_lock:
                    image.file_id = photos[-1]["file_id"]

    def _refresh_menu(self, menu, day):
        source_lock = self._source_locks[menu.source_id]
        if not source_lock.acquire(blocking=False):
            return
        try:
            self._fetch_image(menu, day, timeout=10)
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            config.logger.warning("메뉴 이미지 갱신 실패: source_id=%s error_type=%s",
                                  menu.source_id, type(exc).__name__)
        finally:
            source_lock.release()

    def refresh_if_due(self, now):
        if now.weekday() == business_hours.FRIDAY:
            return

        day = now.date()
        prefetch_at = business_hours.prefetch_at(day)
        if now < prefetch_at or now.time() >= business_hours.CLOSE_TIME:
            return

        for menu in config.MENUS:
            if now >= self._next_refresh.get(menu.source_id, prefetch_at):
                self._next_refresh[menu.source_id] = now + timedelta(minutes=menu.refresh_interval_minutes)
                Thread(target=self._refresh_menu, args=(menu, day), daemon=True).start()
