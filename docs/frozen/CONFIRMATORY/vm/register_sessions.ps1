# Register the unattended sessions in Task Scheduler (freeze decision D7). Elevated PowerShell on the workstation.
#   .\register_sessions.ps1 -Series D -Starts "2026-12-14 06:30"                       (dry run, one session)
#   .\register_sessions.ps1 -Series C -Starts "2026-12-15 01:00","2026-12-15 02:30",... (five sessions, local time)
# Copies f0_session.ps1 into %USERPROFILE%\f0, pins its SHA-256 in each task (the session halts if the file changes),
# and creates one task per session: wake to run, run on battery, one instance, 3 h limit, highest privileges
# (Hyper-V). -List shows the tasks; -Remove deletes this series' tasks. Never starts a session itself.
param([ValidateSet("C","D")][string]$Series = "C", [string[]]$Starts = @(),
      [ValidateSet("S4U","Interactive")][string]$LogonType = "S4U", [switch]$List, [switch]$Remove)
$ErrorActionPreference = "Stop"
$dir = "$env:USERPROFILE\f0"; New-Item -ItemType Directory -Force $dir | Out-Null
$prefix = "F0-$Series-session-"
if ($List) { Get-ScheduledTask -TaskName "$prefix*" -ErrorAction SilentlyContinue |
               ForEach-Object { $i = $_ | Get-ScheduledTaskInfo; "$($_.TaskName) $($_.State) next $($i.NextRunTime) last $($i.LastRunTime) result $($i.LastTaskResult)" }; return }
if ($Remove) { Get-ScheduledTask -TaskName "$prefix*" -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false; "REMOVED $prefix*"; return }
$need = if ($Series -eq "C") { 5 } else { 1 }
if ($Starts.Count -ne $need) { throw "need $need start times for series $Series" }
$times = $Starts | ForEach-Object { [datetime]::Parse($_) }
for ($k = 1; $k -lt $times.Count; $k++) {
  if ($times[$k] -lt $times[$k-1].AddMinutes(90)) { throw "sessions must start at least 90 minutes apart" }
}
if ($times[0] -lt (Get-Date).AddMinutes(5)) { throw "first session must start at least 5 minutes from now" }
$src = Join-Path $PSScriptRoot "f0_session.ps1"; $dst = "$dir\f0_session.ps1"
Copy-Item $src $dst -Force
$sha = (Get-FileHash $dst -Algorithm SHA256).Hash
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType $LogonType -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3) -StartWhenAvailable
for ($k = 0; $k -lt $times.Count; $k++) {
  $n = $k + 1
  $action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$dst`" -Series $Series -Session $n -SelfSha $sha"
  $trigger = New-ScheduledTaskTrigger -Once -At $times[$k]
  Register-ScheduledTask -TaskName "$prefix$n" -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Description "F0 $Series session $n (D7); halts on any apparatus stop" -Force | Out-Null
  "REGISTERED $prefix$n at $($times[$k].ToString('yyyy-MM-dd HH:mm')) local"
}
"runner_sha256 $sha"
"$((Get-Date).ToUniversalTime().ToString('o')) REGISTERED $Series sessions $($times.Count) runner $sha starts $($Starts -join ', ')" |
  Add-Content "$dir\${Series}_sessions.log"
# Wake timers must be enabled in the active power plan for -WakeToRun to work (AC and DC values, 1 = enabled)
powercfg /query SCHEME_CURRENT SUB_SLEEP RTCWAKE | Select-String "Current (AC|DC) Power Setting Index"
