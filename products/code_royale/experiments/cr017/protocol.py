"""Use the same protocol and timing tests as CR-015."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"cr015"))
from protocol import run

if __name__=="__main__":
    run(HERE)
