#!/usr/bin/env bash
# Serve the SPA sample and open http://localhost:{{PORT}}
set -e
cd "$(dirname "$0")"
echo "Serving on {{CALLBACK}}  — open it in your browser, then click 'Log in'."
python3 -m http.server {{PORT}}
