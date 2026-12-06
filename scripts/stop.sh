#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/check_environment.sh"
cd -- "$CARDIOVISION_ROOT"

case "${1:-}" in
  --help|-h) printf 'Usage: %s\n' "$0"; exit 0 ;;
  '') ;;
  *) fail "Unknown option: $1"; exit 2 ;;
esac

prepare_environment 0 || exit 1
if ! compose_base stop; then
  fail 'The containers could not be stopped. Check docker compose ps --all and docker info.'
  exit 1
fi
printf 'CardioVision containers stopped. Workspace data is saved.\n'
