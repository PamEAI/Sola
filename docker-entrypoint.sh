#!/bin/sh
set -e

# Substitute environment variables into the Nginx config template.
envsubst '\$BACKEND_HOST \$BACKEND_PORT' < /etc/nginx/conf.d/default.conf.template > /etc/nginx/conf.d/default.conf

exec "$@"
