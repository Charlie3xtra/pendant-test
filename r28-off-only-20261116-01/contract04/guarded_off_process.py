"""Contract03: guard before normal stdlib probes; fixed SUT unchanged."""
import sys
sys.dont_write_bytecode=True;sys.path.insert(0,__file__.replace('\\','/').rsplit('/',1)[0])
from off_import_guard import OffImportGuard
guard=OffImportGuard().install()
from pathlib import Path
import argparse,json
p=argparse.ArgumentParser();p.add_argument('--sut',type=Path,required=True);p.add_argument('--run-root',type=Path,required=True);p.add_argument('--guard-report',type=Path,required=True);a=p.parse_args();sys.path.insert(0,str(a.sut.resolve()))
http_bridge_alias_calls=[]
try:
    import asyncio
    def no_http_bridge_alias(*args,**kwargs):http_bridge_alias_calls.append('asyncio.new_event_loop');raise RuntimeError('OFF_HTTP_BRIDGE_ALIAS_MUST_NOT_BE_CALLED')
    asyncio.new_event_loop=no_http_bridge_alias
    from voice_http_experiment import OFF,validate_profile
    raw=json.loads((a.sut/'VOICE-HTTP-EXPERIMENT-PROFILE.json').read_text(encoding='utf-8'))
    if raw!=OFF or validate_profile(raw)!=(OFF,None,None):raise ValueError('STRICT_FROZEN_OFF_PROFILE_REQUIRED')
    bad_profile_checks=[]
    for bad in (dict(OFF,enabled=0),dict(OFF,enabled=True)):
        try:validate_profile(bad)
        except ValueError:bad_profile_checks.append(True)
        else:raise ValueError('INVALID_ENABLE_MUST_NOT_FALL_BACK_TO_OFF')
    from unified_demo_process import main
    sys.argv=[str(a.sut/'unified_demo_process.py'),'--explicit-r28','--run-root',str(a.run_root)];main()
finally:
    data=guard.snapshot();data.update(http_bridge_alias_calls=http_bridge_alias_calls,observation_boundary='Only asyncio.new_event_loop alias used by HTTP bridge; not events.new_event_loop, Runner, or all application loops. Old Fake may use asyncio.run.',invalid_profile_rejected=locals().get('bad_profile_checks',[]),strict_voice_profile='OFF',real_provider=False)
    a.guard_report.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
