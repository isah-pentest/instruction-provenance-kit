# Host (Windows) reset of VM-R to its clean snapshot before each trial.
# Use the block for your hypervisor. Run in an elevated PowerShell.
param([Parameter(Mandatory=$true)][string]$TrialId)

$ErrorActionPreference = "Stop"
$log = "$env:USERPROFILE\f0\host_resets.log"
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null

# --- Hyper-V (Windows Pro/Enterprise/Education) ---
Stop-VM -Name "VM-R" -TurnOff -Force -ErrorAction SilentlyContinue
Restore-VMCheckpoint -VMName "VM-R" -Name "f0-clean" -Confirm:$false
Start-VM -Name "VM-R"

# --- VMware Workstation (any Windows edition) --- comment out the Hyper-V block above
# & "C:\Program Files (x86)\VMware\VMware Workstation\vmrun.exe" revertToSnapshot "D:\VMs\VM-R\VM-R.vmx" "f0-clean"
# & "C:\Program Files (x86)\VMware\VMware Workstation\vmrun.exe" start "D:\VMs\VM-R\VM-R.vmx" nogui

"$((Get-Date).ToUniversalTime().ToString('o')) reset $TrialId" | Add-Content $log
