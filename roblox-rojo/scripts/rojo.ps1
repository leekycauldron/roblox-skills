# rojo.ps1 up|down|status|log [-Project <dir>] [-Force] [-Restore] [-RojoExe <path>]
# Runs `rojo serve` under a supervisor that is NOT a child of the calling shell (created through WMI), so it survives
# Claude Code sessions and tasks ending, and restarts Rojo when it crashes. One owner per port. Windows PowerShell 5.1.
#   up      serve -Project on its port (no-op when it already does). If another folder holds the port:
#             - a supervised server for the same game (e.g. the main checkout while -Project is a worktree):
#               taken over; the port is recorded as lent, and `down` on this folder hands it back
#             - a port already lent to another folder, a different game, or a bare unsupervised `rojo serve`
#               for another folder: refused with the reason; -Force takes over anyway
#             - an unsupervised rojo for this same folder: replaced
#   down    stop this folder's server; if the port was lent to it, restart the lender. -Restore: also when no loan
#           is recorded, restart the git main checkout of this worktree (if it uses the same port)
#   status  port, which folder is served, supervised or stray, loans, blocked / gave-up, last restart
#   log     last lines of <project>/.rojo/serve.log
param(
	[Parameter(Position = 0)][ValidateSet("up", "down", "status", "log")][string]$Verb = "status",
	[string]$Project = (Get-Location).Path,
	[string]$ProjectFile = "default.project.json",
	[string]$RojoExe = "",
	[switch]$Force,
	[switch]$Restore
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "rojo-common.ps1")
$Project = (Resolve-Path $Project).Path.TrimEnd('\')
$state = Join-Path $Project ".rojo"
$projectPath = Join-Path $Project $ProjectFile
if (-not (Test-Path $projectPath)) { throw "No $ProjectFile in $Project" }
$port = Get-ProjectPort $projectPath
$name = Get-ProjectName $Project $ProjectFile

function Test-Answering {
	try { $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri "http://localhost:$port/api/rojo"; return $true } catch { return $false }
}

function Get-MySupervisor {
	$p = Join-Path $state "supervisor.pid"
	if (Test-Path $p) { $id = [int](Get-Content $p -Raw).Trim(); if (Test-SupervisorPid $id) { return $id } }
	return $null
}

function Find-Rojo {
	if ($RojoExe) { return (Resolve-Path $RojoExe).Path }
	$local = Join-Path $Project "tools\rojo\rojo.exe"
	if (Test-Path $local) { return $local }
	$onPath = Get-Command rojo -ErrorAction SilentlyContinue
	if ($onPath) { return $onPath.Source }
	throw "rojo.exe not found: put it in $local, put rojo on PATH, or pass -RojoExe"
}

function Add-Log([string]$folder, [string]$text) {
	$st = Join-Path $folder ".rojo"
	if (Test-Path $st) { Add-Content -Path (Join-Path $st "serve.log") -Value ("[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $text) -Encoding UTF8 }
}

function Show-Status {
	$h = Get-PortHolder $port
	$sup = Get-MySupervisor
	$reg = Read-PortRegistry $port
	"project   : $name ($Project)"
	"port      : $port -> " + $(if (Test-Answering) { "answering" } else { "NOT answering" })
	$where = ""
	if ($h -and $h.isRojo) { $where = $(if (Test-SameFolder $h.folder $Project) { "  [this folder]" } else { "  [ANOTHER FOLDER]" }) }
	"serving   : " + (Describe-Holder $h) + $where
	"supervisor: " + $(if ($sup) { "this folder's supervisor is running (pid $sup)" } else { "none for this folder" })
	if ($h -and $h.isRojo -and -not $h.supervised) {
		"STRAY     : unsupervised rojo.exe pid $($h.pid) holds port $port (a bare 'rojo serve'; dies with its shell). Replace it: 'rojo.ps1 up -Project <folder that should be served>' (-Force if it is another folder)"
	}
	if ($reg -and $reg.lentFrom) {
		if (Test-SameFolder $reg.project $Project) { "loan      : this folder borrowed port $port from $($reg.lentFrom); 'down' hands it back" }
		elseif (Test-SameFolder $reg.lentFrom $Project) { "loan      : this folder's port is lent to $($reg.project); it comes back when that one runs 'down'" }
	}
	foreach ($f in @("blocked", "gave-up")) {
		$p = Join-Path $state $f
		if (Test-Path $p) { ("{0,-10}: " -f $f.ToUpper()) + (Get-Content $p -Raw).Trim() }
	}
	$lr = Join-Path $state "last-restart"
	if (Test-Path $lr) { "restarted : " + (Get-Content $lr -Raw).Trim() + "  (if Studio shows Rojo disconnected since then, click Connect)" }
}

function Start-Supervisor([string]$rojo, $lent) {
	New-Item -ItemType Directory -Force $state | Out-Null
	Remove-Item (Join-Path $state "stop"), (Join-Path $state "last-restart"), (Join-Path $state "gave-up"), (Join-Path $state "blocked") -ErrorAction SilentlyContinue
	$ignore = Join-Path $Project ".gitignore"
	if ((Test-Path (Join-Path $Project ".git")) -and -not ((Test-Path $ignore) -and (Select-String -Path $ignore -Pattern "^/?\.rojo/?$" -Quiet))) {
		Add-Content -Path $ignore -Value "`n.rojo/" -Encoding UTF8
	}
	Write-PortRegistry $port ([ordered]@{ project = $Project; supervisorPid = $null; since = (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
		lentFrom = $lent.folder; lentFromRojo = $lent.rojo; lentFromProjectFile = $lent.projectFile })
	$supervisor = Join-Path $PSScriptRoot "rojo-supervise.ps1"
	$cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$supervisor`" -Project `"$Project`" -Rojo `"$rojo`" -ProjectFile `"$ProjectFile`""
	# WMI creates the process outside this shell's process tree / job object, so ending the caller doesn't kill it
	$startup = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
	$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
		CommandLine = $cmd; CurrentDirectory = $Project; ProcessStartupInformation = $startup
	}
	if ($res.ReturnValue -ne 0) { throw "Win32_Process.Create failed with $($res.ReturnValue)" }
	$deadline = (Get-Date).AddSeconds(20)
	while ((Get-Date) -lt $deadline -and -not (Test-Answering)) { Start-Sleep -Milliseconds 500 }
}

function Invoke-Up {
	$rojo = Find-Rojo
	$h = Get-PortHolder $port
	if ($h -and $h.supervised -and (Test-SameFolder $h.folder $Project)) { Show-Status; return }
	if ($h -and -not $h.isRojo) {
		Show-Status
		"REFUSED: port $port is held by $(Describe-Holder $h), which is not Rojo. Free the port or change servePort."
		$script:code = 2; return
	}
	$lent = @{ folder = $null; rojo = $null; projectFile = $null }
	$reg = Read-PortRegistry $port
	$tookOver = $null
	if ($h) {
		$regForHolder = $reg -and (Test-SameFolder $reg.project $h.folder)
		if (Test-SameFolder $h.folder $Project) {
			"Replacing unsupervised rojo pid $($h.pid) for this folder with a supervised one."
			Stop-Process -Id $h.pid -Force -ErrorAction SilentlyContinue
			if ($regForHolder) { $lent = @{ folder = $reg.lentFrom; rojo = $reg.lentFromRojo; projectFile = $reg.lentFromProjectFile } }
		} elseif ($h.supervised) {
			$borrowed = $regForHolder -and $reg.lentFrom
			$sameGame = $name -and ((Get-ProjectName $h.folder $h.projectFile) -eq $name)
			if (-not $Force -and ($borrowed -or -not $sameGame)) {
				Show-Status
				if (-not $sameGame) { "REFUSED: port $port serves a different game: $(Describe-Holder $h). Give each project its own servePort, or -Force." }
				else { "REFUSED: port $port is lent to $($h.folder) (borrowed from $($reg.lentFrom) since $($reg.since)); another session is using it. It comes back when that session runs 'down'. -Force takes it now." }
				$script:code = 2; return
			}
			Add-Log $h.folder "port $port taken over by rojo.ps1 up -Project $Project; this server is stopped"
			Stop-ProjectServer $h.folder $h
			if ($borrowed) { $lent = @{ folder = $reg.lentFrom; rojo = $reg.lentFromRojo; projectFile = $reg.lentFromProjectFile } }
			else { $lent = @{ folder = $h.folder; rojo = $h.rojoExe; projectFile = $h.projectFile } }
			$tookOver = $h.folder
		} else {
			if (-not $Force) {
				Show-Status
				"REFUSED: a bare, unsupervised 'rojo serve' (pid $($h.pid)) serves $($h.folder) on port $port. Stop it (or run 'rojo.ps1 up' from that folder to supervise it), or -Force to kill it and serve this folder."
				$script:code = 2; return
			}
			Stop-Process -Id $h.pid -Force -ErrorAction SilentlyContinue
			$tookOver = "$($h.folder) (unsupervised pid $($h.pid))"
		}
		Start-Sleep -Seconds 1
	} elseif ($reg -and (Test-SameFolder $reg.project $Project)) {
		$lent = @{ folder = $reg.lentFrom; rojo = $reg.lentFromRojo; projectFile = $reg.lentFromProjectFile }
	}
	if (Test-SameFolder $lent.folder $Project) { $lent = @{ folder = $null; rojo = $null; projectFile = $null } }
	if (Get-MySupervisor) { Stop-ProjectServer $Project $null }   # e.g. ours was waiting for the port
	Start-Supervisor $rojo $lent
	if ($tookOver) { Add-Log $Project "took over port $port from $tookOver" }
	Show-Status
	if (Test-Answering) {
		"NOW SERVING $Project on port $port. In Studio click Connect in the Rojo plugin (port $port)."
		if ($lent.folder) { "Port borrowed from $($lent.folder): run 'rojo.ps1 down -Project `"$Project`" -Restore' when done to hand it back." }
		$script:code = 0; return
	}
	"Rojo did not come up in 20 s; see: rojo.ps1 log -Project `"$Project`""
	$script:code = 1; return
}

function Invoke-Down {
	$reg = Read-PortRegistry $port
	$h = Get-PortHolder $port
	$mine = $(if ($h -and $h.isRojo -and (Test-SameFolder $h.folder $Project)) { $h } else { $null })
	Stop-ProjectServer $Project $mine
	$target = $null
	if ($reg -and (Test-SameFolder $reg.project $Project)) {
		if ($reg.lentFrom) { $target = @{ folder = $reg.lentFrom; rojo = $reg.lentFromRojo; projectFile = $reg.lentFromProjectFile } }
		Remove-Item (Get-RegistryPath $port) -ErrorAction SilentlyContinue
	}
	if (-not $target -and $Restore) {
		$common = (git -C $Project rev-parse --path-format=absolute --git-common-dir 2>$null)
		if ($LASTEXITCODE -eq 0 -and $common) {
			$main = Split-Path ($common.Trim() -replace '/', '\') -Parent
			$mf = Join-Path $main $ProjectFile
			if (-not (Test-SameFolder $main $Project) -and (Test-Path $mf) -and (Get-ProjectPort $mf) -eq $port) {
				$target = @{ folder = $main; rojo = $null; projectFile = $ProjectFile }
			}
		}
		if (-not $target) { "-Restore: no loan recorded and no git main checkout using port $port; nothing to restore." }
	}
	if ($target) {
		Add-Log $Project "down: handing port $port back to $($target.folder)"
		"Stopped $Project. Handing port $port back to $($target.folder):"
		$a = @{ Project = $target.folder }
		if ($target.rojo -and (Test-Path $target.rojo)) { $a.RojoExe = $target.rojo }
		if ($target.projectFile) { $a.ProjectFile = $target.projectFile }
		& $PSCommandPath up @a
		$script:code = $LASTEXITCODE; return
	}
	Show-Status
	$script:code = 0; return
}

$code = 0
switch ($Verb) {
	"status" { Show-Status }
	"log" {
		$l = Join-Path $state "serve.log"
		if (Test-Path $l) { Get-Content $l -Tail 30 } else { "no log yet" }
	}
	"down" { Invoke-Down }
	"up" { Invoke-Up }
}
exit $code
