"""Find and diagnose an existing Node runtime; never download or install anything."""
from dataclasses import dataclass
from pathlib import Path
import json,os,re,shutil,subprocess,sys
WINDOWS_FALLBACK=r'C:\Users\Charlie\AppData\Local\Programs\DeepSeek Harness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe'
class NodeRuntimeError(ValueError):pass
@dataclass(frozen=True)
class NodeRuntime:
    path:str
    version:str
    discovery:str
def discover_node(*,environ=None,platform=None,which=None,is_file=None,run=None):
    environ=os.environ if environ is None else environ;platform=sys.platform if platform is None else platform;is_file=(lambda p:Path(p).is_file()) if is_file is None else is_file;run=subprocess.run if run is None else run
    configured=environ.get('PENDANT_SIM_NODE')
    if configured is not None:
        if not configured.strip() or not is_file(configured):raise NodeRuntimeError('PENDANT_SIM_NODE must name an existing Node20+ executable; explicit path is invalid. Nothing is installed.')
        candidate=configured;origin='PENDANT_SIM_NODE'
    else:
        if which is None:
            search_path=environ.get('PATH',os.defpath)
            if not isinstance(search_path,str):raise NodeRuntimeError('Injected PATH must be text; missing PATH uses os.defpath and empty PATH stays empty. No ambient PATH fallback is attempted.')
            candidate=shutil.which('node',path=search_path)
        else:
            candidate=which('node') # Retain the existing custom which(name) callback contract.
        origin='PATH'
        if not candidate and platform=='win32' and is_file(WINDOWS_FALLBACK):candidate=WINDOWS_FALLBACK;origin='EXISTING_WINDOWS_FALLBACK'
        if not candidate or not is_file(candidate):raise NodeRuntimeError('Existing Node20+ required. Put node on PATH or set PENDANT_SIM_NODE to an existing executable. No download or install is attempted.')
    try:
        result=run([candidate,'--version'],capture_output=True,text=True,encoding='utf-8',timeout=5,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError,subprocess.TimeoutExpired) as exc:raise NodeRuntimeError('Existing Node could not execute --version; select a runnable Node20+ with PENDANT_SIM_NODE. Nothing is installed.') from exc
    version=result.stdout.strip();match=re.fullmatch(r'v(\d+)\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?',version)
    if result.returncode or not match or int(match[1])<20:raise NodeRuntimeError('Existing Node20+ required; version probe failed or returned an older/invalid version. Select another existing executable via PENDANT_SIM_NODE.')
    return NodeRuntime(str(candidate),version,origin)
if __name__=='__main__':
    try:r=discover_node();print(json.dumps(dict(result='FOUND_EXISTING_NODE',path=r.path,version=r.version,discovery=r.discovery,installed_by_this_tool=False)))
    except NodeRuntimeError as exc:print(json.dumps(dict(result='NODE_UNAVAILABLE',error=str(exc),installed_by_this_tool=False)));raise SystemExit(2)
