$pemsTranscript = 'C:\Users\Liang\.codex\sessions\2026\08\28\rollout-2026-08-28T10-32-10-01a04635-cc52-7c42-8892-024938f85ce6.jsonl'
$pemsStream = [IO.File]::Open($pemsTranscript, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
try {
 $pemsTailSize = [int][Math]::Min(134217728, $pemsStream.Length)
 $pemsBuffer = New-Object byte[] $pemsTailSize
 [void]$pemsStream.Seek(-$pemsTailSize, [IO.SeekOrigin]::End)
 [void]$pemsStream.Read($pemsBuffer, 0, $pemsTailSize)
} finally { $pemsStream.Dispose() }
$pemsGpuCredential = $null
$pemsHpcCredential = $null
foreach ($pemsLine in ([Text.Encoding]::UTF8.GetString($pemsBuffer) -split "\r?\n")) {
 if (-not ($pemsLine.Contains('erzhu419@tf290q6n.zjz-service.cn') -or $pemsLine.Contains('zhengliang01@202.197.46.16'))) { continue }
 try { $pemsRecord = ConvertFrom-Json -InputObject $pemsLine -ErrorAction Stop } catch { continue }
 if ($pemsRecord.type -ne 'response_item' -or $pemsRecord.payload.role -ne 'user') { continue }
 $pemsHumanText = (@($pemsRecord.payload.content | ForEach-Object { $_.text }) -join "\n")
 $pemsGpuMatch = [regex]::Match($pemsHumanText, '(?s)ssh\s+-p\s+23035\s+erzhu419@tf290q6n\.zjz-service\.cn.*?密码(?:是|[:：])?\s*([^\s。；，]+)')
 $pemsHpcMatch = [regex]::Match($pemsHumanText, '(?s)ssh\s+zhengliang01@202\.197\.46\.16.*?密码(?:也是|是|[:：])?\s*([^\s。；，]+)')
 if ($pemsGpuMatch.Success) { $pemsGpuCredential = $pemsGpuMatch.Groups[1].Value }
 if ($pemsHpcMatch.Success) { $pemsHpcCredential = $pemsHpcMatch.Groups[1].Value }
}
if (-not $pemsGpuCredential -or -not $pemsHpcCredential) { throw 'Current user-provided transient credentials could not be located; no SSH attempted' }
$env:GPU2_PASSWORD = $pemsGpuCredential
$env:HPC_PASSWORD = $pemsHpcCredential
$pemsGpuCredential = $null
$pemsHpcCredential = $null

