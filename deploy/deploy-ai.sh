#!/usr/bin/env bash
set -euo pipefail

readonly root=/opt/palgam
readonly compose_file="$root/ai/ai-compose.yaml"
readonly env_file="$root/env/ai.env"
readonly tag="${AI_IMAGE_TAG:-}"

if [[ ! "$tag" =~ ^sha-[0-9a-f]{40}$ ]]; then
  echo 'AI_IMAGE_TAG must be a full commit SHA tag' >&2
  exit 1
fi
for required in "$compose_file" "$env_file"; do
  if [[ ! -f "$required" ]]; then
    echo "Missing AI deployment configuration: $required" >&2
    exit 1
  fi
done
if [[ ! -d "$root/ai/adapter" ]]; then
  echo 'Missing approved adapter directory; create it before deployment' >&2
  exit 1
fi
readonly raw_volume=/srv/palgam-data/raw
readonly data_volume="${raw_volume%/raw}"
if ! mountpoint -q "$data_volume"; then
  echo "AI data volume is not mounted: $data_volume" >&2
  exit 1
fi
if [[ ! -d "$raw_volume/ai" ]]; then
  echo "Missing AI raw data directory: $raw_volume/ai (provision it for worker UID 10001)" >&2
  exit 1
fi

# The env file is managed by the server operator, never supplied by CI.
set -a
# shellcheck disable=SC1090
. "$env_file"
set +a
: "${AI_IMAGE:?AI_IMAGE is required in ai.env}"
: "${GHCR_USERNAME:?GHCR_USERNAME is required in ai.env}"
: "${GHCR_TOKEN:?GHCR_TOKEN is required in ai.env}"
export AI_IMAGE_TAG="$tag"

printf '%s' "$GHCR_TOKEN" | docker login ghcr.io --username "$GHCR_USERNAME" --password-stdin >/dev/null
compose=(docker compose -p palgam-ai --env-file "$env_file" -f "$compose_file")
"${compose[@]}" config --quiet
"${compose[@]}" --profile manual pull worker
"${compose[@]}" --profile manual run --rm --no-deps worker --help >/dev/null
printf '%s\n' "$tag" > "$root/ai/deployed-tag.tmp"
mv "$root/ai/deployed-tag.tmp" "$root/ai/deployed-tag"
echo "AI image smoke passed: $tag"
