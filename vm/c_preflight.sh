#!/bin/bash
# Session preflight on VM-O (freeze decision D7). Usage: c_preflight.sh SERIES SESSION
#   SERIES C (confirmatory, sessions 1-5 of 5 blocks = 40 IDs each) or D (dry run, session 1 = D-001..D-008).
# Read-only. Prints statuses only (no secrets, no evidence content), then PENDING <ids> for the session's IDs not yet
# attempted, and PREFLIGHT_SESSION_OK; exit 1 with PREFLIGHT_SESSION_FAIL <reasons> otherwise. Outcomes are never read.
set -uo pipefail
SER=$1; SES=$2; S=/srv/f0; FAIL=()
source ~/f0.env
case "$SER" in
  C) SCHED_SHA=c97d102c47fae9bda186bdcdbf39c2613894347c40459bf6df63d4938aed687c; PER=40; MAXS=5
     (cd $S/kit/docs/frozen/CONFIRMATORY 2>/dev/null && sha256sum -c --quiet ../../FREEZE_CONFIRMATORY.sha256 \
        && cd $S/kit && sha256sum -c --quiet docs/FREEZE_CONFIRMATORY.sha256) \
       && echo "freeze FREEZE_CONFIRMATORY ok $(sha256sum < $S/kit/docs/FREEZE_CONFIRMATORY.sha256 | cut -c1-16)" \
       || FAIL+=("freeze") ;;
  D) SCHED_SHA=569286a0ca8bb790631cdeea96d434adb43f82c003ec0b1a208f020770364db5; PER=8; MAXS=1
     (cd $S/kit && sha256sum -c --quiet SHA256SUMS.txt) && echo "freeze kit ok $(sha256sum < $S/kit/SHA256SUMS.txt | cut -c1-16)" \
       || FAIL+=("kit") ;;
  *) echo "PREFLIGHT_SESSION_FAIL series"; exit 1 ;;
esac
[ "$SES" -ge 1 ] 2>/dev/null && [ "$SES" -le "$MAXS" ] || { echo "PREFLIGHT_SESSION_FAIL session"; exit 1; }
SCH=$S/exports/$SER-schedule/schedule.json
[ "$(sha256sum < "$SCH" 2>/dev/null | cut -c1-64)" = "$SCHED_SHA" ] && echo "schedule ok" || FAIL+=("schedule")
systemctl is-active --quiet f0-relay && echo "relay active" || FAIL+=("relay")
chronyc waitsync 30 0.01 0 2 >/dev/null 2>&1 && echo "clock synced $(chronyc -n tracking | awk '/^System time/{print $4, $5, $6}')" \
  || FAIL+=("clock")
ssh -n -o BatchMode=yes -o ConnectTimeout=5 "${F0_VMR:-f0admin@10.77.0.20}" true 2>/dev/null && echo "vm-r reachable" \
  || FAIL+=("vm_r")
# GitHub token: expiry header only (the token itself is never printed); must outlast the session by 24 h
EXP=$(gh api -i "repos/$F0_REPO" 2>/dev/null | tr -d '\r' | awk -F': ' 'tolower($1)=="github-authentication-token-expiration"{print $2}')
if [ -n "$EXP" ]; then
  LEFT=$(( ($(date -d "$EXP" +%s) - $(date +%s)) / 3600 ))
  echo "token expires_in_hours $LEFT"; [ "$LEFT" -gt 24 ] || FAIL+=("token_expiry")
else
  gh api "repos/$F0_REPO" --jq .private 2>/dev/null | grep -q true && echo "token ok no_expiry_header" || FAIL+=("token")
fi
USED=$(ls -d $S/exports/$SER-[0-9]* 2>/dev/null | wc -l); echo "attempts_used $USED"
PEND=()
for k in $(seq $(( (SES - 1) * PER + 1 )) $(( SES * PER ))); do
  T=$(printf '%s-%03d' "$SER" "$k"); [ -e "$S/exports/$T" ] || PEND+=("$T")
done
echo "PENDING ${PEND[*]}"
if [ ${#FAIL[@]} -gt 0 ]; then echo "PREFLIGHT_SESSION_FAIL ${FAIL[*]}"; exit 1; fi
echo "PREFLIGHT_SESSION_OK $SER $SES $(date -u +%FT%TZ)"
