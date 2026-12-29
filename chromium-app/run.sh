#!/bin/sh
# Chromium lyssnar bara på localhost, så socat släpper in Home Assistant utifrån.
socat TCP-LISTEN:9222,fork,reuseaddr TCP:127.0.0.1:9223 &
exec su chromium -s /bin/sh -c 'exec chromium-browser --headless=new --no-sandbox \
  --disable-dev-shm-usage --disable-gpu --lang=sv-SE --user-data-dir=/tmp/profil \
  --remote-debugging-address=127.0.0.1 --remote-debugging-port=9223 about:blank'
