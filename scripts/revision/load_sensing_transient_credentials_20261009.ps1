# Same human-provided JSONL source and matching rules as the original loader.
# Stream records instead of discarding everything before the last 128 MiB.
function Set-SensingTransientCredentials {
    param([Parameter(Mandatory = $true)][string]$Transcript)

    $taskGpuCredential = $null
    $taskHpcCredential = $null
    $taskStream = [IO.File]::Open(
        $Transcript, [IO.FileMode]::Open, [IO.FileAccess]::Read,
        [IO.FileShare]::ReadWrite
    )
    $taskReader = [IO.StreamReader]::new($taskStream, [Text.Encoding]::UTF8)
    try {
        while ($null -ne ($taskLine = $taskReader.ReadLine())) {
            if (-not ($taskLine.Contains('erzhu419@tf290q6n.zjz-service.cn') -or
                      $taskLine.Contains('zhengliang01@202.197.46.16'))) { continue }
            try {
                $taskRecord = ConvertFrom-Json -InputObject $taskLine -ErrorAction Stop
            } catch { continue }
            if ($taskRecord.type -ne 'response_item' -or
                $taskRecord.payload.role -ne 'user') { continue }
            $taskHumanText = (@($taskRecord.payload.content |
                ForEach-Object { $_.text }) -join "\n")
            $taskGpuMatch = [regex]::Match($taskHumanText,
                '(?s)ssh\s+-p\s+23035\s+erzhu419@tf290q6n\.zjz-service\.cn.*?密码(?:是|[:：])?\s*([^\s。；，]+)')
            $taskHpcMatch = [regex]::Match($taskHumanText,
                '(?s)ssh\s+zhengliang01@202\.197\.46\.16.*?密码(?:也是|是|[:：])?\s*([^\s。；，]+)')
            if ($taskGpuMatch.Success) { $taskGpuCredential = $taskGpuMatch.Groups[1].Value }
            if ($taskHpcMatch.Success) { $taskHpcCredential = $taskHpcMatch.Groups[1].Value }
        }
    } finally {
        $taskReader.Dispose()
    }
    if (-not $taskGpuCredential -or -not $taskHpcCredential) {
        Remove-Item Env:GPU2_PASSWORD -ErrorAction SilentlyContinue
        Remove-Item Env:HPC_PASSWORD -ErrorAction SilentlyContinue
        throw 'Current user-provided transient credentials could not be located; no SSH attempted'
    }
    $env:GPU2_PASSWORD = $taskGpuCredential
    $env:HPC_PASSWORD = $taskHpcCredential
}
