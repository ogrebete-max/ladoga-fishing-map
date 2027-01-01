#!/usr/bin/env bash
# Publish site/ on our own server (the VPS of «СПб Топливо», Moscow) at https://<IP>/ladoga/ .
# Run from the repository in Git Bash after committing and pushing:
#
#   scripts/deploy_vps.sh [IP]        (default 195.133.61.136)
#
# Nothing heavy travels from this PC: the server keeps a shallow, sparse clone of the repository with only
# site/ in /var/www/ladoga/src and takes the changed files of the pushed commit from GitHub. The new release is built
# next to the current one with rsync --link-dest (hard links, no second copy), then `current` is switched in one step,
# so a visitor never sees a half-built site. The last three releases stay for a rollback:
#   ssh root@IP 'ls -1dt /var/www/ladoga/releases/*'  and  ln -sfn releases/<one> /var/www/ladoga/current
# Caddy serves /var/www/ladoga/current under /ladoga/ (server/Caddyfile in the spb-fuel-intelligence repo).
# data/live.json of every release is a link to /var/www/ladoga/live/live.json, written every hour by the collector
# scripts/live/fetch_live.py (systemd ladoga-live.timer, installed and kept up to date by this script).
# If the repository becomes private, give the server a read-only deploy key and set LADOGA_REPO to the
# git@github.com:… address. LADOGA_SSH_KEY overrides the key (~/.ssh/spbfi_club_ed25519, the club server's own).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IP="${1:-195.133.61.136}"
KEY="${LADOGA_SSH_KEY:-$HOME/.ssh/spbfi_club_ed25519}"
REPO="${LADOGA_REPO:-https://github.com/ogrebete-max/ladoga-fishing-map.git}"
BRANCH=main
# The known_hosts path is given outright: ssh in Git Bash garbles a Cyrillic home folder by itself.
SSH=(ssh -i "$KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$HOME/.ssh/known_hosts")
STAMP="$(date -u +%Y%m%d-%H%M%S)"
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

# What goes live is exactly what is committed and pushed.
[[ -z "$(git -C "$ROOT" status --porcelain -- site)" ]] || die "site/ has uncommitted changes: commit and push first"
git -C "$ROOT" fetch --quiet origin "$BRANCH"
[[ "$(git -C "$ROOT" rev-parse HEAD)" == "$(git -C "$ROOT" rev-parse "origin/$BRANCH")" ]] || die "push first: HEAD is not origin/$BRANCH"
# «Ау» (/les/) and «СПб Топливо» share this address and its browser storage: a worker that deletes or reads another
# program's caches is never published (CLAUDE.md).
python "$ROOT/scripts/qa/storage_isolation.py" || die "the storage check failed: not publishing"
# The program is served from the copy in the phone: changed files under an old VERSION would reach nobody.
python "$ROOT/scripts/qa/release_version.py" "https://$IP/ladoga/" || die "raise VERSION in site/sw.js first: not publishing"
echo "publishing $(git -C "$ROOT" rev-parse --short HEAD) as release $STAMP"

"${SSH[@]}" "root@$IP" "bash -s -- $STAMP $REPO $BRANCH" <<'REMOTE'
set -euo pipefail
STAMP="$1" REPO="$2" BRANCH="$3"
BASE=/var/www/ladoga SRC=/var/www/ladoga/src
install -d -m 755 "$BASE" "$BASE/releases"
# The work log receiver also takes the logs of other programs («СПб Топливо», «Голосовой блокнот»): it is restarted
# only when its own code or unit has changed, not on every release of the map.
receiver() { { cat "$SRC/scripts/logs/ladoga_logs.py" "$SRC/scripts/logs/ladoga-logs.service" 2>/dev/null || true; } | sha256sum; }
receiver_before="$(receiver)"
# >>> the working copy (scripts/qa/deploy_copy_test.sh runs these very lines on a small model)
# The disk is small and shared (9.8 GB for all the programs; the owner, 01.01.2027). The clone keeps neither the history
# nor a second copy of the maps (they took 390 + 410 MB): every release takes a fresh .git without file contents, git
# finds the unchanged files in src/site by their sums and asks GitHub for the changed ones only, and src/site shares
# its files with the releases (hard links; git and rsync replace a file, they never write into it).
# src/scripts is not moved: the log receiver of «Голосовой блокнот» and «СПб Топливо» and the collectors run from there.
low=(nice -n 19); command -v ionice >/dev/null && low+=(ionice -c 3)
rm -rf "$BASE/git.new"
git clone --quiet --depth 1 --filter=blob:none --no-checkout --branch "$BRANCH" "$REPO" "$BASE/git.new"
install -d -m 755 "$SRC"
if [[ -e "$BASE/current/index.html" && -e "$SRC/site/index.html" && ! "$SRC/site/index.html" -ef "$BASE/current/index.html" ]]; then
  rm -rf "$BASE/site.linked"
  "${low[@]}" rsync -a --link-dest="$(readlink -f "$BASE/current")" "$SRC/site/" "$BASE/site.linked/"
  mv "$SRC/site" "$BASE/site.was"; mv "$BASE/site.linked" "$SRC/site"; rm -rf "$BASE/site.was"
