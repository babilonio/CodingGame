"""Gold baseline. Pursue the checkpoint with velocity compensation."""
import math

laps = int(input())
track = [tuple(map(int, input().split())) for _ in range(int(input()))]
boost = True
while True:
    try:
        pods = [tuple(map(int, input().split())) for _ in range(4)]
    except EOFError:
        break
    for x, y, vx, vy, angle, cp in pods[:2]:
        tx, ty = track[cp]
        dx, dy = tx - x, ty - y
        d2 = dx*dx + dy*dy
        tx -= 3*vx
        ty -= 3*vy
        error = abs((math.degrees(math.atan2(ty-y, tx-x)) - angle + 180) % 360 - 180)
        if angle == -1:
            error = 0
        power = 100 if error < 80 else 0
        if boost and d2 >= 8000**2 and error < 6:
            power = "BOOST"
            boost = False
        print(tx, ty, power, flush=True)
