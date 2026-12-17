# PowerShell 7. Pass STEP contents through stdin, never through command-line arguments.
param(
    [Parameter(Mandatory)][string]$Session,
    [Parameter(Mandatory)][string]$Designator,
    [Parameter(Mandatory)][string[]]$Shell,
    [Parameter(Mandatory)][string]$Rules,
    [Parameter(Mandatory)][string]$Alignment,
    [string]$PcbId,
    [string]$Cli = "$env:LOCALAPPDATA\Programs\lceda-pro\lceda-pro.exe",
    [switch]$ValidateInput,
    [switch]$IncludeScene,
    [switch]$TestBuild
)
$ErrorActionPreference = 'Stop'
$config = Get-Content -Raw -LiteralPath $Rules | ConvertFrom-Json
$matchesForRef = @($config.checks | Where-Object { $_.designator -ceq $Designator })
if ($matchesForRef.Count -ne 1) { throw 'Expected one rule for the requested designator' }
$total = 0
$inputs = @(foreach ($path in $Shell) {
    $file = Get-Item -LiteralPath $path
    $total += $file.Length
    if ($file.Extension -notin '.step','.stp' -or !$file.Length -or $total -gt 16MB) {
        throw 'Expected non-empty STEP/STP files up to 16 MiB combined'
    }
    $file
})
$files = @(foreach ($file in $inputs) {
    if ($total -gt 512KB) {
        @{name=$file.Name; path=$file.FullName; size=$file.Length}
    } else {
        @{name=$file.Name; base64=[Convert]::ToBase64String([IO.File]::ReadAllBytes($file.FullName))}
    }
})
$inputData = @{
    rule=$matchesForRef[0]
    alignment=(Get-Content -LiteralPath $Alignment -Raw | ConvertFrom-Json)
    files=$files
}
if ($PcbId) { $inputData.pcbId = $PcbId }
if ($IncludeScene) { $inputData.includeScene = $true }
$json = $inputData | ConvertTo-Json -Depth 32 -Compress -EscapeHandling EscapeNonAscii
$body = Get-Content -Raw -LiteralPath "$PSScriptRoot/extension/probe/check-cli.js"
$script = "const request = JSON.parse(" + (ConvertTo-Json -InputObject $json -Compress) + ");`n" +
          "const validateOnly = " + $ValidateInput.IsPresent.ToString().ToLowerInvariant() + ";`n"
if ($TestBuild) {
    # Only for testing a trusted local build, in a dedicated hidden session.
    $archive = [IO.Compression.ZipFile]::OpenRead("$PSScriptRoot/artifacts/plugin/clearance-step.eext")
    try {
        $reader = [IO.StreamReader]::new($archive.GetEntry('dist/index.js').Open())
        try { $entry = $reader.ReadToEnd() } finally { $reader.Dispose() }
        $asset = $archive.GetEntry('assets/occt.wasm')
        $wasm = "$PSScriptRoot/artifacts/plugin/occt-$([guid]::NewGuid()).wasm"
        [IO.Compression.ZipFileExtensions]::ExtractToFile($asset, $wasm)
    } finally { $archive.Dispose() }
    $adapter = Get-Content -Raw -LiteralPath "$PSScriptRoot/extension/probe/test-build.js"
    $script += "const wasmPath = " + (ConvertTo-Json -InputObject $wasm -Compress) + ";`n"
    $script += $adapter.Replace('/* PACKAGE_ENTRY */', $entry).Replace('/* COMMAND */', $body)
} else {
    $script += "const namespace = 'clearance';`n" + $body
}
$start = [Diagnostics.ProcessStartInfo]::new($Cli)
$start.UseShellExecute = $false
$start.CreateNoWindow = $true
$start.RedirectStandardInput = $true
$start.RedirectStandardOutput = $true
$start.StandardOutputEncoding = $start.StandardInputEncoding = [Text.UTF8Encoding]::new($false)
foreach ($arg in @('invoke','--session',$Session,'--code-file','-','--timeout','90000')) {
    $start.ArgumentList.Add($arg)
}
$process = $null
try {
    if ([Text.Encoding]::UTF8.GetByteCount($script) -gt 1MB) { throw 'CLI script exceeds 1 MiB' }
    $process = [Diagnostics.Process]::Start($start)
    $output = $process.StandardOutput.ReadToEndAsync()
    $process.StandardInput.Write($script)
    $process.StandardInput.Close()
    if (!$process.WaitForExit(105000)) { throw 'EDA CLI timed out' }
    $response = $output.GetAwaiter().GetResult()
    $response
    $parsed = $response | ConvertFrom-Json
    if ($process.ExitCode -or !$parsed.ok -or !$parsed.value.ok) { exit 1 }
} finally {
    if ($process) { $process.Dispose() }
    if ($TestBuild) { [IO.File]::Delete($wasm) }
}
