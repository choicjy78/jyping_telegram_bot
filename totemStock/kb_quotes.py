"""KB증권의 국내주식 통합 현재가를 조회한다."""
from datetime import datetime
from decimal import Decimal, InvalidOperation

import requests

from lib import env
from totemStock import kb_auth
from totemStock.broker import BrokerError, ExchangeRate, ExchangeRateSummary, IndexQuote, StockQuote, StockSuggestion

QUOTE_URL = f"{kb_auth.API_BASE_URL}/api/v1/ivu10140"
CHART_URL = f"{kb_auth.API_BASE_URL}/api/v1/ivs11560"
MARKET_CAP_RANKING_URL = f"{kb_auth.API_BASE_URL}/api/v1/ivs10920"
EXCHANGE_RATE_URL = f"{kb_auth.API_BASE_URL}/api/v1/iva60190"
INDEX_MARKETS = {"KOSPI": ("5", "KGG01P"), "KOSDAQ": ("6", "QGG01P")}
QUOTE_SUCCESS_CODES = {"0000", "0024"}
WON_PER_EOK = 100_000_000
# 상한가·상승, 보합, 하한가·하락 순서의 전일대비구분코드.
CHANGE_DIRECTIONS = {"1": 1, "2": 1, "3": 0, "4": -1, "5": -1}


def request_quote_body(url: str, data_body: dict, label: str) -> dict:
    token = kb_auth.get_access_token()
    app_key = env.get_required_env("KB_OPENAPI_APP_KEY")
    try:
        response = requests.post(
            url,
            headers={"appKey": app_key, "Authorization": f"bearer {token}"},
            json={
                "dataHeader": {"ipAddr": "127.0.0.1", "macAddr": "00:00:00:00:00:00"},
                "dataBody": data_body,
            },
            timeout=10,
            allow_redirects=False,
        )
        response.raise_for_status()
        result = response.json()
        header = result.get("dataHeader", {})
        if str(header.get("resultCode", "200")) != "200" or header.get("processCode", "0000") not in QUOTE_SUCCESS_CODES:
            raise BrokerError(f"KB증권에서 {label} 정보를 조회하지 못했어요.")
        return result["dataBody"]
    except requests.RequestException:
        raise BrokerError(f"KB증권 {label} 조회에 실패했어요. 잠시 후 다시 시도해 주세요.") from None
    except (AttributeError, KeyError, TypeError, ValueError):
        raise BrokerError(f"KB증권 {label} 응답을 읽지 못했어요.") from None


def get_stock_quote(stock_code: str) -> StockQuote:
    body = request_quote_body(QUOTE_URL, {"excg_clsf": "0", "shrt_cd": stock_code}, "현재가")
    try:
        name = body["is_nm"].strip()
        price = int(str(body["now_prc"]).replace(",", ""))
    except (AttributeError, KeyError, TypeError, ValueError):
        raise BrokerError("KB증권 현재가 응답을 읽지 못했어요.") from None

    if not name or price <= 0:
        raise BrokerError("이 종목의 현재가를 확인할 수 없어요.")

    change_amount, change_rate = parse_daily_change(body)
    market_cap_eok = parse_nonnegative_int(body.get("opn_prc_tl_amt"))
    return StockQuote(
        name=name, price=price, market="KRX·NXT 통합", source="KB증권",
        change_amount=int(change_amount) if change_amount is not None else None, change_rate=change_rate,
        market_cap_won=market_cap_eok * WON_PER_EOK if market_cap_eok else None,
        volume=parse_nonnegative_int(body.get("acml_vlm")),
    )


def get_top_market_cap(limit: int) -> list[StockSuggestion]:
    body = request_quote_body(MARKET_CAP_RANKING_URL, {"inq_cnt": str(limit)}, "시가총액 순위")
    try:
        return [
            StockSuggestion(code=row["is_cd"].strip(), name=row["is_nm"].strip())
            for row in (body["out"] or [])[:limit]
        ]
    except (AttributeError, KeyError, TypeError):
        raise BrokerError("KB증권 시가총액 순위 응답을 읽지 못했어요.") from None


def get_index_quote(symbol: str) -> IndexQuote:
    market, index_id = INDEX_MARKETS[symbol]
    body = request_quote_body(CHART_URL, {
        "info_ccd": "1",
        "mkt_clsf": market,
        "chrt_clsf": "D",
        "minute_tck_indx": "",
        "is_cd": index_id,
        "inq_clsf": "2",
        "strt_dy": "",
        "inq_cnt": "2",
    }, "시장지수")
    try:
        row = max(
            body.get("out2") or [],
            key=lambda item: (item["dt"], item.get("tm") or ""),
            default=None,
        )
        if row is None:
            raise BrokerError(f"{symbol} 종합지수를 찾지 못했어요.")
        trading_date = datetime.strptime(row["dt"], "%Y%m%d").date()
        value = Decimal(str(row["cls_prc_p2"]).replace(",", "").strip())
    except (AttributeError, InvalidOperation, KeyError, TypeError, ValueError):
        raise BrokerError("KB증권 시장지수 응답을 읽지 못했어요.") from None

    if not value.is_finite() or value <= 0:
        raise BrokerError(f"{symbol} 지수를 확인할 수 없어요.")
    change_points, change_rate = parse_daily_change(row)
    if change_points is None:
        # 과거 일봉에는 전일대비 값이 비어 있어 전일 종가로 보완한다.
        try:
            previous_close = Decimal(str(row.get("bdy_cls_prc_p2", "")).replace(",", "").strip())
        except InvalidOperation:
            previous_close = Decimal(0)
        if previous_close.is_finite() and previous_close > 0:
            change_points = value - previous_close
            change_rate = change_points / previous_close * 100
    return IndexQuote(symbol, value, "KB증권", trading_date, change_points, change_rate)


def get_exchange_rates() -> ExchangeRateSummary:
    body = request_quote_body(EXCHANGE_RATE_URL, {}, "환율")
    rates = []
    try:
        for row in body["out2"] or []:
            code = row["crncy_cd"].strip()[:6]
            raw_price = str(row["cls_prc_p4"]).replace(",", "").strip()
            if len(code) != 6 or not raw_price:
                continue
            value = Decimal(raw_price)
            if value.is_finite() and value > 0:
                rates.append(ExchangeRate(f"{code[:3]}/{code[3:]}", value))
    except (AttributeError, InvalidOperation, KeyError, TypeError):
        raise BrokerError("KB증권 환율 응답을 읽지 못했어요.") from None

    if not rates:
        raise BrokerError("KB증권에서 조회할 수 있는 환율이 없어요.")
    return ExchangeRateSummary(rates, "KB증권")


def parse_nonnegative_int(value: object) -> int | None:
    try:
        number = int(str(value).replace(",", ""))
    except ValueError:
        return None
    return number if number >= 0 else None


def parse_daily_change(body: dict) -> tuple[Decimal | None, Decimal | None]:
    direction = CHANGE_DIRECTIONS.get(str(body.get("bdy_cmpr_ccd", "")).strip())
    if direction is None:
        return None, None

    try:
        amount = Decimal(str(body.get("bdy_cmpr", "")).replace(",", "").strip())
        rate = Decimal(str(body.get("up_dwn_r_p2", "")).strip())
    except InvalidOperation:
        return None, None
    if not amount.is_finite() or not rate.is_finite():
        return None, None
    return direction * abs(amount), direction * abs(rate)
