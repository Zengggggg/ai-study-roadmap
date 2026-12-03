#!/bin/sh
set -eu

: "${RABBITMQ_DEFAULT_PASS:?RABBITMQ_DEFAULT_PASS must be set}"

password_hash=$(
  /opt/rabbitmq/sbin/rabbitmqctl hash_password "$RABBITMQ_DEFAULT_PASS" | tail -n 1
)

sed \
  "s|__RABBITMQ_PASSWORD_HASH__|${password_hash}|g" \
  /etc/rabbitmq/definitions.template.json \
  > /tmp/rabbitmq-definitions.json

if grep -q "__RABBITMQ_PASSWORD_HASH__" /tmp/rabbitmq-definitions.json; then
  echo "RabbitMQ definitions still contain an unresolved password placeholder" >&2
  exit 1
fi

exec /usr/local/bin/docker-entrypoint.sh "$@"
