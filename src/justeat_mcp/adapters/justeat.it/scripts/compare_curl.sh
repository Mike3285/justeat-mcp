#!/usr/bin/env bash
# Compare the SAME public URL with and without your own cookie header.
set -euo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/../../../../.."
URL="${1:-https://www.justeat.it/area/34125-trieste}"
COOKIE_FILE="${JE_COOKIE_FILE:-$(pwd)/.secrets/cookies.json}"
[[ "$URL" =~ ^https://www\.justeat\.it/ ]] || { echo 'Only www.justeat.it is allowed' >&2; exit 2; }
[[ -f "$COOKIE_FILE" ]] || { echo 'Missing JE_COOKIE_FILE (private JSON cookie map)' >&2; exit 2; }
mkdir -p .artifacts
RUN_DIR="$(mktemp -d .artifacts/compare-XXXXXXXX)"
chmod 700 "$RUN_DIR"
python src/justeat_mcp/adapters/justeat.it/scripts/make_cookiejar.py --input "$COOKIE_FILE" --output "$RUN_DIR/cookies.netscape"
for MODE in anonymous cookies; do
  args=()
  [[ "$MODE" == cookies ]] && args=(--cookie "$RUN_DIR/cookies.netscape")
  echo "Requesting: $MODE (results remain in $RUN_DIR)"
  curl --silent --show-error --compressed --location \
       --retry 0 --max-time 40 --max-redirs 3 \
       --user-agent 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36' \
       --header 'Accept: text/html,application/xhtml+xml' \
       --header 'Accept-Language: it-IT,it;q=0.9' \
       "${args[@]}" \
       --dump-header "$RUN_DIR/$MODE.headers" \
       --output "$RUN_DIR/$MODE.html" \
       --write-out "status=%{http_code} redirects=%{num_redirects} bytes=%{size_download}\n" \
       "$URL" || true
  # Please do not share raw HTML/headers: they may contain account information.
done
python scripts/compare_results.py "$RUN_DIR"
echo "Private diagnostic artifacts: $RUN_DIR (DO NOT SHARE RAW files)"
