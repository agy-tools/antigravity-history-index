#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$InstallDir = Join-Path $env:USERPROFILE ".gemini\antigravity-history-index"
$RulesDir   = Join-Path $env:USERPROFILE ".gemini\config\rules"
$ScriptDst  = Join-Path $InstallDir "history_search.py"
$DbPath     = Join-Path $InstallDir "history.db"
$RuleDst    = Join-Path $RulesDir "history-index.md"

Write-Host "[1/4] Installing script to $InstallDir ..."
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
New-Item -ItemType Directory -Force -Path $RulesDir | Out-Null
Copy-Item -Path (Join-Path $PSScriptRoot "history_search.py") -Destination $ScriptDst -Force

Write-Host "[2/4] Installing global Antigravity rule to $RuleDst ..."
$ruleContent = Get-Content -Path (Join-Path $PSScriptRoot "rules\history-index.md") -Raw -Encoding UTF8
$ruleContent = $ruleContent.Replace("{{SCRIPT_PATH}}", $ScriptDst).Replace("{{DB_PATH}}", $DbPath)
[System.IO.File]::WriteAllText($RuleDst, $ruleContent, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "[3/4] Running initial full index sync ..."
python $ScriptDst sync --full

Write-Host "[4/4] Registering 10-minute silent Windows Scheduled Task (AntigravityHistorySync) ..."
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if ($pythonCmd) {
    $pythonDir = Split-Path $pythonCmd.Source -Parent
    $pythonw   = Join-Path $pythonDir "pythonw.exe"
    $execPath  = if (Test-Path $pythonw) { $pythonw } else { $pythonCmd.Source }

    $action    = New-ScheduledTaskAction -Execute $execPath -Argument "`"$ScriptDst`" sync"
    $trigger   = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 10)
    $settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Register-ScheduledTask -TaskName "AntigravityHistorySync" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Host "Scheduled task 'AntigravityHistorySync' registered (runs every 10 minutes silently)."
} else {
    Write-Warning "Python not found in PATH; skipped scheduled task registration."
}

Write-Host "`nDone! Open any Antigravity window and ask about your past conversations."
