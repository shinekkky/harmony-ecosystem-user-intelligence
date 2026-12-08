"""Run read-only local environment probes. No installers or service starts."""

import locale
import os
import re
import shutil
import subprocess
import sys

WINDOWS_INVENTORY = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$os = Get-CimInstance Win32_OperatingSystem
$cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$cpu = @(Get-CimInstance Win32_Processor | Select-Object Name, NumberOfLogicalProcessors)
$video = @(Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, Status)
$disks = @(Get-PSDrive -PSProvider FileSystem | Where-Object { $null -ne $_.Free } |
    Select-Object Name, @{n='FreeGiB';e={[math]::Round($_.Free / 1GB, 2)}})
$registry = @(
    'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
)
$apps = @(Get-ItemProperty -Path $registry -ErrorAction SilentlyContinue |
    Where-Object DisplayName -match 'Docker Desktop|Rancher Desktop|PostgreSQL|Conda|Miniforge' |
    Select-Object DisplayName, DisplayVersion)
$services = @(Get-Service | Where-Object Name -match 'postgres|docker' |
    Select-Object Name, @{n='Status';e={$_.Status.ToString()}})
$processes = @(Get-Process | Where-Object ProcessName -match 'rancher|docker|postgres' |
    Select-Object -ExpandProperty ProcessName -Unique)
$postgresRoot = Join-Path $env:ProgramFiles 'PostgreSQL'
$postgresVersions = @(if (Test-Path -LiteralPath $postgresRoot) {
    Get-ChildItem -LiteralPath $postgresRoot -Directory | Select-Object -ExpandProperty Name
})
[ordered]@{
    Windows=$os.Caption; WindowsRelease=$cv.DisplayVersion; Version=$os.Version
    PowerShell=$PSVersionTable.PSVersion.ToString(); CPU=$cpu
    MemoryInstalledGiB=[math]::Round(((Get-CimInstance Win32_PhysicalMemory |
        Measure-Object Capacity -Sum).Sum / 1GB), 2)
    MemoryVisibleGiB=[math]::Round(($os.TotalVisibleMemorySize / 1MB), 2)
    MemoryFreeGiB=[math]::Round(($os.FreePhysicalMemory / 1MB), 2)
    Disks=$disks; VideoControllers=$video; MatchingApps=$apps
    MatchingServices=$services; MatchingProcesses=$processes
    DockerDesktopDefaultPath=(Test-Path "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe")
    PostgreSQLDefaultRoot=$postgresVersions
} | ConvertTo-Json -Depth 5
"""


def probe(label: str, *command: str, utf8: bool = False, redact: bool = False) -> bool:
    print(f"\n[{label}]")
    if not shutil.which(command[0]):
        print("NOT FOUND on PATH (does not prove absent from the system)")
        return False
    try:
        result = subprocess.run(command, capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"UNAVAILABLE ({type(exc).__name__})")
        return False
    print(f"exit={result.returncode}")
    encoding = "utf-8" if utf8 else locale.getpreferredencoding(False)
    for stream in (result.stdout, result.stderr):
        if stream:
            text = stream.decode(encoding, errors="replace").strip()
            if redact and text:
                print("configured (value withheld)")
            elif text:
                print(text)
    return result.returncode == 0


def main() -> int:
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    print(f"Audit platform: {sys.platform}; Python process: {sys.version.split()[0]}")
    print(f"Project volume free GiB: {shutil.disk_usage(os.getcwd()).free / 2**30:.2f}")
    if sys.platform == "win32":
        probe(
            "Windows, PowerShell, hardware, app registry and services",
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            WINDOWS_INVENTORY,
            utf8=True,
        )
        probe("Registered Python versions", "py", "--list")
        probe("Python paths", "where.exe", "python")
        probe("PowerShell 7 paths", "where.exe", "pwsh")
    probe("Python PATH version", "python", "--version")
    probe("pip PATH version", "pip", "--version")
    probe("Interpreter pip", sys.executable, "-m", "pip", "--version")
    probe("Conda PATH version", "conda", "--version")
    probe("NVIDIA driver and VRAM", "nvidia-smi")
    probe(
        "NVIDIA GPU detail",
        "nvidia-smi",
        "--query-gpu=name,driver_version,memory.total,memory.used,memory.free",
        "--format=csv",
    )
    probe("CUDA toolkit compiler", "nvcc", "--version")
    probe("Docker CLI", "docker", "--version")
    probe("Docker context", "docker", "context", "show")
    probe("Docker Compose", "docker", "compose", "version")
    probe("Docker Engine", "docker", "version")
    probe("PostgreSQL client", "psql", "--version")
    probe("Git", "git", "--version")
    probe("Git name", "git", "config", "--get", "user.name", redact=True)
    probe("Git email", "git", "config", "--get", "user.email", redact=True)
    probe("Git repository, branch and status", "git", "status", "--short", "--branch")
    probe("Pytest", sys.executable, "-m", "pytest", "--version")
    probe("Ruff PATH", "ruff", "--version")
    probe("Ruff module", sys.executable, "-m", "ruff", "--version")
    version_text = f"{sys.version_info.major}.{sys.version_info.minor}"
    if not re.fullmatch(r"3\.(?:11|12|13|14)", version_text):
        print("\nUnsupported Batch 0 interpreter (requires Python 3.11–3.14).")
        return 1
    print("\nAudit collected; inspect individual probe statuses. Optional failures are not PASS.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
