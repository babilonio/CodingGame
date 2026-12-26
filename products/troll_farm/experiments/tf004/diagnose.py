"""Nonresponsive, open-loop diagnostic trajectories only."""
from pathlib import Path
import subprocess
import sys
from validate import archives, original

root = Path(sys.argv[1])
print('game,policy,score,firstDrop,drops,blocked,failed,idle,age,cycle,apples,mined,iron,firstHire,hires')
for g in [*original.load(root/'sharpen_raw'), *archives(root)]:
    seat, = [a['index'] for a in g['agents'] if a.get('me')]
    data = f'{seat} '+original.commands(g)
    for line in subprocess.check_output(sys.argv[2:],text=True,input=data).splitlines():
        print(f"{g['game_id']},{line}")
