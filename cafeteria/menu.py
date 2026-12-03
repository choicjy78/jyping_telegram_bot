"""식당 메뉴를 조회하고 전송하는 데 필요한 설정."""
from dataclasses import dataclass, field
from types import ModuleType


@dataclass(frozen=True)
class Menu:
    name: str
    source: ModuleType
    source_id: str
    caption: str
    lookup_stage: str
    lookup_error_stage: str
    options: dict = field(default_factory=dict)
    token_env: str | None = None
    refresh_interval_minutes: int = 5
