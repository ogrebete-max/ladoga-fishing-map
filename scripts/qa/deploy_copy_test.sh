#!/usr/bin/env bash
# The part of deploy_vps.sh that keeps the working copy of the server small, run on a tiny model: a repository of
# forty files in a temporary folder, the state of the server as it was on 01.01.2027, then two releases. Proved: the
# copy is the commit to the byte, an older release does not change, src/scripts (the log receiver of other programs
# runs from there) is not touched, no second copy is left.
#   bash scripts/qa/deploy_copy_test.sh [root@IP]     there (the real git and rsync; nothing but one folder in /tmp) or here
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLOCK="$(tr -d '\r' < "$HERE/../deploy_vps.sh" | sed -n '/^# >>> the working copy/,/^# <<< the working copy/p')"
[[ "$(wc -l <<<"$BLOCK")" -gt 20 ]] || { echo "WRONG the lines are not found in deploy_vps.sh"; exit 1; }
RUN=(bash -s)
[[ -n "${1:-}" ]] && RUN=(ssh -i "${LADOGA_SSH_KEY:-$HOME/.ssh/spbfi_club_ed25519}" -o IdentitiesOnly=yes -o UserKnownHostsFile="$HOME/.ssh/known_hosts" -o ConnectTimeout=15 "$1" bash -s)
{ echo 'BLOCK=$(cat <<"BLOCK_END"'; echo "$BLOCK"; echo 'BLOCK_END'; echo ')'; cat <<'TEST'
set -euo pipefail
T="$(mktemp -d /tmp/ladoga-copy-test.XXXXXX)"; trap 'rm -rf "$T"' EXIT; cd "$T"
bad=0; check() { if eval "$2"; then echo "ok    $1"; else echo "WRONG $1"; bad=1; fi; }
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
git init -q -b main repo; git -C repo config uploadpack.allowFilter true; git -C repo config uploadpack.allowAnySHA1InWant true
mkdir -p repo/site/tiles repo/site/data repo/scripts/live repo/scripts/logs repo/research
for i in $(seq 40); do head -c 20000 /dev/urandom > repo/site/tiles/$i.bin; done
echo one > repo/site/index.html; echo '{}' > repo/site/data/live.json; echo '{}' > repo/site/data/reports.json; echo gone > repo/site/old.txt
echo receiver > repo/scripts/logs/r.py; echo live > repo/scripts/live/l.py; head -c 50000 /dev/urandom > repo/research/big.bin
git -C repo add -A; git -C repo commit -qm 1
BASE="$T/www" SRC="$T/www/src" REPO="file://$T/repo" BRANCH=main; mkdir -p "$BASE/releases" "$BASE/live"; echo '{"l":1}' > "$BASE/live/live.json"; echo '{"r":1}' > "$BASE/live/reports.json"
release() { rsync -a --delete "${link[@]}" --chmod=D755,F644 "$SRC/site/" "$BASE/releases/$1/"; ln -sfn "$BASE/live/live.json" "$BASE/releases/$1/data/live.json"; ln -sfn "$BASE/live/reports.json" "$BASE/releases/$1/data/reports.json"; ln -sfn "releases/$1" "$BASE/current.new"; mv -T "$BASE/current.new" "$BASE/current"; }
# the server of 01.01.2027: its own copy beside the release
git clone --quiet --depth 1 --filter=blob:none --sparse --branch main "$REPO" "$SRC"; git -C "$SRC" sparse-checkout set site scripts/live scripts/logs; link=(); release r1
echo a stranger > "$SRC/scripts/logs/r.py.before"   # put there by the work on another program: neither a reason to stop nor ours to remove
before="$(du -sk "$BASE" | cut -f1)"; sum() { (cd "$BASE/releases/$1" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum); }
s1="$(sum r1)"; ino="$(stat -c '%i %Y' "$SRC/scripts/logs/r.py" "$SRC/scripts/live/l.py" "$SRC/scripts/logs")"
sleep 1; echo two > repo/site/index.html; head -c 20000 /dev/urandom > repo/site/tiles/3.bin; echo new > repo/site/new.txt; git -C repo rm -q site/old.txt; git -C repo add -A; git -C repo commit -qm 2
eval "$BLOCK"; release r2; s2="$(sum r2)"
same() { rm -rf "$T/plain"; git clone -q "$T/repo" "$T/plain"; diff -r "$T/plain/site" "$SRC/site" && diff -r -x live.json -x reports.json "$T/plain/site" "$BASE/releases/$1"; }
check "the copy and the release are the commit to the byte" 'same r2'
check "the older release has not changed" '[[ "$(sum r1)" == "$s1" ]]'
check "scripts: the same files, not touched" '[[ "$(stat -c "%i %Y" "$SRC/scripts/logs/r.py" "$SRC/scripts/live/l.py" "$SRC/scripts/logs")" == "$ino" ]]'
check "the live data is still a link outside, and a file in the copy" '[[ -L "$BASE/releases/r2/data/live.json" && ! -L "$SRC/site/data/live.json" && "$(cat "$BASE/live/live.json")" == "{\"l\":1}" ]]'
check "a stranger's file beside the scripts is left alone" '[[ "$(cat "$SRC/scripts/logs/r.py.before")" == "a stranger" ]]'
check "what is not for the server is not there" '[[ ! -e "$SRC/research" && ! -e "$BASE/git.new" && ! -e "$BASE/site.was" && ! -e "$BASE/site.linked" ]]'
blobs="$(git -C "$SRC" cat-file --batch-all-objects --batch-check='%(objecttype)' | grep -c blob || true)"; check "only the changed files were fetched: $blobs of 46" '(( blobs <= 8 ))'
after="$(du -sk "$BASE" | cut -f1)"; check "no second copy: $before KB before, $after KB after with one release more" '(( after < before * 7 / 10 ))'
sleep 1; echo three > repo/site/index.html; git -C repo add -A; git -C repo commit -qm 3; i="$(stat -c %i "$SRC/site/tiles/5.bin")"
eval "$BLOCK"; release r3
check "the next release: the commit to the byte" 'same r3'
check "…the older ones have not changed" '[[ "$(sum r1)" == "$s1" && "$(sum r2)" == "$s2" ]]'
check "…one file in the copy and in the releases" '[[ "$SRC/site/tiles/5.bin" -ef "$BASE/current/tiles/5.bin" && "$(stat -c %i "$SRC/site/tiles/5.bin")" == "$i" && "$SRC/site/index.html" -ef "$BASE/current/index.html" ]]'
# GitHub does not answer: the release stops before anything is changed
s3="$(sum r3)"; set +e; ( set -e; REPO="file://$T/nowhere"; eval "$BLOCK" ) >/dev/null 2>&1; rc=$?; set -e
check "a dead GitHub: stopped, code $rc" '(( rc != 0 ))'
check "…and the live release is whole" '[[ "$(sum r3)" == "$s3" ]] && same r3'
(( bad )) && echo BAD || echo "ALL RIGHT"; exit $bad
TEST
} | "${RUN[@]}"
