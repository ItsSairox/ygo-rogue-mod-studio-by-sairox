"""Run from the installed game directory. Tests a >256 MiB expanded mod."""
import tempfile, subprocess, shutil, zipfile
from pathlib import Path
import native as n
import launcher as l
from archive_limits import MAX_BYTES, MAX_FILES, check_limits

def main():
 assert n.MAX==l.MAX==MAX_BYTES==1024**3
 for args in [(MAX_FILES+1,0),(1,MAX_BYTES+1),(1,0,MAX_BYTES+1)]:
  try:check_limits(*args)
  except ValueError:pass
  else:raise AssertionError('limit not enforced')
 with tempfile.TemporaryDirectory() as td:
  root=Path(td); p=root/'project';n.new_project(p,'Large archive test')
  assets=p/'assets';assets.mkdir();chunk=b'\0'*(1024*1024)
  for i in range(270): (assets/f'{i}.bin').write_bytes(chunk)
  archive=n.export(p,root/'large.ygomod')
  with zipfile.ZipFile(archive) as z: assert sum(x.file_size for x in z.infolist())>256*1024**2
  rows=n.zip_entries(archive);assert len(rows)==271;del rows
  print('PASS: actual 270 MiB expanded project export and re-import; file count and new size boundaries')
  if not shutil.which('node'):print('SKIP: JavaScript tests need Node.js');return
  for name in ('mod-zip.js','mod-store.js','mod-loader.js','mod-folder.js','mod-format.js','mod-merge.js','mobile.js','engine.js'):
   js=l.transform(name,(l.WEB/name).read_text(encoding='utf8')); dest=root/name.replace('.js','.mjs');dest.write_text(js,encoding='utf8');subprocess.run(['node','--check',str(dest)],check=True)
  script=root/'test.mjs';script.write_text('''import fs from 'node:fs'; import assert from 'node:assert/strict';
import {readZip,MAX_MOD_BYTES} from './mod-zip.mjs';
assert.equal(MAX_MOD_BYTES,1024**3);
const files=await readZip(fs.readFileSync(process.argv[2]));
assert.equal(files.size,271);assert.equal(files.get('assets/269.bin').length,1024**2);
console.log('PASS: actual native browser ZIP reader accepts 270 MiB expanded archive');
''')
  subprocess.run(['node',str(script),str(archive)],check=True)
  # Test storage format conversions without requiring a browser IndexedDB backend.
  store=root/'mod-store.mjs'
  with store.open('a',encoding='utf8') as f:f.write('\nexport {forStorage,restore};\n')
  st=root/'storage-test.mjs';st.write_text("""import assert from 'node:assert/strict';
import {forStorage,restore} from './mod-store.mjs';
const bytes=new Uint8Array(65*1024*1024);bytes[12]=42;
const original={files:new Map([['assets/test.bin',bytes]])};
const stored=forStorage(original);
assert.ok(stored.files.get('assets/test.bin') instanceof Blob);
assert.ok(original.files.get('assets/test.bin') instanceof Uint8Array);
assert.equal((await restore(stored)).files.get('assets/test.bin')[12],42);
const tiny={files:new Map([['tiny',new Uint8Array(5)]])};assert.equal(forStorage(tiny),tiny);
console.log('PASS: large-record Blob conversion and restoration; small records unchanged');
""")
  subprocess.run(['node',str(st)],check=True)
  print('PASS: syntax of all transformed game modules')
if __name__=='__main__':main()
