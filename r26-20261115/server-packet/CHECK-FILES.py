"""Read-only package and same-SUT final receipt preflight; never imports SUT."""
from pathlib import Path
import argparse,hashlib,json,zipfile
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--packet-root',type=Path,default=Path(__file__).resolve().parent);p.add_argument('--source-root',type=Path,required=True);a=p.parse_args()
    for line in (a.packet_root/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        digest,name=line.split('  ',1);assert sha(a.packet_root/name)==digest,name
    spec=json.loads((a.packet_root/'RUN-SPEC.json').read_text(encoding='utf-8'))
    archive=a.packet_root/spec['candidate']['file'];assert sha(archive)==spec['candidate']['sha256'],'CANDIDATE_SHA_MISMATCH'
    source=a.source_root.absolute()
    for part in (source,*source.parents):assert not (part.exists() and (part.is_symlink() or part.is_junction())),'SOURCE_LINK'
    source=source.resolve()
    for f in source.rglob('*'):assert not f.is_symlink() and not f.is_junction(),'SOURCE_TREE_LINK'
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None;names=z.namelist();assert len(names)==len(set(names))==825
        assert {p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()}==set(names),'SOURCE_FILE_SET'
        for name in names:
            f=source/name;assert source in f.resolve().parents and f.stat().st_nlink==1,'SOURCE_FILE_LINK'
            assert hashlib.sha256(z.read(name)).hexdigest()==sha(f),name
        manifest=z.read('SHA256SUMS.txt').decode().splitlines();assert len(manifest)==824
        for line in manifest:
            digest,name=line.split('  ',1);assert sha(source/name)==digest,name
    qa=spec['final_QA'];receipt=a.packet_root/qa['receipt_file']
    assert qa['verified_same_SUT'] and qa['SUT_sha256']==spec['candidate']['sha256'],'SAME_SUT_QA_GATE'
    assert sha(receipt)==qa['receipt_sha256'] and qa['SUT_sha256'] in receipt.read_text(encoding='utf-8'),'RECEIPT_PIN'
    print(json.dumps(dict(status='FILES_AND_FINAL_SAME_SUT_QA_READY_FOR_DSH',source_files=825,candidate_sha256=spec['candidate']['sha256'],QA_archive_sha256=qa['archive_sha256'],candidate_imported=False,server_execution=False,tests_executed=False)))
