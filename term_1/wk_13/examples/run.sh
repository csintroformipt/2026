#!/usr/bin/env bash
# Run inside the container or in a Linux environment with g++ and Python 3.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ $# -eq 0 ]]; then
    exec python3 verify.py
fi
approach=$1
shift
case "$approach" in
    templates|inheritance|function_pointer) ;;
    *) echo 'Approach must be templates, inheritance, or function_pointer' >&2; exit 1 ;;
esac
mkdir -p build
g++ -std=c++11 -O2 -Wall -Wextra -Wpedantic -Werror "$approach.cpp" -o "build/$approach"
exec "build/$approach" "$@"
