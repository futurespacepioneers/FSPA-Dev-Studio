#!/usr/bin/env bash
set -euo pipefail

# One-command publisher for both FSPA GitHub repositories:
# 1) https://github.com/futurespacepioneers/FSPA-Dev-Studio
# 2) https://github.com/futurespacepioneers/FSPA-Cubesat-Lessons (mirrors curriculum/)
#
# Usage:
#   bash scripts/publish_repos.sh
#   bash scripts/publish_repos.sh --release v0.1.0
#   bash scripts/publish_repos.sh --lessons-only
#   bash scripts/publish_repos.sh --app-only

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_REPO_URL="${APP_REPO_URL:-https://github.com/futurespacepioneers/FSPA-Dev-Studio.git}"
LESSONS_REPO_URL="${LESSONS_REPO_URL:-https://github.com/futurespacepioneers/FSPA-Cubesat-Lessons.git}"

PUSH_APP=1
PUSH_LESSONS=1
RELEASE_TAG=""

while [ $# -gt 0 ]; do
  case "$1" in
    --app-only) PUSH_LESSONS=0 ;;
    --lessons-only) PUSH_APP=0 ;;
    --release)
      shift
      RELEASE_TAG="${1:-}"
      if [ -z "$RELEASE_TAG" ]; then
        echo "Error: --release requires a tag such as v0.1.0"
        exit 1
      fi
      ;;
    *)
      echo "Unknown option: $1"
      exit 1
      ;;
  esac
  shift
done

cd "$ROOT_DIR"

if [ "$PUSH_APP" -eq 1 ]; then
  echo "==> Publishing Application IDE to $APP_REPO_URL"
  if ! git remote get-url origin >/dev/null 2>&1; then
    git remote add origin "$APP_REPO_URL"
  fi

  if [ -n "$(git status --porcelain)" ]; then
    git add -A
    git commit -m "Update FSPA Dev Studio"
  fi

  if git ls-remote --exit-code --heads origin main >/dev/null 2>&1; then
    git fetch origin main
    git merge origin/main --allow-unrelated-histories --no-edit || true
  fi

  git push -u origin main

  if [ -n "$RELEASE_TAG" ]; then
    echo "==> Tagging and pushing release $RELEASE_TAG"
    git tag -f "$RELEASE_TAG"
    git push -f origin "$RELEASE_TAG"
  fi
fi

if [ "$PUSH_LESSONS" -eq 1 ]; then
  echo "==> Syncing curriculum/ to $LESSONS_REPO_URL"
  SYNC_DIR="$(mktemp -d)"
  trap 'rm -rf "$SYNC_DIR"' EXIT

  if git ls-remote --exit-code --heads "$LESSONS_REPO_URL" main >/dev/null 2>&1; then
    git clone --branch main "$LESSONS_REPO_URL" "$SYNC_DIR/lessons"
  else
    git init -b main "$SYNC_DIR/lessons"
    git -C "$SYNC_DIR/lessons" remote add origin "$LESSONS_REPO_URL"
  fi

  rsync -a --delete --exclude='.git' "$ROOT_DIR/curriculum/" "$SYNC_DIR/lessons/"

  cd "$SYNC_DIR/lessons"
  if [ -n "$(git status --porcelain)" ]; then
    git add -A
    git commit -m "Sync CubeSat lesson plans from FSPA-Dev-Studio"
    git push -u origin main
    echo "Pushed updated lessons to $LESSONS_REPO_URL"
  else
    echo "FSPA-Cubesat-Lessons is already up to date."
  fi
fi
