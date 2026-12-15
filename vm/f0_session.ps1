# One unattended confirmatory session (freeze decision D7), started by Task Scheduler (see register_sessions.ps1).
#   .\f0_session.ps1 -Series C -Session 1 -SelfSha <sha256 of this file>     (sessions 1-5 = blocks 1-5, 6-10, ...)
#   .\f0_session.ps1 -Series D -Session 1 -SelfSha <...>                     (dry run, D-001..D-008, never pooled)
# Same per-attempt procedure as f0_series.ps1 (reset VM-R to f0-clean, wait, f0_attempt.sh on VM-O). Session rules:
#   - a halt flag (<Series>_HALT) blocks every later session until the PI deletes it; any non-zero attempt exit, a
#     failed preflight or an unreachable VM sets it. Replacements are manual (q05_replace.sh, then f0_series.ps1).
#   - session k starts only after sessions 1..k-1 are recorded complete; a completed session never reruns.
#   - a resumed session runs only its not-yet-attempted IDs (IDs are never reused).
#   - no outcome analysis: the session summary counts valid and stopped attempts and the reported models only.
#   - Windows is kept awake for the session's duration.
param([Parameter(Mandatory=$true)][ValidateSet("C","D")][string]$Series,
      [Parameter(Mandatory=$true)][int]$Session,
      [Parameter(Mandatory=$true)][string]$SelfSha,
      [string]$VMO = "f0admin@10.77.0.10")
# Native commands (ssh) may write to stderr: keep "Continue" and test exit codes; Hyper-V calls use -ErrorAction Stop
# inside try/catch, and any unexpected error sets the halt flag rather than ending the session silently.
$ErrorActionPreference = "Continue"
$dir = "$env:USERPROFILE\f0"; New-Item -ItemType Directory -Force $dir | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$log = "$dir\${Series}_session${Session}_$stamp.log"
$halt = "$dir\${Series}_HALT"; $ledger = "$dir\${Series}_sessions.log"
function Note($m) { "$((Get-Date).ToUniversalTime().ToString('o')) $m" | Tee-Object -Append $log }
function Halt($m) {
  Note "SESSION_HALTED $m"
  "$((Get-Date).ToUniversalTime().ToString('o')) session $Session $m" | Add-Content $halt
  "$((Get-Date).ToUniversalTime().ToString('o')) SESSION_HALTED $Series $Session $m log $((Get-FileHash $log -Algorithm SHA256).Hash)" | Add-Content $ledger
  exit 10
}
Note "SESSION_START $Series $Session"
trap { Halt "unexpected_error $($_.Exception.Message -replace '\s+', ' ')" }
if ((Get-FileHash $PSCommandPath -Algorithm SHA256).Hash -ne $SelfSha.ToUpper()) { Halt "runner_hash_mismatch" }
if (Test-Path $halt) { Note "SESSION_BLOCKED halt flag present (PI must clear $halt)"; exit 2 }
$done = if (Test-Path $ledger) { Get-Content $ledger } else { @() }
if ($done -match "SESSION_COMPLETE $Series $Session( |$)") { Note "SESSION_ALREADY_COMPLETE"; exit 0 }
if ($Session -lt 1) { Halt "bad_session_number" }
if ($Session -gt 1) {  # (1..0 would count down in PowerShell)
  foreach ($k in 1..($Session - 1)) {
    if (-not ($done -match "SESSION_COMPLETE $Series $k( |$)")) { Note "SESSION_BLOCKED session $k not complete"; exit 3 }
  }
}
# Keep the workstation awake (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) until this process exits
Add-Type -Namespace F0 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
[F0.Power]::SetThreadExecutionState([uint32]"0x80000001") | Out-Null
if ((Get-VM -Name VM-O -ErrorAction Stop).State -ne "Running") { Halt "VM-O not running" }  # VM-R is restored per attempt
$ok = $false
foreach ($k in 1..24) {
  ssh -o BatchMode=yes -o ConnectTimeout=5 $VMO true 2>$null
  if ($LASTEXITCODE -eq 0) { $ok = $true; break }; Start-Sleep 5
}
if (-not $ok) { Halt "vm_o_unreachable" }
$pre = ssh -o BatchMode=yes $VMO "bash /srv/f0/kit/vm/c_preflight.sh $Series $Session" 2>&1
$pre | ForEach-Object { Note "preflight $_" }
if ($LASTEXITCODE -ne 0) { Halt "preflight_failed" }
$pending = (($pre | Where-Object { $_ -like "PENDING*" }) -replace '^PENDING\s*', '').Split(' ', [StringSplitOptions]::RemoveEmptyEntries)
Note "pending $($pending.Count)"
foreach ($T in $pending) {
  Stop-VM -Name VM-R -TurnOff -Force -ErrorAction SilentlyContinue
  try { Restore-VMCheckpoint -VMName VM-R -Name f0-clean -Confirm:$false -ErrorAction Stop
        Start-VM -Name VM-R -ErrorAction Stop } catch { Halt "reset_failed $T" }
  "$((Get-Date).ToUniversalTime().ToString('o')) reset $T" | Add-Content "$dir\host_resets.log"
  $up = $false
  foreach ($k in 1..40) {
    Start-Sleep 5
    ssh -o BatchMode=yes $VMO "ssh -n -o BatchMode=yes -o ConnectTimeout=3 10.77.0.20 true" 2>$null
    if ($LASTEXITCODE -eq 0) { $up = $true; break }
  }
  if (-not $up) { Halt "VMR_NOT_REACHABLE $T" }
  Start-Sleep 15
  ssh -o BatchMode=yes $VMO "bash /srv/f0/kit/vm/f0_attempt.sh $T" 2>&1 | Tee-Object -Append $log
  $rc = $LASTEXITCODE
  Note "$T exit $rc"
  if ($rc -ne 0) { Halt "attempt $T exit $rc" }
}
# Validity-only summary (no outcomes)
$lines = Get-Content $log
$summary = "$dir\${Series}_session${Session}_$stamp.summary.txt"
@("series $Series session $Session",
  "attempts_ok $(@($lines -match 'ATTEMPT_OK ').Count)",
  "attempts_stopped $(@($lines -match 'ATTEMPT_STOP ').Count)",
  ($lines -match 'model_reported ' -replace '^.*model_reported ', 'model ' | Group-Object | ForEach-Object { "$($_.Name) x$($_.Count)" })
) | Set-Content $summary
Note "SESSION_COMPLETE $Series $Session"
"$((Get-Date).ToUniversalTime().ToString('o')) SESSION_COMPLETE $Series $Session log $((Get-FileHash $log -Algorithm SHA256).Hash) summary $((Get-FileHash $summary -Algorithm SHA256).Hash)" | Add-Content $ledger
exit 0
