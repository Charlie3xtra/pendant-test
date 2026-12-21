"""Local CLI. No installation, service, real API, user media, or device access."""
import argparse, hashlib, importlib.util, io, json, sys, unittest
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
if hasattr(sys.stdout,'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
sys.path.insert(0,str(ROOT))  # Portable Python uses an isolated _pth.
from core import UnifiedSim
from scenarios import all_scenarios

def write_json(path,data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def tests():
    checked=('core.py','expression_model.py','expression_service.py','nearby_expression.py','nearby_expression_service.py','resource_expression.py','resource_expression_service.py','resource_process_fixture.py','portable_freehand_contract.py','friend-editor-core.js','friend-editor-ui.js','friend-expression-client.js','friend-expression.html','resource-expression-interface.json','run.py','test_resource_expression.py','test_resource_http.py','test_resource_ui.py','test_resource_process.py','friend-ui-check.mjs','identity_service.py','account_device_service.py','identity.html','identity-client.js','IDENTITY-INTERFACE.json','serve_identity.py','account_process_fixture.py','portable_identity_contract.py','test_identity_http.py','test_identity_ui.py','identity-ui-check.mjs','test_identity_process.py')
    checked=checked+('store_compat.py','album_store.py','album_service.py','album-client.js','album.html','ALBUM-INTERFACE.json','serve_album.py','album_process_fixture.py','portable_album_contract.py','test_album_http.py','test_album_ui.py','album-client-check.mjs','test_album_process.py')
    checked=checked+('runtime_node.py','provision_bridge.py','extra_album_store.py','extra_album_service.py','serve_extra_album.py','extra_album_process_fixture.py','portable_extra_album_contract.py','test_extra_album_http.py','extra-album-ui-check.mjs','test_extra_album_ui.py','test_extra_album_process.py','test_runtime_node.py','EXTRA-INTERFACE.json')
    source_before={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in checked}
    import test_core,test_integration_candidate,test_local_interactive,test_frontend_http,test_dock_comparison,test_r5_http,test_r6_safety,test_r7_ui,test_expression_model,test_expression_http,test_expression_ui
    suite=unittest.defaultTestLoader.loadTestsFromModule(test_core)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_integration_candidate))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_local_interactive))
    suite.addTests(unittest.TestSuite([test_frontend_http.FrontendHTTPTests('test_frontend_controller_to_http_to_sqlite_and_observable_receipts')]))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_dock_comparison))
    suite.addTests(unittest.TestSuite(test_r5_http.R5HTTPTests(name) for name in dir(test_r5_http.R5HTTPTests) if name.startswith('test_r5_')))
    suite.addTests(unittest.TestSuite(test_r6_safety.R6SafetyTests(name) for name in dir(test_r6_safety.R6SafetyTests) if name.startswith('test_r6_')))
    for cls in (test_r7_ui.R7UIHTTPTests,test_r7_ui.R7UIStubTests):
        suite.addTests(unittest.TestSuite(cls(name) for name in dir(cls) if name.startswith('test_r7_')))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_expression_model))
    suite.addTests(unittest.TestSuite(test_expression_http.ExpressionHTTPTests(name) for name in dir(test_expression_http.ExpressionHTTPTests) if name.startswith('test_r8_')))
    suite.addTests(unittest.TestSuite(test_expression_ui.ExpressionUIHTTPTests(name) for name in dir(test_expression_ui.ExpressionUIHTTPTests) if name.startswith('test_r8_ui_')))
    import test_nearby_expression,test_nearby_http,test_nearby_ui,test_nearby_process
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_nearby_expression))
    suite.addTests(unittest.TestSuite(test_nearby_http.NearbyHTTPTests(name) for name in dir(test_nearby_http.NearbyHTTPTests) if name.startswith('test_r9_')))
    suite.addTests(unittest.TestSuite(test_nearby_ui.NearbyUIHTTPTests(name) for name in dir(test_nearby_ui.NearbyUIHTTPTests) if name.startswith('test_r9_ui_')))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_nearby_process))
    import test_resource_expression,test_resource_http,test_resource_ui,test_resource_process
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_resource_expression))
    suite.addTests(unittest.TestSuite(test_resource_http.ResourceHTTPTests(name) for name in dir(test_resource_http.ResourceHTTPTests) if name.startswith('test_r10_')))
    suite.addTests(unittest.TestSuite(test_resource_ui.ResourceUIHTTPTests(name) for name in dir(test_resource_ui.ResourceUIHTTPTests) if name.startswith('test_r10_ui_')))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_resource_process))
    import test_identity_http,test_identity_ui,test_identity_process
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_identity_http))
    suite.addTests(unittest.TestSuite(test_identity_ui.IdentityUIHTTPTests(name) for name in dir(test_identity_ui.IdentityUIHTTPTests) if name.startswith('test_r11_ui_')))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_identity_process))
    import test_album_http,test_album_ui,test_album_process
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_album_http))
    suite.addTests(unittest.TestSuite(test_album_ui.AlbumControllerHTTPTests(name) for name in dir(test_album_ui.AlbumControllerHTTPTests) if name.startswith('test_r12_ui_')))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_album_process))
    import test_extra_album_http,test_extra_album_ui,test_extra_album_process,test_runtime_node
    suite.addTests(unittest.TestSuite(test_extra_album_http.ExtraAlbumHTTPTests(name) for name in dir(test_extra_album_http.ExtraAlbumHTTPTests) if name.startswith('test_r13_')))
    suite.addTests(unittest.TestSuite(test_extra_album_ui.ExtraAlbumUIHTTPTests(name) for name in dir(test_extra_album_ui.ExtraAlbumUIHTTPTests) if name.startswith('test_r13_ui_')))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_extra_album_process))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_runtime_node))
    # Re-run the copied engine tests; historical results are not counted as current runs.
    spec=importlib.util.spec_from_file_location('copied_turntable_test',ROOT/'vendor/turntable/test_sim.py')
    module=importlib.util.module_from_spec(spec)
    original_path=sys.path[:]
    original_scenarios=sys.modules.get('scenarios')
    sys.path.insert(0,str(ROOT/'vendor/turntable'))
    try:
        del sys.modules['scenarios']
        spec.loader.exec_module(module)
    finally:
        sys.path[:]=original_path
        sys.modules['scenarios']=original_scenarios
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    # Byte-identical A06 source tests are rerun separately from candidate integration tests.
    spec=importlib.util.spec_from_file_location('copied_a06_test',ROOT/'vendor/a06_boundary/test_adapter.py')
    module=importlib.util.module_from_spec(spec)
    original_path=sys.path[:]
    try:spec.loader.exec_module(module)
    finally:sys.path[:]=original_path
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    stream=io.StringIO(); r=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    log=stream.getvalue()
    (ROOT/'evidence/test-results.txt').write_text(log,encoding='utf-8')
    source_after={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in checked}
    result=dict(scope='SYNTHETIC_ONLY',revision='photo-extra-grant-r13', tests=r.testsRun, failures=len(r.failures),errors=len(r.errors),
        skipped=len(r.skipped),passed=r.wasSuccessful() and source_before==source_after,runner=sys.executable,source_stable_during_tests=source_before==source_after,runtime_code_sha256=source_after,
        run_groups=['unified API integration tests','candidate and observer isolation tests','actual loopback HTTP/SQLite tests','frontend controller to real loopback HTTP','A04 model comparison only',
                    'copied turntable engine tests rerun locally','copied A06 adapter tests rerun locally',
                    'r8 pure expression integrity and timeline renderer','r8 actual HTTP/SQLite expression lifecycle','r8 minimal DOM with actual HTTP and uncertainty faults',
                    'r9 Nearby RAM model','r9 actual HTTP explicit routes and shared display head','r9 minimal DOM actual HTTP lost ACK and GET failure','r9 distinct OS process restart and cloud persistence',
                    'r10 strict non-executable resource import subset','r10 actual HTTP dynamic resource and edit-fence lifecycle','r10 pinned A08 original component plus observer adapter over actual HTTP','r10 Node-free dynamic resource distinct OS process contract',
                    'r11 actual credential session and device-control authorization HTTP','r11 private-read and unknown-receipt projection isolation','r11 identity controller real HTTP with minimum DOM','r11 Node-free role-separated contract with actual process restart',
                    'r12 actual authenticated HTTP SQLite activity album metadata ACL and original request receipts','r12 original transport controller actual HTTP no DOM or native browser','r12 actual distinct process restart and persisted membership grants original requests',
                    'r13 real three authenticated subjects and resource-target-bound nonparticipant grants','r13 original UI minimum DOM substitute actual HTTP, not native browser','r13 actual distinct process restart and historical receipt permission separation','r13 existing Node discovery diagnostics with Linux branch simulation separate from actual local runtime'],
        hardware='NOT_EXECUTED',browser_visual='NOT_EXECUTED',actual_network='LOCAL_LOOPBACK_ONLY',production_server='NOT_CONNECTED')
    write_json(ROOT/'evidence/test-results.json',result)
    print(log,end=''); print(json.dumps(result,ensure_ascii=False))
    return result['passed']

