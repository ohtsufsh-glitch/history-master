"""Issue #211 test-only routes. x is the distance at platform center."""
import math

def event(x, kind='platform', **fields):
    return dict(at=(x-822)/200, type=kind, **fields)


def platform(x, width=320, **fields):
    return event(x, width=width, thickness=32, **fields)


def stage(stage_id, goal, entries, *, birds=(), crumbling=()):
    entries = sorted(entries, key=lambda item: item[0]['at'])
    return dict(stageId=stage_id, stageVersion=1, goalDistance=goal,
                course=[entry for entry, _ in entries],
                lifts=[dict(id=i, **lift) for i, (_, lift) in enumerate(entries) if lift],
                birds=list(birds), crumbling=[
                    dict(id=next(i for i, (entry, _) in enumerate(entries) if entry is target), seconds=seconds)
                    for target, seconds in crumbling])


def lift(mode, low, high, start, speed=120):
    return dict(mode=mode, minHeight=low, maxHeight=high, speed=speed, startTime=start)


CRUMBLER = platform(1110, height=220)
LIFT_STAGES = [
    stage('T02', 1850, [
        (platform(500), lift('rise', 60, 200, 2.08)),
        (event(630, 'star', height=185), None),
        (platform(1000), lift('fall', 60, 200, 3.68)),
        (platform(1500), lift('cycle', 70, 166, 7.15)),
        (event(1590, 'star', height=155), None),
    ]),
    stage('T05', 1800, [
        (platform(500), lift('rise', 60, 200, 2.08)),
        (platform(810), lift('cycle', 150, 250, 3.5)),
        (event(900, 'star', height=240), None),
        (CRUMBLER, None),
        (event(1080, 'star', height=220), None),
    ], birds=[dict(x=2560, height=100, amplitude=60, speed=120, period=2.4,
                    phase=-2*math.pi*8/2.4-math.pi/2)],
        crumbling=[(CRUMBLER, .35)]),
]
LIFT_INPUTS = {'T02': [1.55, 4.05, 6.55], 'T05': [1.55, 3.08, 4.45, 7.55]}
