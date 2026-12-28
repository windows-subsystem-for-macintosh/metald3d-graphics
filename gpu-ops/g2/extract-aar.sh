#!/bin/bash
# Extract the .aar (AppleArchive) and import the component (MacBook)
echo "=== FILE TYPE ==="
file ~/metal-toolchain.aar
echo "=== MAGIC ==="
xxd -l 32 ~/metal-toolchain.aar 2>/dev/null | head -2
echo "=== TAR LISTING ATTEMPT ==="
tar -tf ~/metal-toolchain.aar 2>&1 | head -8
echo "=== EXTRACT ATTEMPT ==="
rm -rf ~/metal-component
mkdir -p ~/metal-component
tar -xf ~/metal-toolchain.aar -C ~/metal-component 2>&1 | head -5
echo "extract rc=$?"
find ~/metal-component -maxdepth 3 | head -15
echo "=== EXPORTMETADATA? ==="
find ~/metal-component -name "ExportMetadata.plist" 2>/dev/null | head -3
echo "=== IMPORT ATTEMPT ==="
X=$(find ~/metal-component -maxdepth 2 -name "ExportMetadata.plist" 2>/dev/null | head -1)
if [ -n "$X" ]; then
  D=$(dirname "$X")
  echo "importing from $D"
  xcodebuild -importComponent metaltoolchain -importPath "$D" 2>&1 | head -6
else
  echo "(no ExportMetadata.plist found; trying the extracted root)"
  xcodebuild -importComponent metaltoolchain -importPath ~/metal-component 2>&1 | head -6
fi
echo "=== VERIFY ==="
xcodebuild -showComponent MetalToolchain -json 2>&1 | head -5
xcrun -sdk macosx metal --version 2>&1 | head -2
echo "=== AAR2_DONE ==="