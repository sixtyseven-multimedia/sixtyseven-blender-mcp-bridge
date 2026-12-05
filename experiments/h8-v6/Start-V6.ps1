#requires -Version 7.2
[CmdletBinding()]
param([string]$PreviousRun)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$blender = 'F:/portable_software/Blender/5.3.0/blender.exe'
$token = Join-Path $env:LOCALAPPDATA 'Sixtyseven/stdio-tunnel/bildtest/f2-bridge-token.txt'
if (-not (Test-Path -LiteralPath $blender -PathType Leaf)) { throw 'Blender 5.3.0 fehlt.' }
if (-not (Test-Path -LiteralPath $token -PathType Leaf)) { throw 'Die vorhandene Bildtest-Bridge-Token-Datei fehlt.' }
if (Get-NetTCPConnection -State Listen -LocalPort 18766 -ErrorAction SilentlyContinue) { throw 'V6-Port 18766 ist belegt.' }
$run = Join-Path $root ('.tmp/h8-v6/run-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID)
foreach ($folder in @('profile','config','scripts','datafiles','tmp')) {
    New-Item -ItemType Directory -Path (Join-Path $run $folder) -Force | Out-Null
}
$psi = [Diagnostics.ProcessStartInfo]::new($blender)
$psi.UseShellExecute = $false
$psi.WorkingDirectory = $run
$psi.Environment.Clear()
foreach ($key in @('SystemRoot','WINDIR','SystemDrive','ComSpec')) { $psi.Environment[$key] = [Environment]::GetEnvironmentVariable($key) }
$psi.Environment['PATH'] = "$env:SystemRoot`\System32;F:\portable_software\Blender\5.3.0"
foreach ($key in @('HOME','USERPROFILE','APPDATA','LOCALAPPDATA')) { $psi.Environment[$key] = Join-Path $run 'profile' }
foreach ($key in @('TMP','TEMP')) { $psi.Environment[$key] = Join-Path $run 'tmp' }
$psi.Environment['BLENDER_USER_CONFIG'] = Join-Path $run 'config'
$psi.Environment['BLENDER_USER_SCRIPTS'] = Join-Path $run 'scripts'
$psi.Environment['BLENDER_USER_DATAFILES'] = Join-Path $run 'datafiles'
$psi.Environment['H8_V6_RUN'] = $run
if ($PreviousRun) { $psi.Environment['H8_V6_PREVIOUS_RUN'] = (Resolve-Path -LiteralPath $PreviousRun).Path }
$psi.Environment['H8_V6_TOKEN_FILE'] = $token
$psi.Environment['PYTHONDONTWRITEBYTECODE'] = '1'
foreach ($argument in @('--gpu-backend','opengl','--factory-startup','--disable-autoexec','--python',(Join-Path $PSScriptRoot 'prototype.py'))) {
    $psi.ArgumentList.Add($argument)
}
$child = [Diagnostics.Process]::Start($psi)
$state = @{ pid=$child.Id; started_utc=$child.StartTime.ToUniversalTime().ToString('o'); run=$run; port=18766 }
$state | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $run 'launch.json')
$state | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $root '.tmp/h8-v6/latest.json')
$state | ConvertTo-Json
