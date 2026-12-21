"""Identity regressions, explicit source path for portable Python _pth runtimes."""
from pathlib import Path
import sys,unittest
sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
if __name__=='__main__':unittest.main(module='test_identity_http',verbosity=2)
