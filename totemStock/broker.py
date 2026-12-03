"""토템봇이 증권사 연동에 사용하는 공통 인터페이스."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol


class BrokerError(RuntimeError):
    """채팅에 표시할 수 있는 증권사 오류."""


class BrokerAuthError(BrokerError):
    """채팅에 표시할 수 있는 증권사 인증 오류."""


@dataclass(frozen=True)
class StockQuote:
    name: str
    price: int
    market: str
    source: str
    change_amount: int | None = None
    change_rate: Decimal | None = None
    market_cap_won: int | None = None
    volume: int | None = None


@dataclass(frozen=True)
class IndexQuote:
    name: str
    value: Decimal
    source: str
    trading_date: date
    change_points: Decimal | None = None
    change_rate: Decimal | None = None


@dataclass(frozen=True)
class StockSuggestion:
    code: str
    name: str


@dataclass(frozen=True)
class ExchangeRate:
    pair: str
    value: Decimal


@dataclass(frozen=True)
class ExchangeRateSummary:
    rates: list[ExchangeRate]
    source: str


class StockBroker(Protocol):
    def get_top_market_cap(self, limit: int) -> list[StockSuggestion]:
        """시가총액 순서로 조회할 국내 종목을 반환한다."""
        ...

    def get_stock_quote(self, stock_code: str) -> StockQuote:
        """종목코드로 현재가를 조회한다."""
        ...

    def get_index_quote(self, symbol: str) -> IndexQuote:
        """시장 심볼로 가장 최근 일봉의 지수를 조회한다."""
        ...

    def get_exchange_rates(self) -> ExchangeRateSummary:
        """조회 가능한 통화쌍과 환율을 반환한다."""
        ...
