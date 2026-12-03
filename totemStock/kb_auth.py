"""KB증권 Open API 토큰을 발급하고 만료 전까지 메모리에 보관한다."""
import time

import requests

from lib import env
from totemStock.broker import BrokerAuthError

API_BASE_URL = "https://developer.kbsec.com:32484"
TOKEN_URL = f"{API_BASE_URL}/oauth2/token"
REFRESH_MARGIN_SECONDS = 60
_cached_token = None


class TokenError(BrokerAuthError):
    """토큰 발급에 필요한 설정이나 API 응답에 문제가 있다."""


def get_access_token():
    global _cached_token

    if _cached_token is not None:
        token, refresh_at = _cached_token
        if time.monotonic() < refresh_at:
            return token

    try:
        app_key = env.get_required_env("KB_OPENAPI_APP_KEY")
        app_secret = env.get_required_env("KB_OPENAPI_APP_SECRET")
    except RuntimeError:
        raise TokenError("KB증권 API 키가 아직 설정되지 않았어요.") from None

    payload = {
        "dataHeader": {"ipAddr": "", "macAddr": ""},
        "dataBody": {
            "appKey": app_key,
            "appSecret": app_secret,
            "grantType": "client_credentials",
        },
    }
    requested_at = time.monotonic()
    try:
        response = requests.post(TOKEN_URL, json=payload, timeout=10, allow_redirects=False)
        response.raise_for_status()
        result = response.json()
        header = result.get("dataHeader", {})
        if str(header.get("resultCode", "200")) != "200" or header.get("processCode", "0000") != "0000":
            raise TokenError("KB증권이 토큰 발급을 거절했어요. 앱 키와 서비스 신청 상태를 확인해 주세요.")
        body = result.get("dataBody", result)
        token = body["access_token"]
        expires_in = int(body["expires_in"])
    except requests.RequestException as exc:
        status = getattr(exc.response, "status_code", None)
        detail = f" (HTTP {status})" if status else ""
        raise TokenError(f"KB증권에 연결하지 못했어요{detail}.") from None
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        raise TokenError("KB증권 토큰 응답을 확인하지 못했어요.") from None

    if not isinstance(token, str) or not token.strip() or expires_in <= 0:
        raise TokenError("KB증권 토큰 응답을 확인하지 못했어요.")

    _cached_token = (token, requested_at + expires_in - REFRESH_MARGIN_SECONDS)
    return token
