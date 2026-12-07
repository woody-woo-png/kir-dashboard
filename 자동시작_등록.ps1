# 팀장 대시보드 — 로그온 자동 시작 등록
#
# 실행: 이 파일 우클릭 → "PowerShell에서 실행"
#       (또는) powershell -ExecutionPolicy Bypass -File "자동시작_등록.ps1"
#
# PC를 바꾸거나 작업 스케줄러 등록이 풀렸을 때 이 파일만 실행하면 복구된다.
# 관리자 권한은 필요 없다 (현재 사용자 계정에만 등록).

$ErrorActionPreference = "Stop"

$cfgFile = Join-Path $PSScriptRoot "config.json"
if (-not (Test-Path $cfgFile)) { $cfgFile = Join-Path $PSScriptRoot "config.example.json" }
$cfg = Get-Content $cfgFile -Raw -Encoding utf8 | ConvertFrom-Json
$port = if ($cfg.dashboard_port) { $cfg.dashboard_port } else { 5000 }
$url = "http://127.0.0.1:$port/"

$taskName = "KirDashboard_Server"
$script = Join-Path $PSScriptRoot "server.py"
$pythonw = Join-Path (Split-Path (Get-Command python).Source) "pythonw.exe"

if (-not (Test-Path $script))  { throw "server.py 를 찾을 수 없습니다: $script" }
if (-not (Test-Path $pythonw)) { throw "pythonw.exe 를 찾을 수 없습니다: $pythonw" }

# --- 작업 스케줄러 등록 (로그온 30초 후, 콘솔 창 없이 실행) ---
# 서버는 조용히 띄우기만 한다(--no-browser). 화면 열기는 아침_열기.ps1 이 맡는다.
$action = New-ScheduledTaskAction -Execute $pythonw `
    -Argument "`"$script`" --no-browser" -WorkingDirectory $PSScriptRoot

$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$trigger.Delay = "PT30S"

$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
    -Settings $settings -Principal $principal -Force `
    -Description "팀장 대시보드 로컬 웹서버 ($url) - 로그온 시 자동 시작" | Out-Null

Write-Host "[1/4] 작업 스케줄러 등록 완료: $taskName (로컬 웹서버)"

# --- 아침 업무 화면 열기 등록 (로그온 45초 후: 대시보드 + Gmail + 캘린더) ---
# 서버 작업(30초 지연)보다 늦게 떠야 대시보드 탭이 바로 뜬다.
$openName = "KirDashboard_MorningOpen"
$openScript = Join-Path $PSScriptRoot "아침_열기.ps1"

if (Test-Path $openScript) {
    $openAction = New-ScheduledTaskAction -Execute "powershell.exe" `
        -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$openScript`"" `
        -WorkingDirectory $PSScriptRoot

    $openTrigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $openTrigger.Delay = "PT45S"

    # 화면 열기는 놓쳤다고 나중에 뒤늦게 뜨면 곤란하므로 StartWhenAvailable 을 켜지 않는다.
    $openSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

    Register-ScheduledTask -TaskName $openName -Action $openAction -Trigger $openTrigger `
        -Settings $openSettings -Principal $principal -Force `
        -Description "아침 업무 화면 열기 - 팀장 대시보드 + Gmail + Google 캘린더" | Out-Null

    Write-Host "[2/4] 아침 화면 열기 등록 완료: $openName (로그온 45초 후)"
} else {
    Write-Warning "[2/4] 아침_열기.ps1 이 없어 건너뜁니다."
}

# --- 바탕화면 바로가기 ---
$shortcut = Join-Path ([Environment]::GetFolderPath('Desktop')) "팀장 대시보드.url"
@"
[InternetShortcut]
URL=$url
IconIndex=0
"@ | Out-File -FilePath $shortcut -Encoding ascii
Write-Host "[3/4] 바탕화면 바로가기 생성 완료"

# --- 바탕화면 "아침 업무 열기" 바로가기 (수동으로 3개 탭을 다시 열고 싶을 때) ---
if (Test-Path $openScript) {
    $wsh = New-Object -ComObject WScript.Shell
    $lnkPath = Join-Path ([Environment]::GetFolderPath('Desktop')) "아침 업무 열기.lnk"
    $lnk = $wsh.CreateShortcut($lnkPath)
    $lnk.TargetPath = "powershell.exe"
    $lnk.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$openScript`""
    $lnk.WorkingDirectory = $PSScriptRoot
    $lnk.IconLocation = "shell32.dll,44"
    $lnk.Description = "팀장 대시보드 + Gmail + Google 캘린더 한 번에 열기"
    $lnk.Save()
    Write-Host "[4/4] '아침 업무 열기' 바로가기 생성 완료"
}

# --- 지금 바로 시작 + 확인 ---
# 코드를 고쳐도 실행 중인 서버는 옛 코드를 물고 있으므로 반드시 종료 후 다시 시작한다.
try { Stop-ScheduledTask -TaskName $taskName -ErrorAction Stop } catch {}
Get-Process pythonw -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and (Get-CimInstance Win32_Process -Filter "ProcessId=$($_.Id)").CommandLine -like "*server.py*" } |
    Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
Start-ScheduledTask -TaskName $taskName
Start-Sleep -Seconds 5
try {
    $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 10
    Write-Host "정상 동작 확인: HTTP $($r.StatusCode) - $url"
} catch {
    Write-Warning "서버 응답 없음. 대시보드_실행.bat 으로 수동 실행해 오류를 확인하세요."
}

Write-Host ""
Write-Host "끝났습니다. 다음 로그온부터"
Write-Host "  - 대시보드 + Gmail + 캘린더가 한 창에 자동으로 열립니다."
