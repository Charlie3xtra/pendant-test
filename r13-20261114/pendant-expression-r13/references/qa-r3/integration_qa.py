"""Independent r3 integration review; no build/all invocation or shared writes."""
import argparse
import copy
import datetime as dt
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import platform
import sys
import zipfile
sys.dont_write_bytecode = True
OWN = Path(__file__).resolve().parent
sys.path.insert(0, str(OWN / 'support'))
import qa_blackbox as qa


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def all_hashes(root):
    return {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.elements = []
        self.scripts = []
        self.styles = []
        self.script = None
        self.style = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        self.elements.append({'tag': tag, 'attrs': attr})
        if tag == 'script':
            self.script = {'attrs': attr, 'text': ''}
            self.scripts.append(self.script)
        if tag == 'style':
            self.style = {'attrs': attr, 'text': ''}
            self.styles.append(self.style)

    def handle_endtag(self, tag):
        if tag == 'script': self.script = None
        if tag == 'style': self.style = None

    def handle_data(self, text):
        if self.script is not None: self.script['text'] += text
        elif self.style is not None: self.style['text'] += text
        else: self.text.append(text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    target, out = args.target.resolve(), args.out.resolve()
    if not qa.under(out, OWN) or qa.under(out, target) or out.exists():
        parser.error('new output directory inside QA v3 required')
    out.mkdir(parents=True)
    before = all_hashes(target)
    qa.READ_ROOTS = [target, Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()]
    baseline_factory = qa.load_target(target)
    spec = importlib.util.spec_from_file_location('qa_integration_r3', target / 'integration_candidate.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    with qa.guarded(): spec.loader.exec_module(module)
    candidate_factory = module.IntegrationCandidate
    logs = []

    class Twin:
        def __init__(self):
            self.baseline = baseline_factory()
            self.candidate = candidate_factory()
            self.steps = []

        def dispatch(self, event):
            b = self.baseline.dispatch(copy.deepcopy(event))
            c = self.candidate.dispatch(copy.deepcopy(event))
            qa.equal(c, b, 'candidate canonical public output')
            qa.equal(canonical_bytes(c), canonical_bytes(b), 'candidate output serialized bytes')
            qa.equal(self.candidate.snapshot(), self.baseline.snapshot(), 'candidate business snapshot')
            self.steps.append({'event': copy.deepcopy(event), 'code': c['code'], 'output_sha256': sha(canonical_bytes(c))})
            return c

        def snapshot(self):
            b, c = self.baseline.snapshot(), self.candidate.snapshot()
            qa.equal(c, b, 'candidate snapshot independent of audit')
            return c

    selected = ['BX41', 'BX13', 'BX17', 'BX21', 'BX23', 'BX40']
    for ident in selected:
        entry = next(r for r in qa.CASES if r['id'] == ident)
        q = None
        try:
            q = qa.PublicAPI(Twin)
            entry['fn'](q)
            status, reason = 'PASS_PUBLIC_API', 'canonical outputs and serialized bytes equal after every input'
        except Exception as exc:
            status, reason = 'FAIL_PUBLIC_API', f'{type(exc).__name__}: {exc}'
        logs.append({'id': ident, 'title': entry['title'], 'status': status, 'reason': reason, 'events': q.sim.steps if q else []})

    # Replay only public recorded event inputs, independently regenerate both engines.
    source_stories = json.loads((target / 'evidence/scenario-traces.json').read_text(encoding='utf-8'))
    supplied = json.loads((target / 'evidence/integration-candidate.json').read_text(encoding='utf-8'))
    replay = []
    for story in source_stories:
        twin = Twin()
        expected_story = next(s for s in supplied['stories'] if s['name'] == story['name'])
        projections_match = True
        with qa.guarded():
            for index, source in enumerate(story['trace']):
                row = twin.dispatch(source['event'])
                qa.equal(row, source, 'regenerated baseline vs recorded canonical fixture')
                qa.equal(twin.candidate.projection(), expected_story['frames'][index]['view'], 'published projection vs regenerated business state')
            qa.equal(twin.snapshot(), story['final'], 'regenerated final state')
        replay.append({'name': story['name'], 'events': len(twin.steps), 'status': 'PASS', 'projection_match': projections_match, 'event_digests': twin.steps})

    # Compare malformed public inputs: current baseline acceptance versus adapter boundary.
    type_probes = []
    for value in [1, 0, None, 'false', [], {}, True, False]:
        b, c = baseline_factory(), candidate_factory()
        e = {'scope': qa.SCOPE, 'protocol_version': qa.PROTOCOL, 'actor': qa.A, 'kind': 'network', 'online': value}
        observed = []
        for instance in (b, c):
            try:
                with qa.guarded(): result = instance.dispatch(copy.deepcopy(e))
                observed.append({'returned': result['code']})
            except Exception as exc:
                observed.append({'exception': type(exc).__name__, 'message': str(exc)})
        type_probes.append({'input': e, 'baseline': observed[0], 'candidate': observed[1], 'same_acceptance': ('returned' in observed[0]) == ('returned' in observed[1]), 'same_state': b.snapshot() == c.snapshot()})

    # Gray-box fault injection into the optional observer constructor, in this process only.
    # It never changes source files or canonical engine state; the fault is artificial.
    original_observer = module.A06Adapter
    class FailingObserver:
        def dispatch(self, event):
            raise RuntimeError('FIC_OBSERVER_UNAVAILABLE')
    module.A06Adapter = FailingObserver
    try:
        q = qa.PublicAPI(candidate_factory)
        initial = q.snap()
        try:
            q.send('network', online=True)
            error = None
        except Exception as exc:
            error = {'type': type(exc).__name__, 'message': str(exc)}
        after_fault = q.snap()
        fault = {'id': 'R3-F01', 'classification': 'GRAY_BOX_SYNTHETIC_DEPENDENCY_FAULT', 'observer_exception': error, 'before_online': initial['devices'][qa.A]['online'], 'after_online': after_fault['devices'][qa.A]['online'], 'canonical_response_lost': error is not None, 'status': 'FAIL_OBSERVER_ISOLATION' if error and after_fault['devices'][qa.A]['online'] else 'PASS', 'steps': q.steps, 'normal_adapter_fault_observed': False}
    finally:
        module.A06Adapter = original_observer

    # Verify all declared source copies and the published ZIP without extracting/writing it.
    provenance = []
    for entry in json.loads((target / 'evidence/source-manifest.json').read_text(encoding='utf-8')):
        copied = target / entry['copy']
        original = Path(entry['source'])
        expected = entry['sha256']
        provenance.append({'copy': entry['copy'], 'source': str(original), 'copy_matches': sha(copied.read_bytes()) == expected, 'original_matches': sha(original.read_bytes()) == expected, 'length_matches': copied.stat().st_size == entry['bytes'], 'declared_sha256': expected})
    manifest_checks = []
    for line in (target / 'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
        if not line.strip(): continue
        expected, name = line.split('  ', 1)
        manifest_checks.append({'file': name, 'matches': sha((target / name).read_bytes()) == expected})
    archive = target.parent / 'pendant-unified-sim.zip'
    zip_sha = sha(archive.read_bytes())
    declared_zip_sha = (target.parent / 'pendant-unified-sim.zip.sha256').read_text(encoding='utf-8-sig').split()[0]
    with zipfile.ZipFile(archive) as z:
        bad = z.testzip()
        unsafe = [name for name in z.namelist() if name.startswith(('/', '\\')) or '..' in Path(name).parts]
        mismatches = [name for name in z.namelist() if not (target / name).is_file() or z.read(name) != (target / name).read_bytes()]
        zip_entries = len(z.infolist())
    integrity = {'source_copies': provenance, 'sources_checked': len(provenance), 'manifest_files': manifest_checks, 'zip_sha256': zip_sha, 'zip_sha_matches': zip_sha == declared_zip_sha, 'zip_entries': zip_entries, 'bad_crc': bad, 'unsafe_names': unsafe, 'zip_disk_mismatches': mismatches}

    page = Page()
    candidate_html = (target / 'candidate.html').read_text(encoding='utf-8')
    page.feed(candidate_html)
    css = next(s['text'] for s in page.styles if s['attrs'].get('id') == 'a08-css')
    original_css = (target / 'references/a08-ui/style.css').read_bytes()
    scripts = [s for s in page.scripts if s['attrs'].get('type') != 'application/json']
    ids = [e['attrs']['id'] for e in page.elements if 'id' in e['attrs']]
    visible_copy = '\n'.join(page.text)
    dom_static = {'level': 'STATIC_HTML_CSS_ONLY_NOT_BROWSER', 'css_exact_bytes': css.encode('utf-8') == original_css, 'css_sha256': sha(original_css), 'executable_scripts': len(scripts), 'external_scripts': [s['attrs']['src'] for s in page.scripts if 'src' in s['attrs']], 'forms': sum(e['tag'] == 'form' for e in page.elements), 'duplicate_ids': sorted({i for i in ids if ids.count(i) > 1}), 'hidden_attributes': [e for e in page.elements if 'hidden' in e['attrs'] or e['attrs'].get('aria-hidden') == 'true'], 'css_external_imports_or_urls': any(x in css.lower() for x in ('url(', '@import')), 'css_display_none_or_hidden': any(x in ''.join(s['text'] for s in page.styles).lower().replace(' ', '') for x in ('display:none', 'visibility:hidden', 'opacity:0;', 'pointer-events:none')), 'notice_replay_only': '不发送消息、不代替设备实体确认' in visible_copy, 'notice_no_human_read': '不代表真人已读' in visible_copy, 'notice_limits': '真实服务、硬件、浏览器视觉及屏幕阅读器未验收' in visible_copy, 'static_button_ids': [e['attrs'].get('id') for e in page.elements if e['tag'] == 'button'], 'screen_preview_instruction_present': '请核对预览并实体确认' in scripts[0]['text'], 'receipt_state_text_updated': any(f"text('{i}'" in scripts[0]['text'] for i in ('saved','received','presented')), 'receipt_state_aria_updated': 'aria-checked' in scripts[0]['text'] or 'aria-pressed' in scripts[0]['text']}
    after = all_hashes(target)
    changed = [name for name in sorted(set(before) | set(after)) if before.get(name) != after.get(name)]
    result = {'scope': qa.SCOPE, 'revision': module.REVISION, 'at_shanghai': dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(), 'os': platform.platform(), 'cwd': str(Path.cwd()), 'python': sys.version, 'normal_public_regressions': logs, 'scenario_replay': replay, 'scenario_count': len(replay), 'scenario_events': sum(x['events'] for x in replay), 'type_probes': type_probes, 'observer_fault_injection': fault, 'integrity': integrity, 'static_dom': dom_static, 'target_files_changed': changed, 'denied_io_attempts': qa.DENIED_IO, 'target_core_matches_v2': before['core.py'] == 'cea777c0f0eaa95615a73a043e796cd23ba077fb1b6cad9c838a184874874913', 'owner_89_tests': 'READ_REPORTED_RESULTS_NOT_INDEPENDENTLY_RERUN', 'real_browser': 'NOT_EXECUTED_LOCAL_FILE_URL_BLOCKED', 'target_hashes_before': before, 'target_hashes_after': after}
    (out / 'results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (out / 'dom-input.json').write_text(json.dumps({'html': candidate_html}, ensure_ascii=False), encoding='utf-8')
    summary = {'regressions': {r['id']: r['status'] for r in logs}, 'scenarios': len(replay), 'events': result['scenario_events'], 'acceptance_differences': sum(not r['same_acceptance'] for r in type_probes), 'fault_injection': fault['status'], 'sources_checked': len(provenance), 'sources_match': all(all(r[k] for k in ('copy_matches','original_matches','length_matches')) for r in provenance), 'manifest_match': all(r['matches'] for r in manifest_checks), 'zip_sha': zip_sha, 'zip_byte_match': not mismatches, 'source_stable': not changed, 'static_dom': dom_static, 'real_browser': result['real_browser']}
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if changed or any(r['status'].startswith('FAIL') for r in logs) or any(not r['same_acceptance'] for r in type_probes) or fault['status'].startswith('FAIL') else 0


if __name__ == '__main__':
    raise SystemExit(main())
