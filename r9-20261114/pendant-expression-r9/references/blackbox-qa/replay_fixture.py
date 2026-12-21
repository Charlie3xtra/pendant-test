"""Replay a saved fictional counterexample through the public API only."""
import argparse
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_blackbox as qa


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', required=True, type=Path)
    parser.add_argument('--fixture', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    root, own, output = args.target.resolve(), Path(__file__).resolve().parent, args.out.resolve()
    if not qa.under(output, own) or qa.under(output, root) or output.exists():
        parser.error('--out must be new and inside the QA directory')
    data = json.loads(args.fixture.read_text(encoding='utf-8'))
    if data['scope'] != qa.SCOPE or any(e.get('scope') != qa.SCOPE for e in data['events']):
        parser.error('fictional SYNTHETIC_ONLY events required')
    qa.READ_ROOTS = [root, Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()]
    before = qa.manifest(root)
    instance = qa.PublicAPI(qa.load_target(root))
    last = None
    for envelope in data['events']:
        last = instance.raw(envelope)
    state = instance.snap()
    failed = []
    for code in data['expect']['last_code_not_in']:
        if last['code'] == code:
            failed.append('last code unexpectedly ' + code)
    if state['cloud_commits'] != data['expect']['cloud_commits']:
        failed.append(f'cloud_commits={state["cloud_commits"]}, expected {data["expect"]["cloud_commits"]}')
    after = qa.manifest(root)
    result = {'scope': qa.SCOPE, 'fixture_id': data['id'], 'status': 'FAIL_SIMULATION_REPRODUCED' if failed else 'PASS_SIMULATION_REGRESSION', 'violations': failed, 'last_code': last['code'], 'cloud_commits': state['cloud_commits'], 'source_stable': before == after, 'denied_io_attempts': qa.DENIED_IO, 'steps': instance.steps}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: val for key, val in result.items() if key != 'steps'}, ensure_ascii=False))
    return 1 if failed or before != after else 0


if __name__ == '__main__':
    raise SystemExit(main())
