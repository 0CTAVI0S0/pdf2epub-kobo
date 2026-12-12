# Build Windows executable (PyInstaller, onedir) with bundled tessdata for OCR.
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$buildDir = Join-Path $repoRoot "build\tessdata"
New-Item -ItemType Directory -Force -Path $buildDir | Out-Null

# eng.traineddata: desde instalacion local de Tesseract o desde tessdata_fast (no copiar si ya existe)
$engDst = Join-Path $buildDir "eng.traineddata"
if (-not (Test-Path $engDst)) {
    $engCandidates = @(
        (Join-Path $env:ProgramFiles "Tesseract-OCR\tessdata\eng.traineddata"),
        (Join-Path ${env:ProgramFiles(x86)} "Tesseract-OCR\tessdata\eng.traineddata")
    )
    $engFound = $false
    foreach ($c in $engCandidates) {
        if ($c -and (Test-Path $c)) {
            Copy-Item $c $engDst -Force
            $engFound = $true
            break
        }
    }
    if (-not $engFound) {
        Invoke-WebRequest -Uri "https://github.com/tesseract-ocr/tessdata_fast/raw/main/eng.traineddata" -OutFile $engDst -UseBasicParsing
    }
}

# spa.traineddata: no viene en Chocolatey, se descarga de tessdata_fast
$spaDst = Join-Path $buildDir "spa.traineddata"
if (-not (Test-Path $spaDst)) {
    Invoke-WebRequest -Uri "https://github.com/tesseract-ocr/tessdata_fast/raw/main/spa.traineddata" -OutFile $spaDst -UseBasicParsing
}

$env:TESSDATA_BUNDLE_DIR = $buildDir

$prevEAP = $ErrorActionPreference
$ErrorActionPreference = "Continue"
python -m pip install -r (Join-Path $repoRoot "requirements.txt") pyinstaller 2>&1 | ForEach-Object { $_.ToString() }
$pipExit = $LASTEXITCODE
python -m PyInstaller --noconfirm (Join-Path $repoRoot "pdf2epub.spec") 2>&1 | ForEach-Object { $_.ToString() }
$pyiExit = $LASTEXITCODE
$ErrorActionPreference = $prevEAP
if ($pipExit -ne 0) { exit $pipExit }
if ($pyiExit -ne 0) { exit $pyiExit }

$distDir = Join-Path $repoRoot "dist\pdf2epub-kobo"
$zipPath = Join-Path $repoRoot "dist\pdf2epub-kobo-windows.zip"
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
Compress-Archive -Path $distDir -DestinationPath $zipPath
Write-Host "Listo: $zipPath"
exit 0
