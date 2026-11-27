#!/usr/bin/env bash
# Batfish installer for the ATD Programmability IDE environment.
#
# Batfish normally runs with `docker run batfish/allinone`, but the ATD IDE itself runs inside
# a container and has no Docker daemon. This script downloads the same container image
# directly through the registry API, extracts it, and runs allinone-bundle.jar with the host JVM.
# (Where Docker is available, use docker run as described in the alternative README procedure.)
set -euo pipefail

BF_HOME="${BF_HOME:-/home/coder/project/labfiles/batfish-service}"
IMAGE="${BF_IMAGE:-batfish/allinone}"
# Pin to the same version as CI (.github/workflows/pr-validate.yml). latest can change without notice (Java 21+ required since the 2026-08 builds).
TAG="${BF_TAG:-2026.08.27.3685}"

# Recent batfish/allinone jars are built for Java 21 or later (class file 65+, as of the 2026-08 builds).
# ATD (Debian 12) apt provides only OpenJDK 17, while the image's JRE requires glibc 2.38 and cannot run
# on the host. Download an Eclipse Temurin JRE with a lower glibc requirement into $BF_HOME/jre instead.
# (batfishctl.sh prefers $BF_HOME/jre/bin/java.)
JAVA_MAJOR="${BF_JAVA_MAJOR:-25}"
echo "== [1/4] Install Java ${JAVA_MAJOR} runtime (Temurin JRE → $BF_HOME/jre) =="
mkdir -p "$BF_HOME"
if "$BF_HOME/jre/bin/java" -version 2>&1 | grep -q "version \"${JAVA_MAJOR}\."; then
  echo "Already installed: $("$BF_HOME/jre/bin/java" -version 2>&1 | head -1)"
else
  rm -rf "$BF_HOME/jre" && mkdir -p "$BF_HOME/jre"
  curl -fsSL "https://api.adoptium.net/v3/binary/latest/${JAVA_MAJOR}/ga/linux/x64/jre/hotspot/normal/eclipse" \
    | tar -xz -C "$BF_HOME/jre" --strip-components=1
  "$BF_HOME/jre/bin/java" -version 2>&1 | head -1
fi

echo "== [2/4] Download Batfish container image ($IMAGE:$TAG) =="
mkdir -p "$BF_HOME"/{layers,rootfs,logs,data/containers}
cd "$BF_HOME"
TOKEN=$(curl -sS "https://auth.docker.io/token?service=registry.docker.io&scope=repository:${IMAGE}:pull" \
        | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
ACCEPT="application/vnd.docker.distribution.manifest.v2+json,application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.oci.image.index.v1+json"
curl -sS -H "Authorization: Bearer $TOKEN" -H "Accept: $ACCEPT" \
     "https://registry-1.docker.io/v2/${IMAGE}/manifests/${TAG}" > manifest.json
# For a multi-architecture image, fetch the linux/amd64 manifest from the returned index.
DIGEST=$(python3 -c "
import json
m = json.load(open('manifest.json'))
for e in m.get('manifests', []):
    p = e.get('platform', {})
    if p.get('os') == 'linux' and p.get('architecture') == 'amd64':
        print(e['digest']); break
")
if [ -n "$DIGEST" ]; then
  curl -sS -H "Authorization: Bearer $TOKEN" -H "Accept: $ACCEPT" \
       "https://registry-1.docker.io/v2/${IMAGE}/manifests/${DIGEST}" > manifest.json
fi

echo "== [3/4] Extract image layers =="
for d in $(python3 -c "import json;[print(l['digest']) for l in json.load(open('manifest.json'))['layers']]"); do
  f="layers/${d#sha256:}.tar.gz"
  [ -s "$f" ] || curl -sSL -H "Authorization: Bearer $TOKEN" \
      "https://registry-1.docker.io/v2/${IMAGE}/blobs/$d" -o "$f"
  tar -xzf "$f" -C rootfs 2>/dev/null || true
done
test -s rootfs/allinone-bundle.jar

echo "== [4/4] Install pybatfish (wheel matching the service version) =="
WHL=$(ls rootfs/pybatfish-*.whl 2>/dev/null | head -1)
if [ -n "$WHL" ]; then
  python3 -m pip install --quiet --upgrade "$WHL"
else
  python3 -m pip install --quiet --upgrade pybatfish
fi
python3 -c "import pybatfish; print('pybatfish', pybatfish.__version__)"

cat <<MSG

Installation complete. Next steps:
  ./batfish/batfishctl.sh start     # Start the Batfish service
  ./batfish/batfishctl.sh status    # Check status
  make preflight                    # Run pre-deployment validation
MSG
