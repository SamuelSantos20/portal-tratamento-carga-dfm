#!/usr/bin/env bash
# Build on Linux x86-64 using only pinned official tools and binary wheel dependencies.
set -euo pipefail
desktop="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
project="$(dirname "$desktop")"
mkdir -p "$desktop/.build"
work="$desktop/.build"
out="${1:-$(dirname "$project")/Portal-DFM-Windows-x64.zip}"
out="$(realpath -m "$out")"
[[ -f "$project/frontend/dist/index.html" ]] || { echo "Build frontend/dist first." >&2; exit 1; }

download() {
  local hash="$1" file="$2" url="$3"
  if ! printf '%s  %s\n' "$hash" "$file" | sha256sum -c --status; then
    curl -fLsS --max-time 150 --output "$file.part" "$url"
    printf '%s  %s\n' "$hash" "$file.part" | sha256sum -c
    mv "$file.part" "$file"
  fi
}
download 9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38 "$work/python313.zip" https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip
download 9e9b755d63b36acf30c12a9a3fc379243714c1c6d3dd72861da637f336ebb35b "$work/go.tar.gz" https://go.dev/dl/go1.25.5.linux-amd64.tar.gz
[[ -x "$work/go/bin/go" ]] || tar -xzf "$work/go.tar.gz" -C "$work"
mkdir -p "$work/gocache" "$work/wheels313"
iconv -f utf-16 -t utf-8 "$project/requirements.txt" | tr -d '\r' > "$work/deps.txt"
wheel_args=( --disable-pip-version-check --no-cache-dir --dest "$work/wheels313" --only-binary=:all: --platform win_amd64 --implementation cp --python-version 313 -r "$work/deps.txt" colorama==0.4.6 )
if ! python -m pip download "${wheel_args[@]}" --no-index --find-links "$work/wheels313" > "$work/wheels-local.log" 2>&1; then
  python -m pip download "${wheel_args[@]}" > "$work/wheels.log"
fi
stage="$(mktemp -d "$work/package.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
root="$stage/Portal DFM"
mkdir -p "$root/runtime/site-packages" "$root/app/frontend" "$root/app/backend"
unzip -q "$work/python313.zip" -d "$root/runtime"
cat > "$root/runtime/python313._pth" <<'PTH'
python313.zip
.
site-packages
../app
import site
PTH
for wheel in "$work"/wheels313/*.whl; do unzip -qo "$wheel" -d "$root/runtime/site-packages"; done
for src in "$project"/backend/*.py "$project"/backend/*.sql; do cp "$src" "$root/app/backend/"; done
cp -R "$project/frontend/dist" "$root/app/frontend/"
cp "$project/preview.py" "$root/app/"
cp "$project/validar_tratamentos.py" "$root/app/"
cp "$desktop/desktop_start.py" "$root/app/"
cp "$desktop/LEIA-ME.txt" "$root/"
cp "$work/go/LICENSE" "$root/runtime/GO-RUNTIME-LICENSE.txt"
GOOS=windows GOARCH=amd64 CGO_ENABLED=0 GOTOOLCHAIN=local GOENV=off GOCACHE="$work/gocache" \
  "$work/go/bin/go" build -trimpath -ldflags="-s -w" -o "$root/Portal DFM.exe" "$desktop/launch_windows.go"
file "$root/Portal DFM.exe" "$root/runtime/python.exe"
# Package from a staging tree; only immutable source, generated UI, and runtime files are copied.
tmpout="$out.partial.$$.zip"
(cd "$stage" && zip -qr "$tmpout" "Portal DFM")
unzip -tq "$tmpout"
mv -f -- "$tmpout" "$out"
sha256sum "$out"
