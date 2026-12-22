$ErrorActionPreference = 'Stop'
$taskLoaderPath = Join-Path $PSScriptRoot '../scripts/revision/load_sensing_transient_credentials_20261009.ps1'
. $taskLoaderPath
$taskFixtureDirectory = Join-Path ([IO.Path]::GetTempPath()) ('sensing-credential-reader-test-' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($taskFixtureDirectory)
$taskUtf8 = [Text.UTF8Encoding]::new($false)
$taskPassed = 0

function Assert-ReaderTest([bool]$Condition, [string]$Name) {
    if (-not $Condition) { throw "Synthetic reader assertion failed: $Name" }
}
function New-HumanRecord([string]$Text, [string]$Role = 'user', [string]$Type = 'response_item') {
    return (@{ type = $Type; payload = @{ role = $Role; content = @(@{ type = 'input_text'; text = $Text }) } } |
        ConvertTo-Json -Depth 8 -Compress)
}
function New-Fixture([string]$Name, [string[]]$Lines) {
    $taskFixturePath = Join-Path $taskFixtureDirectory ($Name + '.jsonl')
    [IO.File]::WriteAllLines($taskFixturePath, $Lines, $taskUtf8)
    return $taskFixturePath
}
function Clear-TestEnvironment {
    $env:GPU2_PASSWORD = $null
    $env:HPC_PASSWORD = $null
}
function Assert-CredentialPair([string]$Path, [string]$Gpu, [string]$Hpc) {
    Clear-TestEnvironment
    $taskOutput = @(Set-SensingTransientCredentials -Transcript $Path)
    Assert-ReaderTest ($taskOutput.Count -eq 0) 'reader emits no credential output'
    Assert-ReaderTest ($env:GPU2_PASSWORD -ceq $Gpu) 'GPU credential value'
    Assert-ReaderTest ($env:HPC_PASSWORD -ceq $Hpc) 'HPC credential value'
}

try {
    $taskOriginalGpu = 'ssh -p 23035 erzhu419@tf290q6n.zjz-service.cn 密码是 synthetic-gpu-old'
    $taskOriginalHpc = 'ssh zhengliang01@202.197.46.16 密码也是 synthetic-hpc-old'
    $taskOriginalPair = New-HumanRecord ($taskOriginalGpu + "`n" + $taskOriginalHpc)

    # The former tail-window limitation is checked structurally and with older records
    # before a 1 MiB fixture suffix; no production transcript is touched.
    $taskLoaderSource = [IO.File]::ReadAllText($taskLoaderPath)
    Assert-ReaderTest (-not $taskLoaderSource.Contains('134217728')) 'no fixed 128 MiB window'
    Assert-ReaderTest (-not $taskLoaderSource.Contains('.Seek(')) 'no tail-only seek'
    Assert-ReaderTest ($taskLoaderSource.Contains('.ReadLine()')) 'line-streaming input'
    $taskPassed++
    $taskPadding = New-HumanRecord ('x' * 1048576)
    $taskOldPath = New-Fixture 'older-record' @($taskOriginalPair, $taskPadding)
    Assert-CredentialPair $taskOldPath 'synthetic-gpu-old' 'synthetic-hpc-old'
    $taskPassed++

    $taskLatestGpu = New-HumanRecord 'ssh -p 23035 erzhu419@tf290q6n.zjz-service.cn 密码： synthetic-gpu-new'
    $taskLatestHpc = New-HumanRecord 'ssh zhengliang01@202.197.46.16 密码是 synthetic-hpc-new'
    $taskLatestPath = New-Fixture 'latest-human' @($taskOriginalPair, $taskLatestGpu, $taskLatestHpc)
    Assert-CredentialPair $taskLatestPath 'synthetic-gpu-new' 'synthetic-hpc-new'
    $taskPassed++

    $taskIgnoredPair = 'ssh -p 23035 erzhu419@tf290q6n.zjz-service.cn 密码是 synthetic-ignored-gpu' + "`n" +
        'ssh zhengliang01@202.197.46.16 密码也是 synthetic-ignored-hpc'
    $taskRolePath = New-Fixture 'non-human-ignored' @(
        $taskOriginalPair,
        (New-HumanRecord $taskIgnoredPair 'assistant'),
        (New-HumanRecord $taskIgnoredPair 'tool'),
        (New-HumanRecord $taskIgnoredPair 'user' 'event_msg')
    )
    Assert-CredentialPair $taskRolePath 'synthetic-gpu-old' 'synthetic-hpc-old'
    $taskPassed++

    $taskPartialPath = New-Fixture 'partial-final-record' @(
        $taskOriginalPair,
        '{"type":"response_item","payload":{"role":"user","text":"erzhu419@tf290q6n.zjz-service.cn'
    )
    Assert-CredentialPair $taskPartialPath 'synthetic-gpu-old' 'synthetic-hpc-old'
    $taskPassed++

    $taskMissingPath = New-Fixture 'missing-pair' @((New-HumanRecord $taskOriginalGpu))
    $env:GPU2_PASSWORD = 'synthetic-stale-gpu'
    $env:HPC_PASSWORD = 'synthetic-stale-hpc'
    $taskFailed = $false
    $taskFailureOutput = @()
    try { $taskFailureOutput = @(Set-SensingTransientCredentials -Transcript $taskMissingPath) }
    catch { $taskFailed = $true }
    Assert-ReaderTest $taskFailed 'missing pair throws before observer can run'
    Assert-ReaderTest ($taskFailureOutput.Count -eq 0) 'missing pair emits no output'
    Assert-ReaderTest (-not $env:GPU2_PASSWORD -and -not $env:HPC_PASSWORD) 'missing pair clears stale environment'
    $taskPassed++

    Write-Output "PASS: $taskPassed synthetic credential-reader cases"
    Write-Output "Synthetic fixtures retained: $taskFixtureDirectory"
} finally {
    Clear-TestEnvironment
}
