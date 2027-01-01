"""Original stereo score and switch sounds, tied to the six-second cut."""
import wave
from pathlib import Path
import numpy as np

rate = 48000
t = np.arange(rate*6)/rate
mix = np.zeros((len(t), 2))
rng = np.random.default_rng(42)
tau = 2*np.pi

def pan(signal, place):
    mix[:] += signal[:,None]*np.sqrt([1-place, place])

def tone(start, freq, gain, attack, decay, place):
    x = np.maximum(0,t-start)
    env = (1-np.exp(-x/attack))*np.exp(-x/decay)
    phase = tau*freq*x
    voice = np.sin(phase)+.25*np.sin(phase*2.002)+.085*np.sin(phase*3.01)
    pan(voice*env*gain,place)

for start, chord in [(0,[98,146.83,220,246.94,369.99]),(1.59,[73.42,146.83,185,246.94,329.63]),
                     (3.9,[110,164.81,220,293.66,369.99])]:
    for j,freq in enumerate(chord):
        for detune,place in [(.998,.21),(1.002,.79)]:
            tone(start+j*.033,freq*detune,.14/(j+1)**.6,.24,1.58,place)

for start,freq,place in [(.14,493.88,.3),(.72,739.99,.55),(1.61,369.99,.65),
                         (2.76,329.63,.37),(3.91,554.37,.68),(4.18,659.26,.45)]:
    tone(start,freq,.094,.009,.59,place)
    tone(start+.244,freq,.022,.035,.68,1-place)

air = np.convolve(rng.normal(size=len(t)),np.hanning(76)/28,'same')
pan(.18*air*np.exp(-((t-1.54)/.21)**2),.48)
for start,freq,level in [(1.6,108,.13),(114/30,830,.09),(117/30,1150,.15)]:
    x=np.maximum(t-start,0)
    body=np.sin(tau*freq*x)+.45*rng.normal(size=len(t))
    pan(level*body*(x>0)*np.exp(-x/(.078 if freq<200 else .009)),.64)

mix *= np.clip(np.minimum(t/.12,(6-t)/.8),0,1)[:,None]
mix *= .79/np.max(np.abs(mix))
assert np.isfinite(mix).all() and mix.shape == (288000,2)
with wave.open(str(Path(__file__).resolve().parents[1]/'preview/original-ambience.wav'),'wb') as f:
    f.setparams((2,2,rate,0,'NONE',''))
    f.writeframes((mix*32767).astype('<i2').tobytes())
