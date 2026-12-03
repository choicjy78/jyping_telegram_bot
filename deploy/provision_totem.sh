#!/usr/bin/env bash
set -euo pipefail

[[ -n ${TOTEMBOT_DEPLOY_ENV:-} ]] || exit 0

run_on_ec2() {
    local command_id
    command_id=$(aws ssm send-command --instance-ids "$EC2_INSTANCE_ID" \
        --document-name AWS-RunShellScript \
        --parameters "$(jq -n --arg command "$1" '{commands: [$command]}')" \
        --query 'Command.CommandId' --output text)
    if ! aws ssm wait command-executed --instance-id "$EC2_INSTANCE_ID" --command-id "$command_id"; then
        aws ssm get-command-invocation --instance-id "$EC2_INSTANCE_ID" --command-id "$command_id" \
            --query '{Status:Status,Error:StandardErrorContent}' --output json >&2
        return 1
    fi
    aws ssm get-command-invocation --instance-id "$EC2_INSTANCE_ID" --command-id "$command_id" \
        --query 'StandardOutputContent' --output text
}

remote_key=/run/jyping-totem-config-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT.pem
public_key=$(mktemp)
cleanup() {
    rm -f -- "$public_key"
    run_on_ec2 "rm -f -- '$remote_key'" >/dev/null || true
}
trap cleanup EXIT

# SSM에는 임시 공개 키와 암호문만 전달한다. 개인 키는 EC2에서 생성하고 사용한다.
run_on_ec2 "umask 077; openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -out '$remote_key' 2>/dev/null && openssl pkey -in '$remote_key' -pubout" > "$public_key"
ciphertext=$(printf '%s' "$TOTEMBOT_DEPLOY_ENV" | openssl pkeyutl -encrypt -pubin -inkey "$public_key" \
    -pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha256 | base64 | tr -d '\n')
source_encoded=$(base64 < deploy/configure_totem_env.py | tr -d '\n')

run_on_ec2 "$(cat <<EOF
bash <<'TOTEM_REMOTE'
set -euo pipefail
trap 'rm -f -- $remote_key' EXIT
printf '%s' '$ciphertext' | base64 -d |
    openssl pkeyutl -decrypt -inkey '$remote_key' -pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha256 |
    sudo -u ubuntu python3 -c 'import base64; exec(base64.b64decode(\"$source_encoded\"))' /home/ubuntu/jyping_telegram_bot/.env
TOTEM_REMOTE
EOF
)"
