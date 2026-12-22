# Stream the same caller-supplied human JSONL source into temporary process env.
# Match each password only inside its own SSH stanza; this performs no SSH.
function Set-SensingJumpChainCredentials {
    param([Parameter(Mandatory = $true)][string]$Transcript)

    $taskCredentials = [ordered]@{
        GPU2_PASSWORD = $null
        GPU1_PASSWORD = $null
        LINUX311_PASSWORD = $null
        HPC_PASSWORD = $null
    }
    foreach ($taskName in $taskCredentials.Keys) {
        [Environment]::SetEnvironmentVariable($taskName, $null, 'Process')
    }
    $taskCommands = [ordered]@{
        GPU2_PASSWORD = '\Assh\s+-p\s+23035\s+erzhu419@tf290q6n\.zjz-service\.cn(?=$|[\s，。；:：])'
        GPU1_PASSWORD = '\Assh\s+-p\s+22916\s+erzhu419@tf290q6n\.zjz-service\.cn(?=$|[\s，。；:：])'
        LINUX311_PASSWORD = '\Assh\s+-p\s+24856\s+zhengliang@tf290q6n\.zjz-service\.cn(?=$|[\s，。；:：])'
        HPC_PASSWORD = '\Assh\s+zhengliang01@202\.197\.46\.16(?=$|[\s，。；:：])'
    }
    $taskStream = [IO.File]::Open(
        $Transcript, [IO.FileMode]::Open, [IO.FileAccess]::Read,
        [IO.FileShare]::ReadWrite
    )
    $taskReader = [IO.StreamReader]::new($taskStream, [Text.Encoding]::UTF8)
    try {
        while ($null -ne ($taskLine = $taskReader.ReadLine())) {
            if (-not ($taskLine.Contains('tf290q6n.zjz-service.cn') -or
                      $taskLine.Contains('202.197.46.16'))) { continue }
            try {
                $taskRecord = ConvertFrom-Json -InputObject $taskLine -ErrorAction Stop
            } catch { continue }
            if ($taskRecord.type -ne 'response_item' -or
                $taskRecord.payload.role -ne 'user') { continue }
            $taskHumanText = (@($taskRecord.payload.content |
                ForEach-Object { $_.text }) -join "`n")
            $taskStanzas = [regex]::Matches($taskHumanText, '(?s)\bssh\s+(?:(?!\bssh\s+).)*')
            foreach ($taskStanza in $taskStanzas) {
                foreach ($taskName in $taskCommands.Keys) {
                    if (-not [regex]::IsMatch($taskStanza.Value, $taskCommands[$taskName])) { continue }
                    $taskPasswordMatch = [regex]::Match($taskStanza.Value,
                        '密码(?>也是|是|[:：]|)\s*([^\s。；，]+)')
                    if ($taskPasswordMatch.Success) {
                        $taskCredentials[$taskName] = $taskPasswordMatch.Groups[1].Value
                    }
                }
            }
        }
    } finally {
        $taskReader.Dispose()
    }
    if (@($taskCredentials.Values | Where-Object { -not $_ }).Count -gt 0) {
        throw 'Current human-provided jump-chain credentials are incomplete; no SSH attempted'
    }
    foreach ($taskName in $taskCredentials.Keys) {
        [Environment]::SetEnvironmentVariable($taskName, $taskCredentials[$taskName], 'Process')
    }
}
