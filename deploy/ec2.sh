#!/usr/bin/env bash
set -euo pipefail

project_dir=/home/ubuntu/jyping_telegram_bot
menu_service=jyping-telegram-bot.service
totem_service=jyping-totem-stock.service

cd "$project_dir"
sudo -u ubuntu .venv/bin/python - <<'PY'
from pathlib import Path

from lib import env

env.load_env_file(Path(".env"))
required = ("TOTEMBOT", "TOTEMBOT_CHATID", "KB_OPENAPI_APP_KEY", "KB_OPENAPI_APP_SECRET", "DATA_GO_KR_SERVICE_KEY")
try:
    settings = {key: env.get_required_env(key) for key in required}
    if settings["TOTEMBOT"] == env.get_required_env("FSBOT"):
        raise RuntimeError("TOTEMBOT과 FSBOT에는 서로 다른 토큰을 설정하세요.")
except RuntimeError as exc:
    raise SystemExit(str(exc)) from None
PY

for service in "$menu_service" "$totem_service"; do
    install -m 0644 "$project_dir/deploy/$service" "/etc/systemd/system/$service"
done
systemctl daemon-reload

listener_ready() {
    local service=$1 ready_message=$2
    local invocation_id start_log
    invocation_id=$(systemctl show -p InvocationID --value "$service")
    [[ -n "$invocation_id" ]] || return 1
    start_log=$(journalctl --no-pager -o cat "_SYSTEMD_INVOCATION_ID=$invocation_id")
    [[ "$start_log" == *"$ready_message"* ]] && systemctl is-active --quiet "$service"
}

restart_listener() {
    local service=$1 ready_message=$2 attempt
    systemctl restart "$service"
    for (( attempt = 1; attempt <= 20; attempt++ )); do
        if listener_ready "$service" "$ready_message"; then
            systemctl enable "$service"
            systemctl is-active "$service"
            return
        fi
        sleep 1
    done

    printf 'The Telegram listener did not start successfully (%s).\n' "$service" >&2
    return 1
}

restart_listener "$menu_service" '메뉴 요청 수신 대기 중'
restart_listener "$totem_service" '주식 조회 요청 수신 대기 중'
