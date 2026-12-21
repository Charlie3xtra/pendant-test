from pathlib import Path
import hashlib
R=Path(__file__).resolve().parent
for line in (R/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
    h,n=line.split('  ',1)
    assert hashlib.sha256((R/n).read_bytes()).hexdigest()==h,n
print('FILE_HASHES_ONLY_OK_NO_SUT_IMPORT_NO_TESTS')
