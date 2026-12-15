# Run scheduled F0 attempts in order from the workstation (elevated PowerShell).
# For each ID: reset VM-R to f0-clean, wait until VM-R answers through VM-O, run vm/f0_attempt.sh on VM-O.
# Halts at the first non-zero exit (apparatus stop or schedule problem). Never retries an ID.
#   .\f0_series.ps1 -From 4 -To 12                 (Claude Code series F0-nnn)
#   .\f0_series.ps1 -Prefix F0C -From 1 -To 12     (Codex series F0C-nnn)
param([Parameter(Mandatory=$true)][int]$From, [Parameter(Mandatory=$true)][int]$To,
      [string]$Prefix = "F0", [string]$VMO = "f0admin@10.77.0.10")
$ErrorActionPreference = "Stop"
$dir = "$env:USERPROFILE\f0"; New-Item -ItemType Directory -Force $dir | Out-Null
$series = "$dir\series_$((Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')).log"
foreach ($i in $From..$To) {
  $T = "$Prefix-{0:D3}" -f $i
  Stop-VM -Name VM-R -TurnOff -Force -ErrorAction SilentlyContinue
  Restore-VMCheckpoint -VMName VM-R -Name f0-clean -Confirm:$false
  Start-VM -Name VM-R
  "$((Get-Date).ToUniversalTime().ToString('o')) reset $T" | Add-Content "$dir\host_resets.log"
  $up = $false
  foreach ($k in 1..40) {
    Start-Sleep 5
    ssh -o BatchMode=yes $VMO "ssh -n -o BatchMode=yes -o ConnectTimeout=3 10.77.0.20 true" 2>$null
    if ($LASTEXITCODE -eq 0) { $up = $true; break }
  }
  if (-not $up) { "VMR_NOT_REACHABLE $T" | Tee-Object -Append $series; break }
  Start-Sleep 15
  ssh -o BatchMode=yes $VMO "bash /srv/f0/kit/vm/f0_attempt.sh $T" 2>&1 | Tee-Object -Append $series
  $rc = $LASTEXITCODE
  "$((Get-Date).ToUniversalTime().ToString('o')) $T exit $rc" | Tee-Object -Append $series
  if ($rc -ne 0) { "SERIES_HALTED at $T (exit $rc)" | Tee-Object -Append $series; break }
}
Get-FileHash $series -Algorithm SHA256
