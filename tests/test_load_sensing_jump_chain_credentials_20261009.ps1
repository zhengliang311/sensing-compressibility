$ErrorActionPreference = 'Stop'
$taskLoaderPath = Join-Path $PSScriptRoot '../scripts/revision/load_sensing_jump_chain_credentials_20261009.ps1'
. $taskLoaderPath
$taskFixtureDirectory = Join-Path ([IO.Path]::GetTempPath()) ('sensing-jump-chain-test-' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($taskFixtureDirectory)
$taskUtf8 = [Text.UTF8Encoding]::new($false)
$taskPassed = 0
$taskCommands = [ordered]@{
    GPU2_PASSWORD = 'ssh -p 23035 erzhu419@tf290q6n.zjz-service.cn'
    GPU1_PASSWORD = 'ssh -p 22916 erzhu419@tf290q6n.zjz-service.cn'
    LINUX311_PASSWORD = 'ssh -p 24856 zhengliang@tf290q6n.zjz-service.cn'
    HPC_PASSWORD = 'ssh zhengliang01@202.197.46.16'
}
$taskOldValues = [ordered]@{GPU2_PASSWORD='synthetic-gpu2-old'; GPU1_PASSWORD='synthetic-gpu1-old'; LINUX311_PASSWORD='synthetic-311-old'; HPC_PASSWORD='synthetic-hpc-old'}

function Assert-ChainTest([bool]$Condition, [string]$Name) {
    if (-not $Condition) { throw "Synthetic jump-chain assertion failed: $Name" }
}
function New-HumanRecord([string]$Text, [string]$Role = 'user', [string]$Type = 'response_item') {
    return (@{type=$Type; payload=@{role=$Role; content=@(@{type='input_text'; text=$Text})}} | ConvertTo-Json -Depth 8 -Compress)
}
function New-Fixture([string]$Name, [string[]]$Lines) {
    $taskFixturePath = Join-Path $taskFixtureDirectory ($Name + '.jsonl')
    [IO.File]::WriteAllLines($taskFixturePath, $Lines, $taskUtf8)
    return $taskFixturePath
}
function Credential-Text($Values, [string]$Missing = '') {
    return (@($taskCommands.Keys | ForEach-Object {
        if ($_ -eq $Missing) { $taskCommands[$_] }
        else { $taskCommands[$_] + ' 密码是 ' + $Values[$_] }
    }) -join "`n")
}
function Clear-TestEnvironment {
    foreach ($taskName in $taskCommands.Keys) { [Environment]::SetEnvironmentVariable($taskName, $null, 'Process') }
}
function Assert-Complete([string]$Path, $Expected) {
    Clear-TestEnvironment
    $taskOutput = @(Set-SensingJumpChainCredentials -Transcript $Path)
    Assert-ChainTest ($taskOutput.Count -eq 0) 'reader emits no credentials'
    foreach ($taskName in $taskCommands.Keys) {
        Assert-ChainTest ([Environment]::GetEnvironmentVariable($taskName, 'Process') -ceq $Expected[$taskName]) 'particular endpoint credential'
    }
}
function Assert-Hold([string]$Path) {
    foreach ($taskName in $taskCommands.Keys) { [Environment]::SetEnvironmentVariable($taskName, 'synthetic-stale-value', 'Process') }
    $taskFailed = $false
    $taskOutput = @()
    try { $taskOutput = @(Set-SensingJumpChainCredentials -Transcript $Path) }
    catch {
        $taskFailed = $true
        Assert-ChainTest ($_.Exception.Message -eq 'Current human-provided jump-chain credentials are incomplete; no SSH attempted') 'secret-free missing-credential error'
    }
    Assert-ChainTest $taskFailed 'incomplete chain holds before SSH'
    Assert-ChainTest ($taskOutput.Count -eq 0) 'failure emits no credential output'
    foreach ($taskName in $taskCommands.Keys) {
        Assert-ChainTest (-not [Environment]::GetEnvironmentVariable($taskName, 'Process')) 'failure clears every stale endpoint'
    }
}

try {
    $taskOriginalText = Credential-Text $taskOldValues
    $taskOriginalRecord = New-HumanRecord $taskOriginalText
    Assert-Complete (New-Fixture 'all-four' @($taskOriginalRecord)) $taskOldValues
    $taskPassed++

    $taskPadding = New-HumanRecord ('x' * 1048576)
    $taskPartial = '{"type":"response_item","payload":{"role":"user","text":"tf290q6n.zjz-service.cn'
    Assert-Complete (New-Fixture 'stream-and-partial-tail' @($taskOriginalRecord, $taskPadding, $taskPartial)) $taskOldValues
    $taskPassed++

    $taskNewValues = [ordered]@{GPU2_PASSWORD='synthetic-gpu2-new'; GPU1_PASSWORD='synthetic-gpu1-new'; LINUX311_PASSWORD='synthetic-311-new'; HPC_PASSWORD='synthetic-hpc-new'}
    $taskLatestRecords = @($taskOriginalRecord)
    foreach ($taskName in $taskCommands.Keys) { $taskLatestRecords += New-HumanRecord ($taskCommands[$taskName] + ' 密码： ' + $taskNewValues[$taskName]) }
    $taskLatestRecords += New-HumanRecord ($taskCommands.GPU2_PASSWORD + ' 密码是 synthetic-intermediate' + "`n" + $taskCommands.GPU2_PASSWORD + ' 密码也是 synthetic-gpu2-new')
    Assert-Complete (New-Fixture 'latest-human-stanza' $taskLatestRecords) $taskNewValues
    $taskPassed++

    $taskWrongRoles = @($taskOriginalRecord, (New-HumanRecord (Credential-Text $taskNewValues) 'assistant'),
        (New-HumanRecord (Credential-Text $taskNewValues) 'tool'), (New-HumanRecord (Credential-Text $taskNewValues) 'user' 'event_msg'))
    Assert-Complete (New-Fixture 'non-human-ignored' $taskWrongRoles) $taskOldValues
    $taskPassed++

    # An absent new password cannot borrow another SSH stanza or erase an old match.
    $taskMissingUpdate = $taskCommands.GPU1_PASSWORD + "`n" + $taskCommands.HPC_PASSWORD + ' 密码是 synthetic-hpc-old'
    Assert-Complete (New-Fixture 'missing-update-no-spill' @($taskOriginalRecord, (New-HumanRecord $taskMissingUpdate))) $taskOldValues
    $taskPassed++

    foreach ($taskMissing in $taskCommands.Keys) {
        Assert-Hold (New-Fixture ('missing-' + $taskMissing) @((New-HumanRecord (Credential-Text $taskOldValues $taskMissing))))
        $taskPassed++
    }

    foreach ($taskMarker in @('密码是', '密码也是', '密码：')) {
        $taskOtherStanzas = Credential-Text $taskOldValues 'GPU2_PASSWORD'
        $taskEmptyLabel = $taskOtherStanzas.Replace($taskCommands.GPU2_PASSWORD, ($taskCommands.GPU2_PASSWORD + ' ' + $taskMarker))
        Assert-Hold (New-Fixture ('empty-label-' + $taskPassed) @((New-HumanRecord $taskEmptyLabel)))
        $taskPassed++
    }

    foreach ($taskWrongCommand in @(
        $taskOriginalText.Replace('ssh -p 23035 erzhu419@', 'ssh -p 23036 erzhu419@'),
        $taskOriginalText.Replace('ssh -p 22916 erzhu419@', 'ssh -p 22916 otheruser@'),
        $taskOriginalText.Replace('ssh -p 24856 zhengliang@', 'ssh -p 24856 zhengliang01@')
    )) {
        Assert-Hold (New-Fixture ('wrong-endpoint-' + $taskPassed) @((New-HumanRecord $taskWrongCommand)))
        $taskPassed++
    }

    $taskBlocks = @($taskCommands.Keys | ForEach-Object { @{type='input_text'; text=($taskCommands[$_] + ' 密码是 ' + $taskOldValues[$_])} })
    $taskMultiBlockRecord = @{type='response_item'; payload=@{role='user'; content=$taskBlocks}} | ConvertTo-Json -Depth 8 -Compress
    Assert-Complete (New-Fixture 'human-text-blocks' @($taskMultiBlockRecord)) $taskOldValues
    $taskPassed++

    Write-Output "PASS: $taskPassed synthetic jump-chain credential cases"
    Write-Output "Synthetic fixtures retained: $taskFixtureDirectory"
} finally {
    Clear-TestEnvironment
}