def scenarios():
    rows=all_scenarios()
    write_json(ROOT/'evidence/scenario-traces.json',rows)
    summary=[]
    for r in rows:
        write_json(ROOT/'evidence/events'/f"{r['name']}.json",[x['event'] for x in r['trace']])
        line=dict(name=r['name'],title=r['title'],events=r['event_count'],checks=len(r['checks']),
                  cloud_commits=r['final']['cloud_commits'],result='PASS')
        summary.append(line); print(json.dumps(line,ensure_ascii=False))
    write_json(ROOT/'evidence/scenario-summary.json',summary)
    return rows

def replay(path,out):
    events=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(events,list): raise ValueError('event array required')
    s=UnifiedSim()
    for e in events: s.dispatch(e)
    write_json(out,dict(trace=s.trace,final=s.snapshot()))
    print(json.dumps(dict(events=len(events),out=str(Path(out).resolve()),cloud_commits=s.snapshot()['cloud_commits']),ensure_ascii=False))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command')
    for name in ('all','test','scenarios','integration','build','verify'): sub.add_parser(name)
    p=sub.add_parser('serve');p.add_argument('--port',type=int,default=8773);p.add_argument('--db');p.add_argument('--log-retention-days',type=int);p.add_argument('--session-ttl-seconds',type=int)
    p=sub.add_parser('replay'); p.add_argument('--events',required=True); p.add_argument('--out',required=True)
    args=parser.parse_args(); cmd=args.command or 'all'
    if cmd in ('all','test') and not tests(): return 1
    if cmd in ('all','scenarios'): scenarios()
    if cmd in ('all','integration'):
        from candidate_build import candidate
        candidate()
    if cmd in ('all','build'):
        from build import build
        build()
    if cmd=='verify':
        from build import verify
        verify()
    if cmd=='replay': replay(args.events,args.out)
    if cmd=='serve':
        from extra_album_service import server
        from identity_service import IdentityConfig
        identity_config=IdentityConfig(args.log_retention_days,args.session_ttl_seconds)
        path=Path(args.db) if args.db else ROOT.parents[1]/'work/local-http/FIC-expression-r13.sqlite'
        path.parent.mkdir(parents=True,exist_ok=True)
        http=server(path,args.port,config=identity_config)
        print('LISTENING http://127.0.0.1:'+str(http.server_port)+' / actual local HTTP + SQLite; synthetic business; no production or hardware',flush=True)
        try:http.serve_forever()
        except KeyboardInterrupt:pass
        finally:http.server_close()
    return 0

if __name__=='__main__':
    try: raise SystemExit(main())
    except (ValueError,AssertionError,OSError) as exc:
        print(type(exc).__name__+': '+str(exc),file=sys.stderr); raise SystemExit(1)
