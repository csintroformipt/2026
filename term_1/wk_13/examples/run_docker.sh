#!/usr/bin/env bash
# Build locally; keep build messages off stdout so CSV redirection stays valid.
set -euo pipefail
example_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
image_name=csintro-ode-polymorphism:cpp11
docker --host unix:///var/run/docker.sock build --tag "$image_name" "$example_dir" >&2
docker --host unix:///var/run/docker.sock run --rm --network none \
    --user "$(id -u):$(id -g)" \
    --mount "type=bind,source=$example_dir,target=/work" \
    "$image_name" bash run.sh "$@"
