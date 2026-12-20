from pathlib import Path
import hashlib
root=Path(__file__).resolve().parent
files=[p for p in root.rglob('*') if p.is_file() and p.name!='SHA256SUMS']
with (root/'SHA256SUMS').open('w') as f:
 for p in sorted(files):
  f.write(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(root).as_posix()+'\n')
print(len(files),'files')
