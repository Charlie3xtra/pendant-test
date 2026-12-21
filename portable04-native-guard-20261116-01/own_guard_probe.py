"""Independent fresh-process import controls. No SUT paths or platform spoofing."""
import sys
sys.dont_write_bytecode=True
contract,case=sys.argv[1:3];sys.path.insert(0,contract)
network=[];sut_imports=[]
def audit(event,args):
 if event.startswith('socket.') and event in ('socket.__new__','socket.bind','socket.connect','socket.getaddrinfo'):network.append(event);raise RuntimeError('QA_NETWORK_FORBIDDEN')
 if event=='import' and (args[0] in ('core','unified_demo_process','unified_demo_service','friend_entry_process','friend_entry_service','voice_http_experiment') or args[0].startswith('vendor.')):sut_imports.append(args[0]);raise RuntimeError('QA_SUT_IMPORT_FORBIDDEN')
sys.addaudithook(audit)
from off_import_guard import OffImportGuard,WINDOWS,matches
platform_before=sys.platform;registry_id=id(sys.modules);checks=[];detail={};fresh=[n for n in ('msvcrt','asyncio','subprocess') if n in sys.modules]
def ck(name,x):checks.append({'id':name,'pass':bool(x)});assert x,name
ck('fresh prerequisite no msvcrt asyncio subprocess',fresh==[])
def platform_probe():
 try:__import__('msvcrt')
 except ModuleNotFoundError:return 'POSIX_MISSING_BRANCH'
 return 'WINDOWS_LOADED_BRANCH'
def fixture_guard():
 actual_windows={n:id(m) for n,m in sys.modules.items() if matches(n,WINDOWS)}
 fixture={n:m for n,m in sys.modules.items() if not matches(n,WINDOWS)}
 return OffImportGuard(policy_platform='linux',module_registry=fixture),actual_windows
if case=='old02':
 class Old:
  def find_spec(self,name,path=None,target=None):
   if name=='msvcrt':raise ImportError('FIC_ORIGINAL02_EXCEPTION_BRANCH')
 finder=Old();sys.meta_path.insert(0,finder)
 try:platform_probe();caught=None
 except BaseException as e:caught=e
 ck('old02 base ImportError escapes normal probe',type(caught) is ImportError);detail={'expected_original_failure':type(caught).__name__,'not_full02_execution':True}
elif case=='exception_only':
 blocked=[]
 class Naive:
  def find_spec(self,name,path=None,target=None):
   if name=='msvcrt':blocked.append(name);raise ModuleNotFoundError('FIC_EXCEPTION_ONLY',name=name)
 sys.meta_path.insert(0,Naive());branch=platform_probe();ck('naive POSIX branch resumes',branch=='POSIX_MISSING_BRANCH');ck('old no-blocked assertion still fails',blocked==['msvcrt']);detail={'expected_incomplete_fix_failure':True,'blocked':blocked}
elif case in ('fixed_probe','downstream','forced_windows'):
 guard,actual_windows=fixture_guard();guard.install()
 if case=='forced_windows':
  try:__import__('_overlapped');caught=None
  except BaseException as e:caught=e
  ck('unconditional Windows dependency still fails',isinstance(caught,ModuleNotFoundError) and caught.name=='_overlapped');ck('forbidden module did not load','_overlapped' not in sys.modules)
 else:
  downstream=[]
  class Canary:
   def find_spec(self,name,path=None,target=None):
    if name=='msvcrt':downstream.append(name);raise AssertionError('DOWNSTREAM_LOADER_REACHED')
  if case=='downstream':sys.meta_path.insert(1,Canary())
  ck('normal missing-platform probe resumes',platform_probe()=='POSIX_MISSING_BRANCH');ck('probe has own expected bucket',guard.missing_platform_probes==['msvcrt'] and guard.forbidden_import_attempts==[])
  if case=='downstream':ck('real downstream finder not reached',downstream==[])
 snapshot=guard.snapshot();ck('fixture is explicitly not actual registry',snapshot['module_registry_is_actual_sys_modules'] is False);ck('fixture does not claim native Linux',snapshot['actual_Linux'] is False and snapshot['actual_platform']==platform_before and snapshot['policy_platform']=='linux');ck('real Windows startup entries untouched',all(n in sys.modules and id(sys.modules[n])==value for n,value in actual_windows.items()));detail={'guard':snapshot,'policy_fixture_only':True,'actual_windows_registry_before':list(actual_windows)}
elif case=='native_registry':
 guard=OffImportGuard().install();ck('production default is actual registry',guard.module_registry is sys.modules and guard.policy_platform==sys.platform);import asyncio
 ck('native platform stdlib imports without preload bypass',not guard.forbidden_loaded() and not guard.forbidden_import_attempts and guard.freshness==[]);detail={'guard':guard.snapshot(),'no_event_loop_constructed_by_test':True}
elif case=='r8_names':
 guard=OffImportGuard().install()
 for name in ('voice_http_r8_loader','voice_runtime','vendor.a03_http_r8.http_provider'):
  try:
   if name.startswith('vendor.'):guard.find_spec(name)
   else:__import__(name)
   caught=None
  except BaseException as e:caught=e
  ck('r8 import refuses '+name,type(caught) is ImportError and caught.name==name)
 ck('r8 attempts not expected platform probes',len(guard.forbidden_import_attempts)==3 and guard.missing_platform_probes==[]);detail={'guard':guard.snapshot()}
elif case in ('preloaded_voice','preloaded_asyncio','preloaded_subprocess'):
 name={'preloaded_voice':'voice_runtime','preloaded_asyncio':'asyncio','preloaded_subprocess':'subprocess'}[case];module=type(sys)(name);sys.modules[name]=module;guard=OffImportGuard()
 try:guard.install();caught=None
 except BaseException as e:caught=e
 ck('real registry preload rejected',isinstance(caught,ImportError) and str(caught)==('FORBIDDEN_DEPENDENCY_PRELOADED' if case=='preloaded_voice' else 'GUARD_REQUIRES_FRESH_ASYNCIO_AND_SUBPROCESS'));ck('preload not used to bypass registry',guard.module_registry is sys.modules and name in guard.preloaded+guard.freshness);del sys.modules[name];detail={'guard':guard.snapshot(),'explicit_synthetic_preload_counterexample':name}
elif case=='actual_registry_linux_policy':
 inserted='winreg' not in sys.modules
 if inserted:sys.modules['winreg']=type(sys)('winreg')
 guard=OffImportGuard(policy_platform='linux')
 try:guard.install();caught=None
 except BaseException as e:caught=e
 ck('Linux policy cannot conceal actual Windows registry',isinstance(caught,ImportError) and str(caught)=='FORBIDDEN_DEPENDENCY_PRELOADED' and 'winreg' in guard.preloaded);snap=guard.snapshot();ck('actual registry flag truthful',snap['module_registry_is_actual_sys_modules'] and snap['actual_Linux'] is False and snap['actual_platform']==platform_before)
 if inserted:del sys.modules['winreg']
 detail={'guard':snap,'explicit_policy_override_not_native_Linux':True}
else:raise ValueError(case)
ck('sys.platform and registry identity unchanged',sys.platform==platform_before and id(sys.modules)==registry_id);ck('no network or SUT import',network==[] and sut_imports==[])
import json
print(json.dumps({'case':case,'checks':checks,'all_pass':all(c['pass'] for c in checks),'actual_platform':sys.platform,'actual_Linux':sys.platform.startswith('linux'),'network_attempts':network,'SUT_import_attempts':sut_imports,'SUT_executed':False,'detail':detail}))
