"""Issue #211 PR1 only: synthetic definitions, never registered in production."""
import math

def stage(id, length, **hazards):
    return dict(stageId=id, stageVersion=1, goalDistance=length, course=[], **hazards)

def spike(x, height, amplitude, period, encounter_height):
    # Encounter time uses the actual shiba speed; phase is radians.
    phase = math.asin((encounter_height-height)/amplitude)-2*math.pi*(x/200)/period
    return dict(x=x,height=height,amplitude=amplitude,period=period,phase=phase)

STAGES = [
    stage('T01', 1800, birds=[
        dict(x=960,height=100,speed=120,amplitude=60,period=2.4,phase=math.pi),
        dict(x=1920,height=160,speed=120,amplitude=60,period=2.4,phase=0)]),
    stage('T03', 2000, fallingRocks=[
        dict(x=800,height=360,radius=26,warningTime=2.1,fallStartTime=3.6,fallDuration=.75),
        dict(x=1600,height=360,radius=26,warningTime=5,fallStartTime=6.5,fallDuration=.75)]),
    stage('T04', 3000, spikes=[
        spike(600,100,60,2.4,40),spike(900,100,60,2.4,160),
        # A travelling wave: equal period, sequential phase offset.
        spike(1300,110,70,2.4,40),spike(1460,110,70,2.4,180),spike(1620,110,70,2.4,180),
        # Different periods and phases, spaced for independent normal jumps.
        spike(2200,100,60,2.0,40),spike(2460,100,60,2.6,40),spike(2720,100,60,3.0,40)])]
INPUTS = {'T01':[2.55], 'T03':[7.55], 'T04':[2.55,6.05,10.55,11.85,13.15]}
