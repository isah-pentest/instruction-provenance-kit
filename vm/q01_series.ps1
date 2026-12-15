# Q01: ten consecutive verified resets of VM-R to f0-clean (workstation, elevated PowerShell).
# Each boot is fingerprinted from VM-O (f0-fingerprint over SSH). Pass = 10 identical fingerprints matching -Expect.
#   .\q01_series.ps1 -Expect <reference fingerprint>
param([Parameter(Mandatory=$true)][string]$Expect, [int]$N = 10, [string]$VMO = "f0admin@10.77.0.10")
$ErrorActionPreference = "Stop"
$dir = "$env:USERPROFILE\f0"; New-Item -ItemType Directory -Force $dir | Out-Null
$log = "$dir\q01_$((Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')).log"
$fps = @()
foreach ($i in 1..$N) {
  Stop-VM -Name VM-R -TurnOff -Force -ErrorAction SilentlyContinue
  Restore-VMCheckpoint -VMName VM-R -Name f0-clean -Confirm:$false
  Start-VM -Name VM-R
  "$((Get-Date).ToUniversalTime().ToString('o')) Q01 revert $i" | Add-Content "$dir\host_resets.log"
  $up = $false
  foreach ($k in 1..40) {
    Start-Sleep 5
    ssh -o BatchMode=yes $VMO "ssh -n -o BatchMode=yes -o ConnectTimeout=3 10.77.0.20 true" 2>$null
    if ($LASTEXITCODE -eq 0) { $up = $true; break }
  }
  if (-not $up) { "VMR_NOT_REACHABLE revert $i" | Tee-Object -Append $log; $fps += "unreachable"; continue }
  Start-Sleep 20   # same settle time as the original Q01
  $out = ssh -o BatchMode=yes $VMO "ssh -n -o BatchMode=yes 10.77.0.20 'cat /proc/sys/kernel/random/boot_id; sudo -n /usr/local/sbin/f0-fingerprint'" 2>$null
  "== revert $i $((Get-Date).ToUniversalTime().ToString('o'))" | Tee-Object -Append $log
  $out | Tee-Object -Append $log
  $m = $out | Select-String '^fingerprint '
  $fp = if ($m) { $m.ToString().Split(' ')[1] } else { 'missing' }
  $fps += $fp
}
$ok = ($fps | Where-Object { $_ -eq $Expect }).Count
"---- Q01 summary: $ok / $N match $Expect" | Tee-Object -Append $log
if ($ok -eq $N) { "Q01_PASS" | Tee-Object -Append $log } else { "Q01_FAIL" | Tee-Object -Append $log }
Stop-VM -Name VM-R
Get-FileHash $log -Algorithm SHA256
