"""Steam and grading over the rendered frames, then H.264.

    python3 encode.py <frames> <out.mp4> [every nth]

Needs numpy, Pillow and ffmpeg. The folder holds 312 frames: the loop of 288
and 24 beyond its end, which are faded into the start. The gears stand in the
same places there, only the dirt on them differs.
"""
import sys, subprocess, math, glob
import numpy as np
from PIL import Image
src, out = sys.argv[1:3]; nth = int(sys.argv[3]) if len(sys.argv) > 3 else 1
files = sorted(glob.glob(src+'/*.png')); assert len(files) == 312, len(files)
W, H, w, h = 2560, 720, 640, 180
rng = np.random.default_rng(4)
def noise():                                   # soft tileable noise, one texture for all puffs
    n = np.zeros((256, 256))
    for o in (4, 8, 16, 32):
        g = rng.random((o, o)); n += np.asarray(Image.fromarray(np.tile(g, (3,3)).astype('f4')).resize((768,768), Image.BICUBIC))[256:512,256:512]/o**.6
    return (n-n.min())/(n.max()-n.min())
N = noise()
# x, y of the leak in pixels, drift, strength
LEAKS = [(328,672,.25,1), (822,150,-.2,.8), (1345,672,.15,.9), (1558,548,.3,.8), (1830,350,.35,1), (2338,672,-.25,1)]
yy, xx = np.mgrid[0:h, 0:w].astype('f4')
puffs = [(l, i/7+rng.random()*.06, rng.random()*200, rng.uniform(.8,1.25)) for l in LEAKS for i in range(7)]
def steam(t):
    a = np.zeros((h, w), 'f4')
    for (x, y, drift, s), ph, off, size in puffs:
        u = ((t-ph) % 1.0)/.42                  # a puff lives 42 % of the loop
        if u >= 1: continue
        r = (7+44*u)*size; cx = x/4+drift*95*u+6*math.sin(5*u+off); cy = y/4-105*u**.85
        d = ((xx-cx)**2+((yy-cy)*1.1)**2)/(r*r)
        m = d < 6
        tex = N[((yy[m]-cy)*1.6+off).astype(int) % 256, ((xx[m]-cx)*1.6+off).astype(int) % 256]
        a[m] += s*np.exp(-d[m]*1.3)*(.25+tex)*min(1, u*7)*(1-u)**1.3*1.15
    return np.clip(a, 0, .75)
ff = subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(24//nth),'-i','-',
  '-c:v','libx264','-preset','slow','-crf','22','-profile:v','high','-pix_fmt','yuv420p','-g','48','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv','-vf','scale=out_color_matrix=bt709','-movflags','+faststart','-an',out], stdin=subprocess.PIPE)
for i, f in enumerate(files[:288]):
    if i % nth: continue
    im = np.asarray(Image.open(f).convert('RGB'), 'f4')/255
    if i < 24:                                 # same positions one loop later: only the dirt differs
        k = i/24; k = k*k*(3-2*k)
        im = im*k+np.asarray(Image.open(files[288+i]).convert('RGB'), 'f4')/255*(1-k)
    grey = im@np.array([.3,.59,.11], 'f4'); im = grey[...,None]+(im-grey[...,None])*.78
    im = im**1.04*.92
    a = np.asarray(Image.fromarray(steam(i/288)).resize((W,H), Image.BICUBIC))[...,None]
    im = im+(np.array([.86,.78,.70],'f4')-im)*np.clip(a,0,1)*.55
    ff.stdin.write((np.clip(im,0,1)*255+.5).astype('u1').tobytes())
ff.stdin.close(); sys.exit(ff.wait())
