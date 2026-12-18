param([string]$InstallDir=(Join-Path $env:LOCALAPPDATA 'Programs\ScreenPult'),[switch]$NoShortcut)
$ErrorActionPreference='Stop'
$dest=Join-Path $InstallDir 'ScreenPult.exe'
if(Test-Path -LiteralPath $dest){Remove-Item -LiteralPath $dest}
if(!$NoShortcut){
 $link=Join-Path ([Environment]::GetFolderPath('Programs')) 'Screen Pult.lnk'
 if(Test-Path -LiteralPath $link){Remove-Item -LiteralPath $link}
}
