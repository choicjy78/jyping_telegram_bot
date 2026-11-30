#!/usr/bin/env bash
set -euo pipefail

project_dir=/home/ubuntu/jyping_telegram_bot
service=jyping-telegram-bot.service

install -m 0644 "$project_dir/deploy/$service" "/etc/systemd/system/$service"
systemctl daemon-reload
systemctl restart "$service"

listener_ready() {
    local invocation_id start_log
    invocation_id=$(systemctl show -p InvocationID --value "$service")
    [[ -n "$invocation_id" ]] || return 1
    start_log=$(journalctl --no-pager -o cat "_SYSTEMD_INVOCATION_ID=$invocation_id")
    [[ "$start_log" == *"메뉴 요청 수신 대기 중"* ]] && systemctl is-active --quiet "$service"
}

for (( attempt = 1; attempt <= 20; attempt++ )); do
    if listener_ready; then
        systemctl enable "$service"
        systemctl is-active "$service"
        exit 0
    fi
    sleep 1
done

printf 'The Telegram listener did not start successfully.\n' >&2
exit 1
