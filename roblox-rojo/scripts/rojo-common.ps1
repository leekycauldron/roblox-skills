# Shared helpers for rojo.ps1 and rojo-supervise.ps1 (dot-sourced). Windows PowerShell 5.1.
# Port ownership: one owner per port, recorded in ~\.claude\roblox-rojo-state\port-<port>.json
#   { project, supervisorPid, since, lentFrom, lentFromRojo, lentFromProjectFile }
# lentFrom is set when `up` took the port over from another supervised folder (e.g. a worktree borrowing the main
# checkout's port); `down` on the borrower hands the port back to lentFrom.

function Get-NormPath([string]$p) {
	if (-not $p) { return "" }
	try { $p = [IO.Path]::GetFullPath($p) } catch { }
	return $p.TrimEnd('\').ToLowerInvariant()
}

function Test-SameFolder([string]$a, [string]$b) { return ($a -and $b -and (Get-NormPath $a) -eq (Get-NormPath $b)) }

function Get-ProjectPort([string]$projectPath) {
	$cfg = Get-Content $projectPath -Raw | ConvertFrom-Json
	if ($cfg.servePort) { return [int]$cfg.servePort }
	return 34872
}

function Get-ProjectName([string]$folder, [string]$projectFile = "default.project.json") {
	$f = Join-Path $folder $projectFile
	if (Test-Path $f) { try { return (Get-Content $f -Raw | ConvertFrom-Json).name } catch { } }
	return $null
}

function Get-ListenerPid([int]$port) {
	$line = netstat -ano | Select-String "LISTENING" | Select-String ":$port\s" | Select-Object -First 1
	if ($line) { return [int](($line.ToString().Trim() -split "\s+")[-1]) }
	return $null
}

# Current directory of another process (read from its PEB). Needed to tell which folder an unsupervised
# `rojo serve` (started from some shell) is serving. Returns $null when it can't be read.
function Get-ProcessCwd([int]$procId) {
	if (-not [Environment]::Is64BitProcess) { return $null }
	if (-not ("RojoProcCwd" -as [type])) {
		Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices; using System.Text;
public static class RojoProcCwd {
	[StructLayout(LayoutKind.Sequential)] struct PBI { public IntPtr ExitStatus; public IntPtr Peb; public IntPtr Affinity; public IntPtr Priority; public IntPtr Pid; public IntPtr Parent; }
	[DllImport("ntdll.dll")] static extern int NtQueryInformationProcess(IntPtr h, int c, ref PBI pbi, int len, out int ret);
	[DllImport("kernel32.dll")] static extern IntPtr OpenProcess(int access, bool inherit, int pid);
	[DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
	[DllImport("kernel32.dll")] static extern bool ReadProcessMemory(IntPtr h, IntPtr addr, byte[] buf, IntPtr size, out IntPtr read);
	static byte[] Read(IntPtr h, IntPtr addr, int n) { byte[] b = new byte[n]; IntPtr r; return ReadProcessMemory(h, addr, b, (IntPtr)n, out r) ? b : null; }
	public static string Get(int pid) {
		IntPtr h = OpenProcess(0x0410, false, pid);
		if (h == IntPtr.Zero) return null;
		try {
			PBI pbi = new PBI(); int ret;
			if (NtQueryInformationProcess(h, 0, ref pbi, Marshal.SizeOf(pbi), out ret) != 0) return null;
			byte[] pp = Read(h, IntPtr.Add(pbi.Peb, 0x20), 8); if (pp == null) return null;
			byte[] us = Read(h, IntPtr.Add((IntPtr)BitConverter.ToInt64(pp, 0), 0x38), 16); if (us == null) return null;
			int len = BitConverter.ToUInt16(us, 0);
			byte[] s = Read(h, (IntPtr)BitConverter.ToInt64(us, 8), len); if (s == null) return null;
			return Encoding.Unicode.GetString(s);
		} finally { CloseHandle(h); }
	}
}
"@
	}
	try { return [RojoProcCwd]::Get($procId) } catch { return $null }
}

function Get-ArgValue([string]$cmd, [string]$name) {
	if ($cmd -match "-$name\s+`"([^`"]+)`"") { return $Matches[1] }
	if ($cmd -match "-$name\s+(\S+)") { return $Matches[1] }
	return $null
}

function Test-SupervisorPid($procId) {
	if (-not $procId) { return $false }
	$p = Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue
	return [bool]($p -and $p.CommandLine -like "*rojo-supervise.ps1*")
}

# Who holds the port: @{ pid; name; isRojo; supervised; supervisorPid; folder; rojoExe; projectFile } or $null
function Get-PortHolder([int]$port) {
	$lp = Get-ListenerPid $port
	if (-not $lp) { return $null }
	$p = Get-CimInstance Win32_Process -Filter "ProcessId = $lp" -ErrorAction SilentlyContinue
	$h = @{ pid = $lp; name = $(if ($p) { $p.Name } else { "?" }); isRojo = $false; supervised = $false
		supervisorPid = $null; folder = $null; rojoExe = $null; projectFile = "default.project.json" }
	if (-not $p -or $p.Name -ne "rojo.exe") { return $h }
	$h.isRojo = $true
	$h.rojoExe = $p.ExecutablePath
	$parent = Get-CimInstance Win32_Process -Filter "ProcessId = $($p.ParentProcessId)" -ErrorAction SilentlyContinue
	if ($parent -and $parent.CommandLine -like "*rojo-supervise.ps1*") {
		$h.supervised = $true
		$h.supervisorPid = $parent.ProcessId
		$h.folder = Get-ArgValue $parent.CommandLine "Project"
		$pf = Get-ArgValue $parent.CommandLine "ProjectFile"
		if ($pf) { $h.projectFile = $pf }
		return $h
	}
	# unsupervised: folder = cwd joined with the project argument of `rojo serve [path]`, if any
	$cwd = Get-ProcessCwd $lp
	$arg = $null
	if ($p.CommandLine -match '\bserve\s+("([^"]+)"|([^\s-]\S*))') { $arg = $(if ($Matches[2]) { $Matches[2] } else { $Matches[3] }) }
	$target = $cwd
	if ($arg) {
		if ([IO.Path]::IsPathRooted($arg)) { $target = $arg } elseif ($cwd) { $target = Join-Path $cwd $arg }
	}
	if ($target -and (Test-Path $target -PathType Leaf)) {
		$h.projectFile = Split-Path $target -Leaf
		$target = Split-Path $target -Parent
	}
	if ($target) { $h.folder = $target.TrimEnd([char]92) }
	return $h
}

function Describe-Holder($h) {
	if (-not $h) { return "nobody" }
	if (-not $h.isRojo) { return "$($h.name) (pid $($h.pid), not rojo)" }
	$f = $(if ($h.folder) { $h.folder } else { "<unknown folder>" })
	if ($h.supervised) { return "$f (rojo pid $($h.pid), supervisor $($h.supervisorPid))" }
	return "$f (UNSUPERVISED rojo pid $($h.pid): a bare 'rojo serve')"
}

function Get-RegistryPath([int]$port) {
	# not %LOCALAPPDATA%: writes there from the Claude desktop app's shells are virtualized (packaged app), so the
	# detached supervisors would not see them
	$dir = Join-Path ([Environment]::GetFolderPath("UserProfile")) ".claude\roblox-rojo-state"
	New-Item -ItemType Directory -Force $dir | Out-Null
	return Join-Path $dir "port-$port.json"
}

function Read-PortRegistry([int]$port) {
	$f = Get-RegistryPath $port
	if (Test-Path $f) { try { return Get-Content $f -Raw | ConvertFrom-Json } catch { } }
	return $null
}

function Write-PortRegistry([int]$port, $obj) {
	$obj | ConvertTo-Json | Set-Content -Path (Get-RegistryPath $port) -Encoding UTF8
}

# Stop a project's supervisor and rojo (stop file first, so the supervisor won't restart rojo).
function Stop-ProjectServer([string]$folder, $holder) {
	$st = Join-Path $folder ".rojo"
	if (Test-Path $folder) {
		New-Item -ItemType Directory -Force $st | Out-Null
		Set-Content -Path (Join-Path $st "stop") -Value "stop" -Encoding ASCII
	}
	$ids = @()
	if ($holder -and $holder.supervisorPid) { $ids += $holder.supervisorPid }
	$sp = Join-Path $st "supervisor.pid"
	if (Test-Path $sp) { $s = [int](Get-Content $sp -Raw).Trim(); if (Test-SupervisorPid $s) { $ids += $s } }
	foreach ($i in $ids) { Stop-Process -Id $i -Force -ErrorAction SilentlyContinue }
	$rp = Join-Path $st "rojo.pid"
	if (Test-Path $rp) {
		$r = [int](Get-Content $rp -Raw).Trim()
		$rp2 = Get-Process -Id $r -ErrorAction SilentlyContinue
		if ($rp2 -and $rp2.ProcessName -eq "rojo") { Stop-Process -Id $r -Force -ErrorAction SilentlyContinue }
	}
	if ($holder -and $holder.isRojo) { Stop-Process -Id $holder.pid -Force -ErrorAction SilentlyContinue }
	Start-Sleep -Milliseconds 700
	Remove-Item (Join-Path $st "rojo.pid"), (Join-Path $st "supervisor.pid") -ErrorAction SilentlyContinue
}
