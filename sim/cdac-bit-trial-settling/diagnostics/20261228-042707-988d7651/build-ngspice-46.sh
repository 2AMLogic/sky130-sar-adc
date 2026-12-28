#!/bin/sh
# Throwaway ngspice-46 for issue #1361's same-host A/B. Built from the
# upstream release tag inside a throwaway ubuntu:24.04 container and
# installed under /tmp; nothing on the host is installed, upgraded or
# changed (CLAUDE.md host rules). Source: GitHub archive of tag ngspice-46
# = commit ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6, NEWS "Ngspice-46,
# March 29th, 2026". Default ./configure (KLU is on by default in 46), so
# the solver menu matches the host's and the fleet's banners.
set -eu
BASE=/tmp/loom-1361-ngspice46
SRC=$BASE/ngspice-ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6
mkdir -p "$BASE" "$SRC"
[ -f "$SRC/configure.ac" ] || {
    curl -sL -A "Mozilla/5.0" -o "$BASE/ngspice-46-git-ebdaf58e.tar.gz" \
        "https://github.com/ngspice/ngspice/archive/ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6.tar.gz"
    tar xzf "$BASE/ngspice-46-git-ebdaf58e.tar.gz" -C "$BASE"
}
docker run --rm -v "$BASE:/work" -w "/work/ngspice-ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6" \
    ubuntu:24.04 bash -c '
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    build-essential autoconf automake libtool bison flex libreadline-dev libncurses-dev \
    > /work/apt.log 2>&1
./autogen.sh > /work/autogen.log 2>&1
mkdir -p /work/build && cd /work/build
../ngspice-ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6/configure --prefix=/work/install \
    CFLAGS="-m64 -O2" LDFLAGS="-m64" > /work/configure.log 2>&1
make -j2 > /work/make.log 2>&1
make install > /work/install.log 2>&1
echo BUILD_OK
'
"$BASE/install/bin/ngspice" --version 2>&1 | head -12
