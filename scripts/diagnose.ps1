# Read-only: shows power plan, battery, memory and the biggest memory users.
"--- Power plan ---"; powercfg /getactivescheme
"--- Battery (BatteryStatus 2 = plugged in) ---"
Get-CimInstance Win32_Battery | Select EstimatedChargeRemaining, BatteryStatus | Format-List | Out-String
"--- Memory ---"
$m = Get-CimInstance Win32_OperatingSystem
"Total GB: {0:N1}  Free GB: {1:N1}" -f ($m.TotalVisibleMemorySize/1MB), ($m.FreePhysicalMemory/1MB)
"--- Top 8 by memory ---"
Get-Process | Sort-Object WS -Descending | Select -First 8 Name, @{n="MemGB";e={[math]::Round($_.WS/1GB,2)}} | Format-Table | Out-String
