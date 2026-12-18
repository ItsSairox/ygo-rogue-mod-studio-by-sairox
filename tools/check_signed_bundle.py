"""Run with the launcher exe as Python (`YGO-Rogue-Launcher.exe tools/check_signed_bundle.py`): fails when the exe or
any DLL it unpacked carries no valid signature. Smart App Control blocks a signed exe that loads unsigned DLLs, so the
release must not ship one (Andi, 2026-12-17)."""
import os, subprocess, sys

folder = getattr(sys, '_MEIPASS', None)
if not folder:
    sys.exit('not running inside the one-file exe')
ps = ("$f = @(Get-Item -LiteralPath $env:YGO_EXE) + @(Get-ChildItem -LiteralPath $env:YGO_BUNDLE -Recurse -File "
      "-Include *.dll,*.pyd,*.exe); $f | Get-AuthenticodeSignature | Where-Object Status -ne 'Valid' | "
      "ForEach-Object { $_.Path + ' (' + $_.Status + ')' }; 'checked ' + $f.Count")
env = dict(os.environ, YGO_EXE=sys.executable, YGO_BUNDLE=folder)
out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, env=env)
lines = [l for l in out.stdout.splitlines() if l.strip()]
print('\n'.join(lines))
if out.returncode or len(lines) != 1 or not lines[0].startswith('checked '):
    print(out.stderr)
    sys.exit('unsigned files in the launcher exe')
