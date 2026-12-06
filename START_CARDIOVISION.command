#!/usr/bin/env bash
"$(dirname -- "${BASH_SOURCE[0]}")/scripts/start.sh" "$@"
status=$?
if [ "$status" -ne 0 ] && [ -t 0 ]; then
  read -r -p 'Press Return to close. ' _
fi
exit "$status"
