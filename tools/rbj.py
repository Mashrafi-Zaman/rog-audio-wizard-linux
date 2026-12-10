import math
def rbj(kind, f, gain_lin, Q, fs=48000.0, gain_is_amp=True):
    w=2*math.pi*f/fs; c=math.cos(w); s=math.sin(w); al=s/(2*Q)
    A=math.sqrt(gain_lin)  # gain given linear amplitude; RBJ A = 10^(dB/40)
    if kind=='peak':
        b=[1+al*A, -2*c, 1-al*A]; a=[1+al/A, -2*c, 1-al/A]
    elif kind=='lp':
        b=[(1-c)/2,1-c,(1-c)/2]; a=[1+al,-2*c,1-al]
    elif kind=='hp':
        b=[(1+c)/2,-(1+c),(1+c)/2]; a=[1+al,-2*c,1-al]
    elif kind=='ls':
        sq=2*math.sqrt(A)*al
        b=[A*((A+1)-(A-1)*c+sq), 2*A*((A-1)-(A+1)*c), A*((A+1)-(A-1)*c-sq)]
        a=[(A+1)+(A-1)*c+sq, -2*((A-1)+(A+1)*c), (A+1)+(A-1)*c-sq]
    elif kind=='hs':
        sq=2*math.sqrt(A)*al
        b=[A*((A+1)+(A-1)*c+sq), -2*A*((A-1)+(A+1)*c), A*((A+1)+(A-1)*c-sq)]
        a=[(A+1)-(A-1)*c+sq, 2*((A-1)-(A+1)*c), (A+1)-(A-1)*c-sq]
    elif kind=='notch':
        b=[1,-2*c,1]; a=[1+al,-2*c,1-al]
    elif kind=='bp':
        b=[al,0,-al]; a=[1+al,-2*c,1-al]
    a0=a[0]; return [x/a0 for x in b]+[a[1]/a0,a[2]/a0]
