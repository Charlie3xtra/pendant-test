"""Read-only delivery preflight. Never imports or executes candidate code."""
from pathlib import Path
import argparse,hashlib,json,zipfile

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source-root',type=Path,required=True);p.add_argument('--packet-root',type=Path,default=Path(__file__).resolve().parent);a=p.parse_args()
    spec=json.loads((a.packet_root/'RUN-SPEC.json').read_text(encoding='utf-8'))
    archive=a.packet_root/spec['candidate']['file'];assert sha(archive)==spec['candidate']['sha256'],'CANDIDATE_SHA_MISMATCH'
    raw=a.source_root.absolute()
    for part in (raw,*raw.parents):
        assert not (part.exists() and (part.is_symlink() or part.is_junction())),'SOURCE_LINK_NOT_ALLOWED'
    source=raw.resolve()
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None,'ZIP_CRC_FAILED';names=z.namelist();assert len(names)==753
        actual={v.relative_to(source).as_posix() for v in source.rglob('*') if v.is_file()}
        assert actual==set(names),'SOURCE_FILE_SET_MISMATCH'
        for name in names:
            file=source/name;assert source in file.resolve().parents and not file.is_symlink() and not file.is_junction() and file.stat().st_nlink==1,'SOURCE_FILE_LINK'
            assert hashlib.sha256(z.read(name)).hexdigest()==sha(file),name
        for row in z.read('SHA256SUMS.txt').decode().splitlines():
            h,name=row.split('  ',1);assert sha(source/name)==h,name
    qa=spec['final_QA'];receipt=a.packet_root/qa['receipt_file'];assert qa['verified_same_SUT'] and qa['SUT_sha256']==spec['candidate']['sha256'],'FINAL_QA_GATE_NOT_READY'
    assert sha(receipt)==qa['receipt_sha256'],'QA_RECEIPT_SHA_MISMATCH'
    print(json.dumps(dict(status='FILES_AND_FINAL_QA_READY_FOR_DSH_HANDOFF',source_files=753,candidate_sha256=spec['candidate']['sha256'],QA_archive_sha256=qa['archive_sha256'],candidate_imported=False,server_execution=False,tests_executed=False)))
