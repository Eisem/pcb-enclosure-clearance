# PowerShell 7. Pass STEP contents through stdin, never through command-line arguments.
param(
    [Parameter(Mandatory)][string]$Session,
    [Parameter(Mandatory)][string]$Designator,
    [Parameter(Mandatory)][string[]]$Shell,
    [Parameter(Mandatory)][string]$Rules,
    [Parameter(Mandatory)][string]$Alignment,
    [string]$PcbId,
    [string]$Cli = "$env:LOCALAPPDATA\Programs\lceda-pro\lceda-pro.exe",
    [switch]$ValidateInput
)
$ErrorActionPreference = 'Stop'
$config = Get-Content -Raw -LiteralPath $Rules | ConvertFrom-Json
$matchesForRef = @($config.checks | Where-Object { $_.designator -ceq $Designator })
if ($matchesForRef.Count -ne 1) { throw 'Expected one rule for the requested designator' }
$total = 0
$files = @(foreach ($path in $Shell) {
    $file = Get-Item -LiteralPath $path
    $total += $file.Length
    if ($file.Extension -notin '.step','.stp' -or !$file.Length -or $total -gt 16MB) {
        throw 'Expected non-empty STEP/STP files up to 16 MiB combined'
    }
    @{name=$file.Name; base64=[Convert]::ToBase64String([IO.File]::ReadAllBytes($file.FullName))}
})
$inputData = @{
    rule=$matchesForRef[0]
    alignment=(Get-Content -LiteralPath $Alignment -Raw | ConvertFrom-Json)
    files=$files
}
if ($PcbId) { $inputData.pcbId = $PcbId }
$json = $inputData | ConvertTo-Json -Depth 32 -Compress -EscapeHandling EscapeNonAscii
$body = Get-Content -Raw -LiteralPath "$PSScriptRoot/extension/probe/check-cli.js"
$script = "const request = JSON.parse(" + (ConvertTo-Json -InputObject $json -Compress) + ");`n" +
          "const validateOnly = " + $ValidateInput.IsPresent.ToString().ToLowerInvariant() + ";`n" + $body
$start = [Diagnostics.ProcessStartInfo]::new($Cli)
$start.UseShellExecute = $false
$start.CreateNoWindow = $true
$start.RedirectStandardInput = $true
$start.RedirectStandardOutput = $true
$start.StandardOutputEncoding = $start.StandardInputEncoding = [Text.UTF8Encoding]::new($false)
foreach ($arg in @('invoke','--session',$Session,'--code-file','-','--timeout','90000')) {
    $start.ArgumentList.Add($arg)
}
$process = [Diagnostics.Process]::Start($start)
try {
    $output = $process.StandardOutput.ReadToEndAsync()
    $process.StandardInput.Write($script)
    $process.StandardInput.Close()
    if (!$process.WaitForExit(105000)) { throw 'EDA CLI timed out' }
    $response = $output.GetAwaiter().GetResult()
    $response
    $parsed = $response | ConvertFrom-Json
    if ($process.ExitCode -or !$parsed.ok -or !$parsed.value.ok) { exit 1 }
} finally {
    $process.Dispose()
}
