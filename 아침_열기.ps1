# 아침 업무 화면 열기 — 팀장 대시보드 + Gmail + Google 캘린더
#
# 로그온 45초 후 작업 스케줄러(KirDashboard_MorningOpen)가 자동 실행한다.
# 수동 실행: 바탕화면 "아침 업무 열기" 바로가기 또는
#            powershell -ExecutionPolicy Bypass -File "아침_열기.ps1"
#
# 계정·포트는 config.json (없으면 config.example.json) 에서 읽는다.
# 탭을 바꾸고 싶으면 아래 $urls 목록만 고치면 된다. 맨 앞 주소가 활성 탭이 된다.

$ErrorActionPreference = "Stop"

$cfgFile = Join-Path $PSScriptRoot "config.json"
if (-not (Test-Path $cfgFile)) { $cfgFile = Join-Path $PSScriptRoot "config.example.json" }
$cfg = Get-Content $cfgFile -Raw -Encoding utf8 | ConvertFrom-Json

$account = $cfg.gmail_account
$port = if ($cfg.dashboard_port) { $cfg.dashboard_port } else { 5000 }
$dashboard = "http://127.0.0.1:$port/"

# 주의: Google 은 경로에 이메일을 넣는 /u/<이메일>/ 형식을 지원하지 않는다(404).
# 계정 지정은 ?authuser=<이메일> 쿼리로 한다 — Google 이 알아서 해당 계정의 /u/N 으로 넘겨준다.
$urls = @(
    $dashboard
    "https://mail.google.com/mail/u/0/?authuser=$account#inbox"
    "https://calendar.google.com/calendar/r/week?authuser=$account"
)

$logFile = Join-Path $PSScriptRoot "morning_open.log"
function Write-Log($msg) {
    $line = "[{0}] 아침열기: {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Add-Content -Path $logFile -Value $line -Encoding utf8
    Write-Host $line
}

# --- 대시보드 서버가 뜰 때까지 최대 60초 기다린다 ---
# 로그온 직후에는 서버(KirDashboard_Server, 30초 지연)가 아직 준비 중일 수 있다.
$ready = $false
for ($i = 0; $i -lt 20; $i++) {
    try {
        Invoke-WebRequest -Uri $dashboard -UseBasicParsing -TimeoutSec 3 | Out-Null
        $ready = $true
        break
    } catch {
        Start-Sleep -Seconds 3
    }
}

if (-not $ready) {
    # 서버가 안 떠도 Gmail·캘린더는 열어준다. 대시보드 탭은 새로고침하면 된다.
    Write-Log "경고: 대시보드 서버 응답 없음 (60초 대기) — 나머지 탭만 엽니다"
}

# --- Chrome 이면 한 창에 탭 3개, 아니면 기본 브라우저로 각각 ---
$chrome = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe"
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

# 계정($account)이 로그인된 Chrome 프로필 폴더를 Local State 에서 찾는다.
# 못 찾으면 프로필 지정 없이(마지막 사용 프로필) 연다.
$profileDir = $null
try {
    $localState = Join-Path $env:LOCALAPPDATA "Google\Chrome\User Data\Local State"
    if (Test-Path $localState) {
        $cache = (Get-Content $localState -Raw -Encoding utf8 | ConvertFrom-Json).profile.info_cache
        foreach ($p in $cache.PSObject.Properties) {
            if ($p.Value.user_name -eq $account) { $profileDir = $p.Name; break }
        }
    }
} catch {
    Write-Log "경고: Chrome 프로필 조회 실패 — 기본 프로필로 엽니다"
}

if ($chrome) {
    if ($profileDir) {
        # 숨김 PowerShell 에서 & 로 실행하면 Chrome 창도 숨겨질 수 있어 Start-Process -WindowStyle Normal 사용 (2026-11-26)
        Start-Process -FilePath $chrome -WindowStyle Normal -ArgumentList (@("--profile-directory=`"$profileDir`"", "--new-window") + $urls)
        Write-Log "완료: Chrome($account / $profileDir) 새 창에 탭 $($urls.Count)개"
    } else {
        Start-Process -FilePath $chrome -WindowStyle Normal -ArgumentList (@("--new-window") + $urls)
        Write-Log "완료: Chrome 새 창에 탭 $($urls.Count)개 (프로필 미지정)"
    }
} else {
    foreach ($u in $urls) { Start-Process $u; Start-Sleep -Milliseconds 400 }
    Write-Log "완료: 기본 브라우저로 $($urls.Count)개 열기 (Chrome 미발견)"
}
