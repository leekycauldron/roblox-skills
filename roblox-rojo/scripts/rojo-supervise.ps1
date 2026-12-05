# Keeps `rojo serve` running for one project. Started by rojo.ps1 up, detached from whoever asked (Claude Code
# sessions kill their child processes when a task or session ends). Restarts Rojo when it exits (Rojo 7.7.1 panics
# in change_processor.rs when a path vanishes mid-change: rojo-rbx/rojo#1338). Stops when <project>/.rojo/stop exists.
# Port taken (os error 10048) never counts as a crash: if another supervisor owns the port now, this one stops;
# if a stray unsupervised rojo for this same folder holds it, it is replaced; anything else -> retry with backoff.
# Windows PowerShell 5.1.
param(
	[Parameter(Mandatory = $true)][string]$Project,
	[Parameter(Mandatory = $true)][string]$Rojo,
	[string]$ProjectFile = "default.project.json"
)

$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "rojo-common.ps1")
$state = Join-Path $Project ".rojo"
New-Item -ItemType Directory -Force $state | Out-Null
$log = Join-Path $state "serve.log"
$stop = Join-Path $state "stop"
$out = Join-Path $state "rojo.out"
$err = Join-Path $state "rojo.err"
$blocked = Join-Path $state "blocked"
$gaveUp = Join-Path $state "gave-up"
$port = Get-ProjectPort (Join-Path $Project $ProjectFile)

function Write-Log([string]$text) {
	$line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $text
	Add-Content -Path $log -Value $line -Encoding UTF8
}

# true when the port registry says a different, live supervisor owns this port (we were replaced)
function Test-Displaced {
	$reg = Read-PortRegistry $port
	if (-not $reg -or -not $reg.project -or (Test-SameFolder $reg.project $Project)) { return $false }
	return ($reg.supervisorPid -and $reg.supervisorPid -ne $PID -and (Test-SupervisorPid $reg.supervisorPid))
}

Set-Content -Path (Join-Path $state "supervisor.pid") -Value $PID -Encoding ASCII
Remove-Item $blocked, $gaveUp -ErrorAction SilentlyContinue
$reg = Read-PortRegistry $port
if ($reg -and (Test-SameFolder $reg.project $Project)) { $reg.supervisorPid = $PID; Write-PortRegistry $port $reg }
Write-Log "supervisor $PID started for $Project on port $port ($Rojo serve $ProjectFile)"

$rapid = 0
$runs = 0
$blockedTries = 0
$lastHolder = ""
while (-not (Test-Path $stop)) {
	if (Test-Displaced) {
		$reg = Read-PortRegistry $port
		Write-Log "port $port now belongs to $($reg.project) (supervisor $($reg.supervisorPid)); this supervisor stops without restarting"
		break
	}
	$runs++
	$started = Get-Date
	$p = Start-Process -FilePath $Rojo -ArgumentList @("serve", $ProjectFile) -WorkingDirectory $Project `
		-NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
	$null = $p.Handle # cache the handle, or ExitCode reads as empty after WaitForExit
	Set-Content -Path (Join-Path $state "rojo.pid") -Value $p.Id -Encoding ASCII
	if ($runs -gt 1) {
		# rojo.ps1 status reads this: the Studio plugin must click Connect again after a restart
		Set-Content -Path (Join-Path $state "last-restart") -Value (Get-Date -Format "yyyy-MM-dd HH:mm:ss") -Encoding ASCII
	}
	Write-Log "rojo started (pid $($p.Id), run $runs)"
	if ($blockedTries -gt 0 -and -not $p.WaitForExit(3000)) {
		Write-Log "port $port is free again after $blockedTries blocked attempts; serving"
		Remove-Item $blocked -ErrorAction SilentlyContinue
		$blockedTries = 0; $lastHolder = ""
	}
	$p.WaitForExit()
	$code = $p.ExitCode
	$secs = ((Get-Date) - $started).TotalSeconds
	$tail = @()
	foreach ($f in @($out, $err)) {
		if (Test-Path $f) { $tail += Get-Content $f -Tail 6 -ErrorAction SilentlyContinue }
	}
	$why = ($tail | Where-Object { $_ -match "ERROR|panicked|error" }) -join " | "
	if ($blockedTries -eq 0 -or $why -notmatch "10048") {
		Write-Log ("rojo exited with code {0} after {1:N0} s. {2}" -f $code, $secs, $why)
	}
	if (Test-Path $stop) { break }

	if ($secs -lt 10 -and ($why -match "10048" -or $why -match "socket address")) {
		# port taken: not a crash. Find out who holds it.
		$h = Get-PortHolder $port
		if ($h -and $h.supervised -and $h.supervisorPid -ne $PID) {
			Write-Log "port $port is held by another supervised server: $(Describe-Holder $h). That one owns the port; this supervisor stops without restarting."
			break
		}
		if ($h -and $h.isRojo -and -not $h.supervised -and (Test-SameFolder $h.folder $Project)) {
			Write-Log "port $port is held by a stray unsupervised rojo for this same folder (pid $($h.pid)); killing it and taking over"
			Stop-Process -Id $h.pid -Force -ErrorAction SilentlyContinue
			Start-Sleep -Seconds 1
			continue
		}
		$blockedTries++
		$desc = Describe-Holder $h
		$wait = [Math]::Min(5 * [Math]::Pow(2, [Math]::Min($blockedTries - 1, 4)), 60)
		$msg = "PORT $port TAKEN by $desc. Not giving up: retrying every $wait s until it is free. Fix: stop that process, or 'rojo.ps1 up -Force' from the folder that should own the port."
		Set-Content -Path $blocked -Value ("{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg) -Encoding UTF8
		if ($desc -ne $lastHolder -or $blockedTries % 10 -eq 1) { Write-Log $msg; $lastHolder = $desc }
		$rapid = 0
		Start-Sleep -Seconds $wait
		continue
	}
	if ($blockedTries -gt 0) { Remove-Item $blocked -ErrorAction SilentlyContinue; $blockedTries = 0; $lastHolder = "" }
	if ($secs -lt 10) { $rapid++ } else { $rapid = 0 }
	if ($rapid -ge 5) {
		$msg = "GAVE UP: rojo exited 5 times in a row within 10 s (not a port clash). Last error: $why. Fix the cause (bad project file? missing path?), then 'rojo.ps1 up'. Full output: .rojo/rojo.err"
		Write-Log "!!!!! $msg"
		Set-Content -Path $gaveUp -Value ("{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg) -Encoding UTF8
		break
	}
	Start-Sleep -Seconds ([Math]::Min(2 + $rapid * 3, 15))
}
# only remove pid files that are still ours (another supervisor for this folder may have written its own)
$sp = Join-Path $state "supervisor.pid"
if ((Test-Path $sp) -and (Get-Content $sp -Raw).Trim() -eq "$PID") {
	Remove-Item $sp, (Join-Path $state "rojo.pid"), $blocked -ErrorAction SilentlyContinue
}
Write-Log "supervisor $PID stopped"
