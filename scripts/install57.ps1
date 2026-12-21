$ErrorActionPreference = 'Stop'
$name = 'Harness-MontageUpdates'
$root = 'D:\Web Server\MontageUpdates'
$python = "$root\runtime\python.exe"
if ($PSScriptRoot -ne $root) { throw 'Install only in MontageUpdates on 57' }
icacls.exe $root /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-19:(OI)(CI)RX' "$($env:USERNAME):(OI)(CI)F"
if ($LASTEXITCODE) { throw 'ACL failed' }
if (!(Test-Path -LiteralPath $python)) {
    robocopy.exe 'D:\Web Server\OceanBoost\runtime' "$root\runtime" /E /XD site-packages __pycache__ /XJ /R:1 /W:1 /NFL /NDL
    if ($LASTEXITCODE -ge 8) { throw 'Runtime copy failed' }
}
if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath "$root\updates57.py")) { throw 'Missing runtime or service' }

$action = New-ScheduledTaskAction -Execute $python -Argument '-I -S -B "D:\Web Server\MontageUpdates\updates57.py"' -WorkingDirectory $root
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId 'S-1-5-19' -LogonType ServiceAccount
Register-ScheduledTask -Force -TaskName $name -Action $action -Trigger (New-ScheduledTaskTrigger -AtStartup) -Settings $settings -Principal $principal | Out-Null
if (Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue) {
    Set-NetFirewallRule -Name $name -Program $python
} else {
    New-NetFirewallRule -Name $name -DisplayName $name -Direction Inbound -Action Allow -Protocol TCP -LocalAddress 192.168.110.57 -LocalPort 8798 -RemoteAddress LocalSubnet -Program $python | Out-Null
}
Start-ScheduledTask -TaskName $name
Start-Sleep -Seconds 3
Get-ScheduledTask -TaskName $name | Select-Object TaskName,State
Get-ScheduledTaskInfo -TaskName $name | Select-Object LastTaskResult
