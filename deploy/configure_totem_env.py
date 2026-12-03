"""EC2에서 토템봇 전용 설정 중 비어 있는 항목만 원자적으로 채운다."""
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

REQUIRED_KEYS = (
    "TOTEMBOT", "TOTEMBOT_CHATID", "KB_OPENAPI_APP_KEY", "KB_OPENAPI_APP_SECRET", "DATA_GO_KR_SERVICE_KEY",
)


def main():
    path = Path(sys.argv[1])
    incoming = json.load(sys.stdin)
    if set(incoming) != set(REQUIRED_KEYS) or any(
        not isinstance(value, str) or not value.strip() or "\n" in value or "\r" in value
        for value in incoming.values()
    ):
        raise SystemExit("토템봇 설정 형식이 올바르지 않습니다.")

    lines = path.read_text(encoding="utf-8").splitlines()
    existing = {}
    for line in lines:
        name, separator, value = line.partition("=")
        if separator:
            existing.setdefault(name.strip(), value.strip().strip("\"'"))
    missing = [key for key in REQUIRED_KEYS if not existing.get(key)]
    if not missing:
        return

    lines = [line for line in lines if line.partition("=")[0].strip() not in missing]
    lines.extend(f"{key}={incoming[key]}" for key in missing)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
        try:
            temporary.write("\n".join(lines) + "\n")
            temporary.close()
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)
    print("누락된 토템봇 설정을 적용했습니다.")


if __name__ == "__main__":
    main()
