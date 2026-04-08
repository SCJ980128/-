$ErrorActionPreference = 'Stop'

$repoRoot = (git rev-parse --show-toplevel).Trim()
Set-Location -LiteralPath $repoRoot

$projectMain = git -c core.quotepath=false ls-files --full-name -- '*/backend/main.py' | Select-Object -First 1
if (-not $projectMain) {
    Write-Host '[check_quality] Unable to locate the Zhugecai project directory.'
    exit 1
}

$projectDir = $projectMain -replace '/backend/main\.py$', ''
$stagedFiles = @(git -c core.quotepath=false diff --cached --name-only --diff-filter=ACMR -- $projectDir | Where-Object { $_ -like '*.py' })

if ($stagedFiles.Count -eq 0) {
    Write-Host "[check_quality] No staged Python files under $projectDir. Skipping."
    exit 0
}

Write-Host "[check_quality] Running Python syntax checks for staged files under ${projectDir}:"

$failedFiles = [System.Collections.Generic.List[string]]::new()

foreach ($file in $stagedFiles) {
    Write-Host "  - $file"
    $output = & cmd.exe /d /c "python -m py_compile ""$file"" 2>&1"
    if ($LASTEXITCODE -ne 0) {
        $failedFiles.Add($file)
        if ($output) {
            $output | ForEach-Object { Write-Host $_ }
        }
    }
}

if ($failedFiles.Count -gt 0) {
    Write-Host ''
    Write-Host '[check_quality] Commit blocked. Syntax errors detected in:'
    $failedFiles | ForEach-Object { Write-Host $_ }
    exit 1
}

Write-Host '[check_quality] Passed.'
