#!/bin/bash
# Try the lowercase component name, show its state, test Apple CDN reachability
echo "=== SHOW COMPONENT (json) ==="
xcodebuild -showComponent MetalToolchain -json 2>&1 | head -20
echo "=== LOWERCASE DOWNLOAD ATTEMPT ==="
rm -f ~/metal-dl2.log
xcodebuild -downloadComponent metaltoolchain > ~/metal-dl2.log 2>&1 &
sleep 20
head -8 ~/metal-dl2.log 2>/dev/null
echo "=== APPLE CDN REACHABILITY ==="
curl -s -o /dev/null -w "apple.com %{http_code} %{time_total}s\n" --max-time 12 https://www.apple.com/ 2>&1
curl -s -o /dev/null -w "devstreaming-cdn %{http_code} %{time_total}s\n" --max-time 12 https://devstreaming-cdn.apple.com/ 2>&1
curl -s -o /dev/null -w "swcdn %{http_code} %{time_total}s\n" --max-time 12 https://swcdn.apple.com/ 2>&1
echo "=== EXPORTPATH VARIANT ==="
rm -rf /tmp/metal-export
xcodebuild -downloadComponent metaltoolchain -exportPath /tmp/metal-export 2>&1 | head -6
echo "=== BATCH3_DONE ==="