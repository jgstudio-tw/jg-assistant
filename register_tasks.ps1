# 註冊到 Windows 工作排程器（目前使用者，不需系統管理員）：開機自動啟動 bot + 每天兩次郵件彙整。
# 移除：Unregister-ScheduledTask -TaskName "JG Assistant *" -Confirm:$false
# ✏️ 工作排程器裡顯示的名稱，可改這一行
$name = "JG Assistant"
$py = (Get-Command pythonw -ErrorAction Stop).Source
$wd = $PSScriptRoot
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
$botSet = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) `
  -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
$jobs = @(
  @{n = "$name Bot";        s = "assistant_bot.py";  t = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME; st = $botSet},
  @{n = "$name Digest AM"; s = "mail_digest.py"; t = New-ScheduledTaskTrigger -Daily -At 07:45; st = $set},
  @{n = "$name Digest PM"; s = "mail_digest.py"; t = New-ScheduledTaskTrigger -Daily -At 18:00; st = $set}
)
foreach ($j in $jobs) {
  $a = New-ScheduledTaskAction -Execute $py -Argument $j.s -WorkingDirectory $wd
  Register-ScheduledTask -TaskName $j.n -Action $a -Trigger $j.t -Settings $j.st -Force | Out-Null
  Write-Output "registered $($j.n)"
}