fi
rm -rf "$SRC/.git"
mv "$BASE/git.new/.git" "$SRC/.git"; rm -rf "$BASE/git.new"
# site/ is the site; scripts/live/ the collectors of data/live.json (hourly: lake level, water temperature, МЧС) and
# data/reports.json (daily timer: forum and Telegram reports, incidents, official news); scripts/logs/ the receiver
# of the phones' work log.
git -C "$SRC" sparse-checkout set site scripts/live scripts/logs
"${low[@]}" git -C "$SRC" reset --quiet --mixed
"${low[@]}" git -C "$SRC" reset --quiet --hard
git -C "$SRC" clean -fdxq -- site
# In site/ nothing but the commit; in the scripts every file of the commit as it is there. A stranger's file beside them
# (a copy of the log receiver put aside in the work on «СПб Топливо») stopped the release of 01.01.2027: it is left alone.
differs="$(git -C "$SRC" status --porcelain -- site; git -C "$SRC" status --porcelain --untracked-files=no -- scripts/live scripts/logs)"
[[ -z "$differs" ]] || { echo "the working copy differs from the commit: not publishing"; echo "$differs" | head; exit 1; }
echo "server has $(git -C "$SRC" rev-parse --short HEAD)"
link=(--link-dest="$SRC/site")
[[ -e "$BASE/current" ]] && link+=(--link-dest="$(readlink -f "$BASE/current")")
# <<< the working copy
rsync -a --delete "${link[@]}" --exclude index.template.html --exclude styles.old.css --chmod=D755,F644 "$SRC/site/" "$BASE/releases/$STAMP/"
# The live data lives outside the releases (the collector rewrites it every hour): each release points at it.
install -d -m 755 "$BASE/live"
ln -sfn "$BASE/live/live.json" "$BASE/releases/$STAMP/data/live.json"
# reports.json only grows (fresh reports are added, never replaced): it lives outside the releases too.
[[ -s "$BASE/live/reports.json" ]] || cp "$SRC/site/data/reports.json" "$BASE/live/reports.json"
ln -sfn "$BASE/live/reports.json" "$BASE/releases/$STAMP/data/reports.json"
ln -sfn "releases/$STAMP" "$BASE/current.new"
mv -T "$BASE/current.new" "$BASE/current"
# Keep three releases, newest by name (the name is the time). Not by folder time: rsync gives a release the time of
# src/site, so releases with no change in site/ tie, and the one just switched on could be the one removed.
ls -1d "$BASE"/releases/* | sort -r | tail -n +4 | { grep -vxF "$(readlink -f "$BASE/current")" || true; } | xargs -r rm -rf
# The collector: an unprivileged user, the systemd unit and timer from scripts/live (refreshed when they change).
if [[ -f "$SRC/scripts/live/fetch_live.py" ]]; then
  id ladoga-live >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin ladoga-live
  chown ladoga-live:ladoga-live "$BASE/live"
  changed=0
  for unit in ladoga-live.service ladoga-live.timer; do
    if ! cmp -s "$SRC/scripts/live/$unit" "/etc/systemd/system/$unit"; then install -m 644 "$SRC/scripts/live/$unit" /etc/systemd/system/; changed=1; fi
  done
  if [[ $changed == 1 ]]; then systemctl daemon-reload; fi
  systemctl enable --now --quiet ladoga-live.timer
  # At once, not at the next full hour: a mended collector (the lake level, 26.12.2026) must not leave the old figure.
  systemctl start --no-block ladoga-live.service && echo "collector: run started"
  echo "collector: $(systemctl is-active ladoga-live.timer) timer, next $(systemctl show ladoga-live.timer -p NextElapseUSecRealtime --value)"
fi
# The reports collector (daily timer; it decides itself when the forums are due: every 3 days in season, 5 otherwise).
if [[ -f "$SRC/scripts/live/fetch_reports.py" && -f "$SRC/scripts/live/ladoga-reports.timer" ]]; then
  chown ladoga-live:ladoga-live "$BASE/live/reports.json" 2>/dev/null || true
  changed=0
  for unit in ladoga-reports.service ladoga-reports.timer; do
    if ! cmp -s "$SRC/scripts/live/$unit" "/etc/systemd/system/$unit"; then install -m 644 "$SRC/scripts/live/$unit" /etc/systemd/system/; changed=1; fi
  done
  if [[ $changed == 1 ]]; then systemctl daemon-reload; fi
  systemctl enable --now --quiet ladoga-reports.timer
  if [[ ! -s "$BASE/live/reports_state.json" ]]; then systemctl start --no-block ladoga-reports.service; echo "reports: first run started"; fi
  echo "reports: $(systemctl is-active ladoga-reports.timer) timer, next $(systemctl show ladoga-reports.timer -p NextElapseUSecRealtime --value)"
fi
# The work log receiver: listens on 127.0.0.1:8791 only; the phones reach it once Caddy has the /ladoga/api/ route
# (scripts/logs/enable_caddy_route.sh — a separate step, the web server is shared with «СПб Топливо»).
if [[ -f "$SRC/scripts/logs/ladoga-logs.service" ]]; then
  if ! cmp -s "$SRC/scripts/logs/ladoga-logs.service" /etc/systemd/system/ladoga-logs.service; then
    install -m 644 "$SRC/scripts/logs/ladoga-logs.service" /etc/systemd/system/; systemctl daemon-reload
  fi
  systemctl enable --quiet ladoga-logs.service
  if [[ "$(receiver)" != "$receiver_before" ]] || ! systemctl is-active --quiet ladoga-logs.service; then
    # The new code first proves itself on another port: a broken one would stop the logs of «Голосовой блокнот» and
    # «СПб Топливо» too. While it does not answer, the old one goes on working.
    probe="$(mktemp -d)"; chown ladoga-live "$probe"
    runuser -u ladoga-live -- env PYTHONDONTWRITEBYTECODE=1 timeout 20 python3 "$SRC/scripts/logs/ladoga_logs.py" --dir "$probe" --port 18791 >/dev/null 2>&1 &
    good=""
    for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 1; [[ "$(curl -s -m 2 http://127.0.0.1:18791/applog/health || true)" == ok ]] && { good=1; break; }; done
    wait || true
    rm -rf "$probe"
    [[ -n "$good" ]] || { echo "log receiver: THE NEW CODE DOES NOT START — not restarted, the old one goes on"; exit 1; }
    systemctl restart ladoga-logs.service
    for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 1; [[ "$(curl -s -m 2 http://127.0.0.1:8791/applog/health || true)" == ok ]] && break; done
    [[ "$(curl -s -m 2 http://127.0.0.1:8791/applog/health || true)" == ok ]] || { echo "log receiver: NO ANSWER after the restart"; exit 1; }
    echo "log receiver: restarted (new code), $(systemctl is-active ladoga-logs.service)"
  else
    echo "log receiver: unchanged, not restarted"
  fi
fi
echo "now serving $(readlink "$BASE/current"): $(find "$BASE/current/" -type f | wc -l) files, $(du -sh "$BASE/current/" | cut -f1); the whole of $BASE: $(du -sh "$BASE" | cut -f1)"
REMOTE

code="$(curl -s -o /dev/null -w '%{http_code}' "https://$IP/ladoga/" || true)"
echo "https://$IP/ladoga/ answers $code"
