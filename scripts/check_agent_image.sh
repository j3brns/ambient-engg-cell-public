#!/bin/sh
# Start the real agent image without any network interface; probe its local HTTP health.
set -eu
image=${1:?Provide the locally built image tag}
mkdir -p dist/verification
container=$(docker run --detach --network none \
  --env OTEL_SDK_DISABLED=true --env AWS_EC2_METADATA_DISABLED=true \
  --env AWS_ACCESS_KEY_ID=test --env AWS_SECRET_ACCESS_KEY=test \
  --env AWS_CONFIG_FILE=/dev/null --env AWS_SHARED_CREDENTIALS_FILE=/dev/null \
  "$image")
cleanup() {
  docker logs "$container" > dist/verification/agent-image.log 2>&1 || true
  docker rm --force "$container" >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
attempt=0
while [ "$attempt" -lt 30 ]; do
  if docker exec "$container" python -c \
    "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8080/ping', timeout=2); assert r.status == 200" \
    >/dev/null 2>&1; then
    docker exec "$container" python -c \
      "import ambient_cell; assert 'site-packages' in ambient_cell.__file__; print('Installed agent image responds on /ping with network disabled')"
    docker image inspect --format '{{json .Id}}' "$image" > dist/verification/agent-image.json
    exit 0
  fi
  attempt=$((attempt + 1))
  sleep 1
done
echo 'Agent image did not become healthy within the bounded startup window' >&2
exit 1
