"""Execute A09's copied JS validator; import synthetic descriptors, never media."""
from pathlib import Path
import subprocess,json
from runtime_node import discover_node,WINDOWS_FALLBACK
ROOT=Path(__file__).resolve().parent
DEFAULT_NODE=WINDOWS_FALLBACK # Legacy alias; discovery uses it only as an existing Windows fallback.
def node_path():
    return discover_node().path
def load_provision():
    r=subprocess.run([node_path(),str(ROOT/'provision.mjs')],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=10)
    if r.returncode:raise ValueError('A09 validation failed: '+r.stderr)
    p=json.loads(r.stdout)
    if p['scope']!='SYNTHETIC_ONLY' or p['actor']!='FIC-D-A' or p['factory_gate']['factory_ready'] or p['audio_bytes_present']:
        raise ValueError('Synthetic provision boundary violated')
    return p
