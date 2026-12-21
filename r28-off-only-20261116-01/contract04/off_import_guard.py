"""Import policy only; no asyncio/subprocess preloading to bypass the guard."""
import sys
VOICE=('voice_http_r8_loader','voice_runtime','vendor.a03_http_r8')
WINDOWS=('asyncio.windows_events','asyncio.windows_utils','_winapi','_overlapped','msvcrt','winreg')
def matches(name,roots):return any(name==r or name.startswith(r+'.') for r in roots)
class OffImportGuard:
    def __init__(self,policy_platform=None,module_registry=None):
        self.actual_platform=sys.platform;self.policy_platform=sys.platform if policy_platform is None else policy_platform
        self.module_registry=sys.modules if module_registry is None else module_registry
        self.missing_platform_probes=[];self.forbidden_import_attempts=[];self.preloaded=[];self.freshness=[]
    def forbidden_loaded(self):return sorted(n for n in tuple(self.module_registry) if matches(n,VOICE) or self.policy_platform.startswith('linux') and matches(n,WINDOWS))
    def install(self):
        self.freshness=[n for n in ('asyncio','subprocess') if n in self.module_registry];self.preloaded=self.forbidden_loaded()
        if self.preloaded:raise ImportError('FORBIDDEN_DEPENDENCY_PRELOADED')
        if self.freshness:raise ImportError('GUARD_REQUIRES_FRESH_ASYNCIO_AND_SUBPROCESS')
        sys.meta_path.insert(0,self);return self
    def find_spec(self,fullname,path=None,target=None):
        if matches(fullname,VOICE):self.forbidden_import_attempts.append(fullname);raise ImportError('OFF_R8_DEPENDENCY_FORBIDDEN',name=fullname)
        if self.policy_platform.startswith('linux') and matches(fullname,WINDOWS):
            self.missing_platform_probes.append(fullname)
            raise ModuleNotFoundError('No Windows-only module in Linux OFF policy',name=fullname)
        return None
    def snapshot(self):
        return dict(actual_platform=self.actual_platform,actual_Linux=self.actual_platform.startswith('linux'),policy_platform=self.policy_platform,module_registry_is_actual_sys_modules=self.module_registry is sys.modules,expected_missing_platform_probes=list(self.missing_platform_probes),forbidden_import_attempts=list(self.forbidden_import_attempts),forbidden_preloaded=list(self.preloaded),asyncio_or_subprocess_preloaded=list(self.freshness),forbidden_loaded=self.forbidden_loaded(),Windows_stdlib_modules_observed=sorted(n for n in tuple(sys.modules) if matches(n,WINDOWS)))
