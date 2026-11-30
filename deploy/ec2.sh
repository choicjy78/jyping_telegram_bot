#!/usr/bin/env bash
set -euo pipefail

project_dir=/home/ubuntu/jyping_telegram_bot
service=jyping-telegram-bot.service

disable_menu_cron() {
    local cron_user=$1 current_cron updated_cron
    if ! current_cron=$(LC_ALL=C crontab -u "$cron_user" -l 2>&1); then
        if [[ "$current_cron" == "no crontab for $cron_user" ]]; then
            return
        fi
        printf 'Unable to read %s crontab.\n' "$cron_user" >&2
        return 1
    fi

    updated_cron=$(printf '%s\n' "$current_cron" | awk -v project_dir="$project_dir" '
        /^[[:space:]]*#/ { print; next }
        $0 ~ (project_dir "([/[:space:]\"\047]|$)") {
            if ($0 ~ /(^|[[:space:]\/"\047])cafeteria\/(run_all|imeal|thefoodsketch|starvalleyfoodforyou|dae_theirum|raonfood)\.py([[:space:]"\047;&>]|$)/) {
                print "# Disabled by jyping-telegram-bot deployment: " $0
                next
            }
        }
        { print }
    ')
    if [[ "$current_cron" != "$updated_cron" ]]; then
        printf '%s\n' "$updated_cron" | crontab -u "$cron_user" -
        printf 'Disabled legacy menu jobs in %s crontab.\n' "$cron_user"
    fi
}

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
        disable_menu_cron ubuntu
        disable_menu_cron root
        systemctl is-active "$service"
        exit 0
    fi
    sleep 1
done

printf 'The Telegram listener did not start successfully.\n' >&2
exit 1
