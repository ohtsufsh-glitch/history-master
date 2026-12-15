"""Issue #211 PR1 only: synthetic definitions, never registered in production."""
import math

def stage(id, length, **hazards):
    return dict(stageId=id, stageVersion=1, goalDistance=length, course=[], **hazards)

def spike(x, height, amplitude, period, encounter_height):
    # Encounter time uses the actual shiba speed; phase is radians.
    phase = math.asin((encounter_height-height)/amplitude)-2*math.pi*(x/200)/period
    return dict(x=x,height=height,amplitude=amplitude,period=period,phase=phase)

# Explicit shared phases preserve motion relationships at every elapsed time.
ALTERNATING_PHASE = -math.pi/2 - 2*math.pi*3/2.4
WAVE_PHASE = -math.pi/2 - 2*math.pi*6.5/2.4

STAGES = [
    stage('T01', 1800, birds=[
        dict(x=960,height=100,speed=120,amplitude=60,period=2.4,phase=math.pi),
        dict(x=1920,height=160,speed=120,amplitude=60,period=2.4,phase=0)]),
    stage('T03', 2000, fallingRocks=[
        dict(x=800,height=360,radius=26,warningTime=2.1,fallStartTime=3.6,fallDuration=.75),
        dict(x=1600,height=360,radius=26,warningTime=5,fallStartTime=6.5,fallDuration=.75)]),
    stage('T04', 3000, spikes=[
        # Half-cycle offset: neighbours always move in opposite directions.
        dict(x=600,height=100,amplitude=60,period=2.4,phase=ALTERNATING_PHASE),
        dict(x=1080,height=100,amplitude=60,period=2.4,phase=ALTERNATING_PHASE+math.pi),
        # Left-to-right wave: each neighbour repeats the motion 0.8s later.
        # Shiba takes 1.6s per gap, meeting heights 40/145/145 instead.
        *[dict(x=x,height=110,amplitude=70,period=2.4,phase=WAVE_PHASE-i*2*math.pi/3)
          for i,x in enumerate([1300,1620,1940])],
        # Different periods and phases, spaced for independent normal jumps.
        spike(2200,100,60,2.0,40),spike(2460,100,60,2.6,40),spike(2720,100,60,3.0,40)])]
INPUTS = {'T01':[2.55], 'T03':[7.55], 'T04':[2.55,6.05,10.55,11.85,13.15]}
