"""Fresh interpreter, real import machinery, test policy only; no SUT paths."""
import sys
sys.dont_write_bytecode=True;sys.path.insert(0,__file__.replace('\\','/').rsplit('/',1)[0])
from off_import_guard import OffImportGuard,WINDOWS,matches
case=sys.argv[1];before=[n for n in ('msvcrt','asyncio','subprocess') if n in sys.modules]
if before:raise AssertionError('PROBE_MUST_BE_FRESH_NO_PRELOADING:'+str(before))
probe='try:\n    import msvcrt\nexcept ModuleNotFoundError:\n    _mswindows=False\nelse:\n    _mswindows=True\n'
result=dict(case=case,actual_platform=sys.platform,native_Linux=sys.platform.startswith('linux'),no_platform_spoofing=True,before=before,native_Windows_startup_modules=[n for n in sys.modules if matches(n,WINDOWS)])
def linux_policy_guard(extra=None):
    # Windows startup already imports winreg. Model Linux's registry premise
    # without deleting/reloading actual sys.modules or claiming native Linux.
    registry={n:m for n,m in sys.modules.items() if not matches(n,WINDOWS)}
    if extra:registry.update(extra)
    return OffImportGuard('linux',module_registry=registry)
if case=='broken_base_importerror':
    class Broken:
        def find_spec(self,fullname,path=None,target=None):
            if fullname=='msvcrt':raise ImportError('OLD02_ORDINARY_IMPORTERROR')
    sys.meta_path.insert(0,Broken())
    try:exec(probe,{})
    except ImportError as e:result['old_error_propagated']=type(e).__name__=='ImportError'
    assert result.get('old_error_propagated')
elif case=='naive_exception_only_fix':
    blocked=[]
    class Naive:
        def find_spec(self,fullname,path=None,target=None):
            if fullname=='msvcrt':blocked.append(fullname);raise ModuleNotFoundError('NAIVE_FIX',name=fullname)
    sys.meta_path.insert(0,Naive());ns={};exec(probe,ns);assert ns['_mswindows'] is False and blocked==['msvcrt'];result.update(POSIX_probe_continues=True,old_no_blocked_assertion_would_fail=bool(blocked))
elif case=='preloaded_windows_rejected':
    g=linux_policy_guard({'msvcrt':type(sys)('msvcrt')})
    try:g.install()
    except ImportError as e:result['preloaded_rejected']=str(e)=='FORBIDDEN_DEPENDENCY_PRELOADED'
    assert result.get('preloaded_rejected');result['injection']='explicit synthetic module registry; actual sys.modules untouched'
elif case=='preloaded_subprocess_rejected':
    g=linux_policy_guard({'subprocess':type(sys)('subprocess')})
    try:g.install()
    except ImportError as e:result['preloaded_rejected']=str(e)=='GUARD_REQUIRES_FRESH_ASYNCIO_AND_SUBPROCESS'
    assert result.get('preloaded_rejected');result['injection']='explicit preloaded registry stub; not actual preloading'
elif case=='native_policy_stdlib_import':
    g=OffImportGuard().install();import asyncio
    assert g.module_registry is sys.modules and g.policy_platform==sys.platform and not g.forbidden_loaded() and not g.forbidden_import_attempts;result['guard']=g.snapshot();result['stdlib_import_only_no_loop_constructed_by_test']=True
else:
    g=linux_policy_guard().install();result['policy_injection']='Linux policy plus explicit registry fixture; actual Windows startup modules reported; sys.platform/sys.modules unchanged; real msvcrt import machinery exercised'
    if case=='fixed_optional_probe':
        ns={};exec(probe,ns);assert ns['_mswindows'] is False and g.missing_platform_probes==['msvcrt'] and not g.forbidden_import_attempts and 'msvcrt' not in sys.modules;result['POSIX_probe_continues']=True
    elif case=='downstream_loader_never_reached':
        calls=[]
        class ShouldNeverLoad:
            def find_spec(self,fullname,path=None,target=None):
                if fullname=='msvcrt':calls.append(fullname);raise RuntimeError('FORBIDDEN_LOADER_REACHED')
        sys.meta_path.insert(1,ShouldNeverLoad());ns={};exec(probe,ns);assert not calls and ns['_mswindows'] is False;result['actual_loader_calls']=calls
    elif case=='r8_import_still_forbidden':
        try:__import__('voice_http_r8_loader')
        except ImportError as e:result['forbidden_name']=e.name
        assert result.get('forbidden_name')=='voice_http_r8_loader' and g.forbidden_import_attempts==['voice_http_r8_loader'] and not g.missing_platform_probes
    elif case=='uncaught_windows_dependency_fails':
        try:__import__('_overlapped')
        except ModuleNotFoundError as e:result['missing_name']=e.name
        assert result.get('missing_name')=='_overlapped' and '_overlapped' not in sys.modules
    else:raise ValueError('UNKNOWN_PRECISE_CASE')
    result['guard']=g.snapshot()
import json
result['passed']=True;print(json.dumps(result))
