"""Execute A09's copied JS validator; import synthetic descriptors, never media."""
from pathlib import Path
import os,subprocess,json
ROOT=Path(__file__).resolve().parent
DEFAULT_NODE=r'C:\Users\Charlie\AppData\Local\Programs\DeepSeek Harness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe'
def node_path():
    p=os.environ.get('PENDANT_SIM_NODE',DEFAULT_NODE)
    if not Path(p).is_file():raise ValueError('Existing Node 20+ required; set PENDANT_SIM_NODE. Nothing is downloaded.')
    return p
def load_provision():
    r=subprocess.run([node_path(),str(ROOT/'provision.mjs')],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=10)
    if r.returncode:raise ValueError('A09 validation failed: '+r.stderr)
    p=json.loads(r.stdout)
    if p['scope']!='SYNTHETIC_ONLY' or p['actor']!='FIC-D-A' or p['factory_gate']['factory_ready'] or p['audio_bytes_present']:
        raise ValueError('Synthetic provision boundary violated')
    return p
