#!/usr/bin/env bash

CARDIOVISION_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"

fail() { printf 'CardioVision: %s\n' "$*" >&2; }

compose_base() {
  docker compose --project-directory "$CARDIOVISION_ROOT" -f "$CARDIOVISION_ROOT/docker-compose.yml" "$@"
}

compose_selected() {
  if [ "${CARDIOVISION_USE_RESEARCH:-0}" = 1 ]; then
    docker compose --project-directory "$CARDIOVISION_ROOT" -f "$CARDIOVISION_ROOT/docker-compose.yml" \
      -f "$CARDIOVISION_ROOT/docker-compose.research.yml" "$@"
  else
    compose_base "$@"
  fi
}

check_local_engine() {
  local context endpoint
  if [ -n "${DOCKER_HOST:-}" ] && [ -z "${DOCKER_CONTEXT:-}" ]; then
    endpoint=$DOCKER_HOST
  else
    context=$(docker context show) || return 1
    endpoint=$(docker context inspect "$context" --format '{{.Endpoints.docker.Host}}') || return 1
  fi
  case "$endpoint" in
    unix://*|npipe://*) return 0 ;;
    *) fail 'Select a local Docker context before starting. Run docker context ls and choose your local Engine or Desktop context.'; return 1 ;;
  esac
}

prepare_environment() {
  local start_desktop=${1:-0} desktop='' platform timeout deadline candidate
  platform=$(uname -s)
  if [ "$platform" = Darwin ]; then
    for candidate in /Applications/Docker.app "$HOME/Applications/Docker.app"; do
      if [ -d "$candidate" ]; then desktop=$candidate; break; fi
    done
    if ! command -v docker >/dev/null 2>&1 && [ -n "$desktop" ]; then
      PATH="$desktop/Contents/Resources/bin:$PATH"
      export PATH
    fi
  fi
  if ! command -v docker >/dev/null 2>&1; then
    fail 'Docker was not found. Install Docker Desktop or Docker Engine with the Compose v2 plugin, then run this launcher again.'
    return 1
  fi
  if ! docker compose version; then
    fail 'The Docker Compose v2 plugin is required. Update Docker Desktop or install the Docker Compose plugin.'
    return 1
  fi
  check_local_engine || return 1

  if docker info >/dev/null 2>&1; then return 0; fi
  if [ "$start_desktop" != 1 ]; then
    fail 'Docker Engine is unavailable. Start Docker Desktop or your local Engine and check docker info.'
    return 1
  fi
  if [ "$platform" = Darwin ] && [ -n "$desktop" ]; then
    timeout=${CARDIOVISION_ENGINE_TIMEOUT_SECONDS:-180}
    if [[ ! "$timeout" =~ ^[1-9][0-9]{0,3}$ ]]; then
      fail 'CARDIOVISION_ENGINE_TIMEOUT_SECONDS must be a positive integer up to 9999.'
      return 1
    fi
    printf 'Opening Docker Desktop and waiting for Docker Engine…\n'
    open -a "$desktop" || return 1
    deadline=$((SECONDS + timeout))
    until docker info >/dev/null 2>&1; do
      if [ "$SECONDS" -ge "$deadline" ]; then
        docker info >&2 || true
        fail "Docker Engine did not become ready within $timeout seconds. Finish Docker Desktop setup, then run docker info."
        return 1
      fi
      sleep 2
    done
    check_local_engine || return 1
  else
    docker info >&2 || true
    if [ "$platform" = Linux ]; then
      fail 'Docker Engine is unavailable. Start your local Engine (for example, sudo systemctl start docker), then run docker info.'
    else
      fail 'Docker Engine is unavailable. Open Docker Desktop (or start your local Engine), then run docker info.'
    fi
    return 1
  fi
}

compose_value() {
  awk -v key="$1" 'index($0, key "=") == 1 { print substr($0, length(key) + 2) }' <<< "$CARDIOVISION_COMPOSE_ENVIRONMENT"
}

configure_services() {
  local research=${1:-0} dataset processed requested uid gid platform
  CARDIOVISION_USE_RESEARCH=0
  CARDIOVISION_COMPOSE_ENVIRONMENT=$(compose_base config --environment) || return 1
  platform=$(uname -s)
  if [ "$platform" = Darwin ] || [ "$platform" = Linux ]; then
    uid=$(compose_value CARDIOVISION_UID)
    gid=$(compose_value CARDIOVISION_GID)
    export CARDIOVISION_UID="${uid:-$(id -u)}"
    export CARDIOVISION_GID="${gid:-$(id -g)}"
  fi
  requested=$(compose_value CARDIOVISION_RESEARCH)
  case "$requested" in
    1|true|TRUE) research=1 ;;
    0|false|FALSE|'') ;;
    *) fail 'CARDIOVISION_RESEARCH must be 1, 0, true, or false.'; return 1 ;;
  esac
  if [ "$research" = 1 ]; then
    dataset=$(compose_value CARDIOVISION_DATASET_HOST)
    dataset=${dataset:-data/raw/china_fundus_cimt/Fundus_CIMT_2903 Dataset}
    case "$dataset" in /*) ;; *) dataset="$CARDIOVISION_ROOT/$dataset" ;; esac
    if [ -d "$dataset" ]; then
      processed=$(compose_value CARDIOVISION_PROCESSED_HOST)
      processed=${processed:-data/processed}
      case "$processed" in /*) ;; *) processed="$CARDIOVISION_ROOT/$processed" ;; esac
      mkdir -p -- "$processed" || return 1
      CARDIOVISION_USE_RESEARCH=1
    else
      printf 'Dataset folder is unavailable at %s. Starting with available application features.\n' "$dataset" >&2
    fi
  fi
  unset CARDIOVISION_COMPOSE_ENVIRONMENT
  compose_selected config --quiet
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  prepare_environment 0 && configure_services 0 && printf 'Docker Engine and CardioVision Compose configuration are ready.\n'
fi
