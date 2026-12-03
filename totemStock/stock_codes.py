"""공공데이터포털의 KRX 상장종목정보에서 국내 종목코드를 찾는다."""
import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from io import BytesIO
from urllib.parse import unquote
from zipfile import BadZipFile, ZipFile
from zoneinfo import ZoneInfo

import requests

from lib import env

LISTED_STOCK_URL = "https://apis.data.go.kr/1160100/GetKrxListedInfoService_V2/getItemInfo_V2"
MASTER_BASE_URL = "https://new.real.download.dws.co.kr/common/master"
MASTER_FILES = ("kospi_code.mst", "kosdaq_code.mst")
SEOUL = ZoneInfo("Asia/Seoul")
STOCK_CODE = re.compile(r"[0-9][0-9A-Za-z]{5}")
LOOKBACK_DAYS = 7


class StockCodeError(RuntimeError):
    """채팅에 표시할 수 있는 종목코드 검색 오류."""


@lru_cache(maxsize=2)
def load_master_codes(file_name: str, trading_date: date) -> dict[str, set[str]]:
    """거래일마다 갱신하는 한국투자증권 공개 종목 마스터를 읽는다."""
    try:
        response = requests.get(f"{MASTER_BASE_URL}/{file_name}.zip", timeout=5)
        response.raise_for_status()
        with ZipFile(BytesIO(response.content)) as archive:
            data = archive.read(file_name)
        codes = {}
        for line in data.splitlines():
            code = line[:9].decode("ascii").strip()
            name = line[21:61].decode("cp949").strip()
            if name and STOCK_CODE.fullmatch(code):
                codes.setdefault(name, set()).add(code)
    except (requests.RequestException, BadZipFile, KeyError, UnicodeError):
        raise StockCodeError("보조 종목 목록을 불러오지 못했어요. 종목코드로 조회해 주세요.") from None
    return codes


def resolve_stock_code(query: str) -> str:
    if STOCK_CODE.fullmatch(query):
        return query.upper()

    try:
        service_key = unquote(env.get_required_env("DATA_GO_KR_SERVICE_KEY"))
    except RuntimeError:
        raise StockCodeError("종목명 검색용 공공데이터포털 키가 설정되지 않았어요. 종목코드로 조회해 주세요.") from None

    today = datetime.now(SEOUL).date()
    for days_ago in range(1, LOOKBACK_DAYS + 1):
        base_date = today - timedelta(days=days_ago)
        try:
            response = requests.get(
                LISTED_STOCK_URL,
                params={
                    "serviceKey": service_key,
                    "resultType": "json",
                    "basDt": base_date.strftime("%Y%m%d"),
                    "itmsNm": query,
                    "numOfRows": 2,
                    "pageNo": 1,
                },
                timeout=5,
                allow_redirects=False,
            )
            response.raise_for_status()
            result = response.json()["response"]
            result_code = str(result["header"]["resultCode"]).zfill(2)
            if result_code == "03":
                continue
            if result_code != "00":
                detail = f" (공공데이터포털 오류 코드 {result_code})" if re.fullmatch(r"[0-9]{2}", result_code) else ""
                raise StockCodeError(f"종목명 검색에 실패했어요{detail}. 종목코드로 다시 시도해 주세요.")
            body = result["body"]
            items = (body.get("items") or {}).get("item") or []
            if not items:
                continue
            if int(body["totalCount"]) > 1:
                raise StockCodeError("같은 이름의 종목이 여러 개 있어요. 종목코드로 조회해 주세요.")
            item = items if isinstance(items, dict) else items[0]
            code = item["srtnCd"].strip().removeprefix("A").upper()
            if STOCK_CODE.fullmatch(code):
                return code
        except (requests.RequestException, AttributeError, IndexError, KeyError, TypeError, ValueError):
            raise StockCodeError("종목명 검색에 실패했어요. 종목코드로 다시 시도해 주세요.") from None
        raise StockCodeError("검색 결과에서 종목코드를 확인할 수 없어요.")

    # 상장종목정보에서 빠진 우선주 등은 공개 종목 마스터에서 확인한다.
    matches = set()
    for file_name in MASTER_FILES:
        matches.update(load_master_codes(file_name, today).get(query, ()))
    if len(matches) == 1:
        return matches.pop()
    if matches:
        raise StockCodeError("같은 이름의 종목이 여러 개 있어요. 종목코드로 조회해 주세요.")
    raise StockCodeError("일치하는 종목명이 없어요. 전체 종목명이나 종목코드를 입력해 주세요.")
