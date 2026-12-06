#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/check_environment.sh"
cd -- "$CARDIOVISION_ROOT"

research=0
browser=1
for option in "$@"; do
  case "$option" in
    --research) research=1 ;;
    --no-browser) browser=0 ;;
    --help|-h) printf 'Usage: %s [--research] [--no-browser]\n' "$0"; exit 0 ;;
    *) fail "Unknown option: $option"; exit 2 ;;
  esac
done

step() { printf '\n%s\n' "$*"; }
show_service_diagnostics() {
  printf '\nCompose service status and recent logs\n' >&2
  compose_selected ps --all >&2 || true
  compose_selected logs --no-color --tail 80 api frontend >&2 || true
  printf '\nRun %s again to retry. Check port and Docker diagnostics in docs/TEAM_SETUP.md.\n' "$0" >&2
}

check_host_http() {
  local route=$1 port=$2 url="http://127.0.0.1:$2$1"
  if command -v curl >/dev/null 2>&1; then
    curl --noproxy '*' --silent --show-error --fail --max-time 8 "$url" >/dev/null
  elif command -v wget >/dev/null 2>&1; then
    wget --no-proxy -q -T 8 -O /dev/null "$url"
  else
    (
      local status
      exec 3<>"/dev/tcp/127.0.0.1/$port" || exit 1
      printf 'GET %s HTTP/1.0\r\nHost: localhost:%s\r\nConnection: close\r\n\r\n' "$route" "$port" >&3
      IFS= read -r -t 8 status <&3 || exit 1
      [[ "$status" == HTTP/*' 200 '* ]]
    )
  fi
}

step 'Checking the local Docker Engine and Compose configuration'
prepare_environment 1 || exit 1
configure_services "$research" || { fail 'Compose configuration failed. Run docker compose config --quiet for details.'; exit 1; }

step 'Building or reusing application images'
if ! compose_selected build; then
  fail 'Image build failed. Review the output above, then check Docker disk space with docker system df.'
  exit 1
fi

step 'Checking available model and research assets'
if ! compose_selected run --rm --no-deps -T api python -m scripts.asset_check --prepare; then
  fail 'Asset preparation failed. Review the output above and the locations in docs/ASSET_MANIFEST.md.'
  exit 1
fi

step 'Starting the services and waiting for container health checks'
if ! compose_selected up --detach --wait --wait-timeout 180; then
  fail 'Services did not start or pass their container health checks.'
  show_service_diagnostics
  exit 1
fi

step 'Verifying API, database, model and frontend readiness'
if ! compose_selected exec -T api python -m scripts.verify_services \
  --frontend-url http://frontend:8080 --api-url http://127.0.0.1:8000 --timeout 30; then
  fail 'The running services failed their readiness verification.'
  show_service_diagnostics
  exit 1
fi

published=$(compose_selected port frontend 8080) || { show_service_diagnostics; exit 1; }
published=${published%%$'\n'*}
port=${published##*:}
if [[ ! "$port" =~ ^[0-9]{1,5}$ ]]; then
  fail 'Could not determine the published frontend port.'
  show_service_diagnostics
  exit 1
fi
if ! check_host_http / "$port" || ! check_host_http /api/v1/health "$port"; then
  fail "The host could not reach the frontend or API at http://localhost:$port."
  show_service_diagnostics
  exit 1
fi

url="http://localhost:$port"
step "CardioVision AI is ready at $url"
if [ "$browser" = 1 ]; then
  if [ "$(uname -s)" = Darwin ]; then
    open "$url" || printf 'Open %s in your browser.\n' "$url"
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$url" >/dev/null 2>&1 || printf 'Open %s in your browser.\n' "$url"
  elif command -v gio >/dev/null 2>&1; then
    gio open "$url" >/dev/null 2>&1 || printf 'Open %s in your browser.\n' "$url"
  else
    printf 'Open %s in your browser.\n' "$url"
  fi
fi
