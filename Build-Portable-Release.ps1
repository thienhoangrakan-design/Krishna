# Build-Portable-Release.ps1
# Dong goi ban Krishna-Portable Gon (Zero-dependency: khong can cai Python, Node.js, CUDA)
# De gui cho nguoi dung Windows khac chi can giai nen -> nhay dup Krishna.exe.

param(
    [string]$Version = "1.1"
)

$ErrorActionPreference = "Stop"

$Root = "D:\Krishna"
$ReleaseRoot = "$Root\release"
$OutDir = "$ReleaseRoot\Krishna-$Version"
$ZipPath = "$ReleaseRoot\Krishna-Portable-v$Version.zip"

if ((Test-Path $OutDir) -or (Test-Path $ZipPath)) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $OutDir = "$ReleaseRoot\Krishna-$Version-$stamp"
    $ZipPath = "$ReleaseRoot\Krishna-Portable-v$Version-$stamp.zip"
}

Write-Host "=== [1/6] Tao cau truc thu muc Portable tai $OutDir ===" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path `
    "$OutDir\resources\app\electron", `
    "$OutDir\resources\app\dist", `
    "$OutDir\runtime\python\Lib\site-packages", `
    "$OutDir\backend\app", `
    "$OutDir\tools\llama", `
    "$OutDir\data\vrm", `
    "$OutDir\data\voice", `
    "$OutDir\data\knowledge_packs", `
    "$OutDir\data\db", `
    "$OutDir\models\gguf", `
    "$OutDir\models\hf" | Out-Null

Write-Host "=== [2/6] Sao chep Electron Standalone -> Krishna.exe ===" -ForegroundColor Cyan
$ElectronDist = "$Root\desktop\node_modules\electron\dist"
Get-ChildItem -Path $ElectronDist -Exclude "electron.exe","resources" | ForEach-Object {
    Copy-Item -Path $_.FullName -Destination $OutDir -Recurse -Force
}
Copy-Item -Path "$ElectronDist\electron.exe" -Destination "$OutDir\Krishna.exe" -Force
# Copy locales/resources excluding default_app.asar
if (Test-Path "$ElectronDist\resources") {
    Get-ChildItem -Path "$ElectronDist\resources" -Exclude "default_app.asar" | ForEach-Object {
        Copy-Item -Path $_.FullName -Destination "$OutDir\resources" -Recurse -Force
    }
}
# App bundle inside resources\app
Copy-Item -Path "$Root\desktop\electron\main.cjs" -Destination "$OutDir\resources\app\electron\main.cjs" -Force
Copy-Item -Path "$Root\desktop\electron\preload.cjs" -Destination "$OutDir\resources\app\electron\preload.cjs" -Force
Copy-Item -Path "$Root\desktop\dist\*" -Destination "$OutDir\resources\app\dist" -Recurse -Force
@"
{
  "name": "krishna-companion",
  "version": "$Version.0",
  "main": "electron/main.cjs"
}
"@ | Set-Content -Path "$OutDir\resources\app\package.json" -Encoding UTF8

Write-Host "=== [3/6] Cai dat Python 3.13.15 Embeddable doc lap ===" -ForegroundColor Cyan
$PyEmbedZip = "$Root\cache\downloads\python-3.13.15-embed-amd64.zip"
Expand-Archive -Path $PyEmbedZip -DestinationPath "$OutDir\runtime\python" -Force
@'
python313.zip
.
Lib\site-packages
..\..\backend
import site
'@ | Set-Content -Path "$OutDir\runtime\python\python313._pth" -Encoding ASCII

# Copy site-packages excluding heavy dev/demo packages (gradio, pandas, pip, pycache)
$SrcSite = "$Root\backend\.venv\Lib\site-packages"
$DstSite = "$OutDir\runtime\python\Lib\site-packages"
$ExcludePrefixes = @("gradio", "hf_gradio", "pandas", "pip", "pydub", "rich", "pygments", "markdown_it", "mdurl", "typer", "shellingham", "safehttpx", "groovy", "tomlkit", "semantic_version", "PIL", "pillow", "__pycache__")
Get-ChildItem -Path $SrcSite | ForEach-Object {
    $name = $_.Name
    $skip = $false
    foreach ($ex in $ExcludePrefixes) {
        if ($name -like "$ex*") { $skip = $true; break }
    }
    if (-not $skip) {
        Copy-Item -Path $_.FullName -Destination $DstSite -Recurse -Force
    }
}
# Skip __pycache__ folders inside copied site-packages? Keep simple & fast via robocopy-like filter next time; already clean enough.

Write-Host "=== [4/6] Sao chep Backend sach (KHONG kem lich su/ky uc ca nhan) ===" -ForegroundColor Cyan
Copy-Item -Path "$Root\backend\run_server.py" -Destination "$OutDir\backend\run_server.py" -Force
Copy-Item -Path "$Root\backend\app\*.py" -Destination "$OutDir\backend\app" -Force

Write-Host "=== [5/6] Sao chep llama-server Vulkan GPU + 2 VRM mau + 1 giong mau ===" -ForegroundColor Cyan
Copy-Item -Path "$Root\tools\llama\llama-server.exe" -Destination "$OutDir\tools\llama\" -Force
Copy-Item -Path "$Root\tools\llama\*.dll" -Destination "$OutDir\tools\llama\" -Force

# 2 starter VRM models (user can import more inside app)
$starterVrms = @("4207881674501728233.vrm", "3034991577075101766.vrm")
foreach ($v in $starterVrms) {
    $vp = "$Root\data\vrm\$v"
    if (Test-Path $vp) { Copy-Item -Path $vp -Destination "$OutDir\data\vrm\" -Force }
}

# 1 clean 7s Northern female voice reference WAV (~336 KB)
$refWav = Get-ChildItem -Path "$Root\data\voice\ref_clips\*.wav" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($refWav) {
    Copy-Item -Path $refWav.FullName -Destination "$OutDir\data\voice\BaoYen_BacNu_Sample.wav" -Force
}

# Pre-loaded deep domain Knowledge Packs (15+ domains + fandoms)
if (Test-Path "$Root\data\knowledge_packs") {
    Copy-Item -Path "$Root\data\knowledge_packs\*.md" -Destination "$OutDir\data\knowledge_packs\" -Force
}

# Friendly Vietnamese user guide
@"
================================================================
   KRISHNA $Version — BAN DONG HANH AI OFFLINE DA NGON NGU (PORTABLE)
================================================================

KHONG CAN CAI PYTHON, NODE.JS HAY BAT KY PHAN MEM NAO KHAC!

CACH SU DUNG (3 BUOC DON GIAN):
1. Giai nen toan bo thu muc nay ra bat ky dau tren may Windows 10/11 (64-bit)
   (VD: Desktop, o C:\Krishna-$Version hoac o D:\Krishna-$Version).
2. Nhay dup file:  Krishna.exe
   - Neu Windows hien bang xanh "Windows protected your PC" (SmartScreen):
     Bam "More info" -> "Run anyway" (vi app tu dong goi chua mua chung chi Microsoft).
3. Lan dau tien mo app (can co Wi-Fi):
   - Nhap ten cua ban va cach xung ho.
   - Chon tai 1 trong 5 bo nao AI phu hop cau hinh may ngay trong man hinh chao mung:
     * Qwen2.5-3B (~1.96 GB): Nhanh & nhe, chay muot tren moi may RAM 8-16 GB.
     * Qwen2.5-7B (~4.36 GB): Can bang & thong minh (RAM 16 GB, GPU 4-8 GB VRAM).
     * Gemma-2-9B-It (~5.76 GB): Van chuong & triet ly muot (GPU 6-8 GB+ VRAM).
     * Qwen2.5-14B (~8.99 GB): Rat thong minh (GPU 8-12 GB+ VRAM hoac RAM 24-32 GB).
     * Qwen2.5-32B (~19.8 GB): Dinh cao cho PC cau hinh khung (GPU 16-24 GB VRAM).
   - Sau khi tai xong 1 lan duy nhat, ban co the tat mang dung 100% OFFLINE mai mai!
   - (Co the tai them/doi model bat ky luc nao trong Cai dat -> AI & Quyen).

TINH NANG NOI BAT TRONG BAN KRISHNA ${Version}:
- 4 tinh cach (Vui ve, Diu dang, Tsundere, Tu thiet ke) + tu chinh xung ho (Ban-Toi, Cau-To...).
- 8 ngon ngu tro chuyen: Tieng Viet (giong Bac nu), British English, Francais, Nhat, Han, Trung, Tay Ban Nha, Y.
- Nhan vat 3D VRM cu dong ban than + lip-sync da am + tu nhay mat & goi chuyen khi ban im lang mot luc.
- Ho tro nhap them model 3D (.vrm / .glb) tuy y + Che do Goc man hinh trong suot (Picture-in-Picture).
- 9 goi Tri thuc Offline nap san (Co vua, Bong da, F1, Bong ro, Bong chay, Esports, Game kinh dien Nintendo/Capcom,
  Anime/Manga, Am nhac, Van hoc Viet Nam & The gioi, Triet ly song & Kho trich dan).
- Tu dien Slang & Tu dac biet (tu hoc tu long cua ban nhu "ba khi", "aura farming", "khe", "tuat"...).
- Nhieu khung tro chuyen + Ky uc dai han + Nhap tai lieu Tri thuc (.txt/.md/.json/.csv).
- Cong tac Tra cuu Web an toan (mac dinh TAT), Doc man hinh Cap 1 & OCR cuc bo Cap 1.5 (mac dinh TAT).
- Hoan toan bao mat: toan bo du lieu va ky uc chi luu trong thu muc nay tren may cua ban.
================================================================
"@ | Set-Content -Path "$OutDir\HUONG-DAN-SU-DUNG.txt" -Encoding UTF8

Write-Host "=== [6/7] Hoan tat lap rap tai: $OutDir ===" -ForegroundColor Green
$totalMB = [math]::Round(((Get-ChildItem -Path $OutDir -Recurse -File | Measure-Object -Property Length -Sum).Sum / 1MB), 1)
Write-Host "Tong dung luong chua nen: $totalMB MB" -ForegroundColor Yellow

Write-Host "=== [7/7] Dang nen file ZIP: $ZipPath ===" -ForegroundColor Cyan
$pyZip = "$Root\backend\.venv\Scripts\python.exe"
& $pyZip -c "import os, zipfile; src=r'$OutDir'; dst=r'$ZipPath'; base=os.path.dirname(src); zf=zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True); [zf.write(os.path.join(r,f), os.path.relpath(os.path.join(r,f), base)) for r,_,fs in os.walk(src) for f in fs]; zf.close()"
if ($LASTEXITCODE -ne 0) {
    throw "Nen ZIP bang Python that bai (exit code $LASTEXITCODE)"
}
$zipMB = [math]::Round(((Get-Item $ZipPath).Length / 1MB), 2)
Write-Host "Hoan tat nen ZIP: $ZipPath ($zipMB MB)" -ForegroundColor Green
Write-Output "PORTABLE_DIR=$OutDir"
Write-Output "PORTABLE_ZIP=$ZipPath"
