# Signs Windows binaries with the Certum certificate that the "Certum login" step of the release workflow loaded
# (Andi, 2026-12-17: Smart App Control blocks the unsigned launcher). Smart App Control also checks every DLL a program
# loads, and the one-file exe unpacks Python's and Pillow's DLLs into a temp folder, so those must be signed too.
#
#   sign_windows.ps1 -Python          every unsigned .dll/.pyd of this Python and its site-packages (before PyInstaller)
#   sign_windows.ps1 file.exe ...     these files
#
# Needs CERTUM_SIGNTOOL_PATH and CERTUM_CERT_THUMBPRINT (set by the login step). Files that already carry a valid
# signature (Python's own, Microsoft's runtime) are left as they are.
param([switch]$Python, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Files)
$ErrorActionPreference = 'Stop'
if (-not $env:CERTUM_SIGNTOOL_PATH -or -not $env:CERTUM_CERT_THUMBPRINT) { throw 'Certum login missing (CERTUM_SIGNTOOL_PATH / CERTUM_CERT_THUMBPRINT)' }

$targets = [System.Collections.Generic.List[string]]::new()
if ($Python) {
  $roots = (python -c "import sys, site; print('\n'.join({sys.base_prefix, sys.prefix, *site.getsitepackages(), site.getusersitepackages()}))") -split "`n" |
    ForEach-Object { $_.Trim() } | Where-Object { $_ -and (Test-Path $_) }
  foreach ($root in $roots) {
    foreach ($f in Get-ChildItem -Path $root -Recurse -File -Include *.dll, *.pyd -ErrorAction SilentlyContinue) {
      if (-not $targets.Contains($f.FullName)) { $targets.Add($f.FullName) }
    }
  }
}
foreach ($f in @($Files)) { if ($f) { $targets.Add((Resolve-Path $f).Path) } }
if ($targets.Count -eq 0) { throw 'nothing to sign' }

$unsigned = @($targets | Where-Object { (Get-AuthenticodeSignature -FilePath $_).Status -ne 'Valid' })
Write-Host "$($targets.Count) files, $($unsigned.Count) to sign"
# signtool takes many files at once; a few dozen per call keeps the command line short
for ($i = 0; $i -lt $unsigned.Count; $i += 40) {
  $batch = $unsigned[$i..([Math]::Min($i + 39, $unsigned.Count - 1))]
  & $env:CERTUM_SIGNTOOL_PATH sign /sha1 $env:CERTUM_CERT_THUMBPRINT /tr http://time.certum.pl /td SHA256 /fd SHA256 $batch
  if ($LASTEXITCODE) { throw "signtool failed ($LASTEXITCODE)" }
}
$bad = @($targets | Where-Object { (Get-AuthenticodeSignature -FilePath $_).Status -ne 'Valid' })
if ($bad.Count) { throw "still unsigned: $($bad -join ', ')" }
Write-Host 'All signed.'
