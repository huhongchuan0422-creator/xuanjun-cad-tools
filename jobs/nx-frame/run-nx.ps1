# Run on a licensed Windows cloud NX engineering workstation only.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$NxRunner)
$ErrorActionPreference='Stop'
$runner=Get-Item -LiteralPath $NxRunner
if($runner.Name -ne 'run_journal.exe' -or !$env:UGII_BASE_DIR){ throw 'Use the authorized NX environment.' }
$nxHome=(Resolve-Path -LiteralPath $env:UGII_BASE_DIR).Path.TrimEnd('\')+'\'
if(!$runner.FullName.StartsWith($nxHome,[StringComparison]::OrdinalIgnoreCase)){throw 'Runner is not part of the current NX install.'}
foreach($file in @('B561_FIX_R03_REVIEW.prt','created.txt','reopened.txt','nx-part.json')){
    if(Test-Path -LiteralPath (Join-Path $PSScriptRoot $file)){throw 'Use a clean revision folder. Existing files will not be replaced.'}
}
$paths=@('B561_R03.csv','build.vb','reopen.vb','interference.json')
$rows=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'checks.sha256')
foreach($name in $paths) {
    $sha=(Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $PSScriptRoot $name)).Hash.ToLowerInvariant()
    if($rows -notcontains ($sha+'  '+$name)){throw 'Cloud source manifest does not match.'}
}
$expected=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'interference.json') -Raw | ConvertFrom-Json
if($expected.revision -ne 'R03' -or $expected.parts -lt 1 -or $expected.fixtureOverlap.Count -or $expected.productOverlap.Count -or $expected.openRisks.Count){throw 'Resolve the remaining geometric findings.'}
$prt=Join-Path $PSScriptRoot 'B561_FIX_R03_REVIEW.prt'
foreach($job in @(@{script='build.vb';result='created.txt'},@{script='reopen.vb';result='reopened.txt'})){
    & $runner.FullName (Join-Path $PSScriptRoot $job.script)
    if($LASTEXITCODE -ne 0){throw ('NX process failed at '+$job.script)}
    $actual=Get-Content -LiteralPath (Join-Path $PSScriptRoot $job.result) -Raw
    if([int]$actual -ne $expected.parts){throw 'No matching NX operation receipt.'}
    if(!(Test-Path -LiteralPath $prt -PathType Leaf)){throw 'No native part saved.'}
}
[ordered]@{name=(Split-Path $prt -Leaf);bytes=(Get-Item -LiteralPath $prt).Length;sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $prt).Hash;solids=$expected.parts;nx=$runner.VersionInfo.ProductVersion;independentReopen=$true;productionRelease=$false} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'nx-part.json') -Encoding utf8
