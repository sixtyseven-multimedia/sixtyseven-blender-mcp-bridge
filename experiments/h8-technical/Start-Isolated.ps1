#requires -Version 7.2
param([switch]$CheckpointOnly)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$blender = 'F:/portable_software/Blender/5.3.0/blender.exe'
$run = Join-Path $root ('.tmp/h8-technical/run-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID)
foreach ($name in @('profile','config','scripts','datafiles','tmp')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $run $name) | Out-Null
}
$psi = [Diagnostics.ProcessStartInfo]::new($blender)
$psi.UseShellExecute = $false
$psi.WorkingDirectory = $run
$psi.Environment.Clear()
foreach ($key in @('SystemRoot','WINDIR','SystemDrive','ComSpec','PATH')) {
    $psi.Environment[$key] = [Environment]::GetEnvironmentVariable($key)
}
foreach ($key in @('HOME','USERPROFILE','APPDATA','LOCALAPPDATA')) { $psi.Environment[$key] = Join-Path $run 'profile' }
foreach ($key in @('TEMP','TMP')) { $psi.Environment[$key] = Join-Path $run 'tmp' }
$psi.Environment['BLENDER_USER_CONFIG'] = Join-Path $run 'config'
$psi.Environment['BLENDER_USER_SCRIPTS'] = Join-Path $run 'scripts'
$psi.Environment['BLENDER_USER_DATAFILES'] = Join-Path $run 'datafiles'
$psi.Environment['H8_TECH_RUN'] = $run
if ($CheckpointOnly) { $psi.Environment['H8_TECH_CHECKPOINT_ONLY'] = '1' }
$psi.Environment['PYTHONDONTWRITEBYTECODE'] = '1'
foreach ($argument in @('--gpu-backend','opengl','--factory-startup','--disable-autoexec','--python',(Join-Path $PSScriptRoot 'gui_runtime.py'))) {
    $psi.ArgumentList.Add($argument)
}
$child = [Diagnostics.Process]::Start($psi)
$state = @{pid=$child.Id;run=$run;started_utc=$child.StartTime.ToUniversalTime().ToString('o')}
$state | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $root '.tmp/h8-technical/latest.json')
$state | ConvertTo-Json
