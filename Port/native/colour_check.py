from pathlib import Path
import numpy as np, cv2, sys
cv2.setNumThreads(1)
root=Path(__file__).resolve().parents[1]
def pink(im):
    x=im[::2,::2].astype('int16')
    b,g,r=cv2.split(x)
    mask=((r>65)&(b>54)&(r>1.3*g+16)&(b>1.17*g+13)).astype('uint8')
    n,_,rects,_=cv2.connectedComponentsWithStats(mask,8)
    if n<=1:return (0,0,(0,0,0,0))
    k=1+np.argmax(rects[1:,4])
    return int(mask.sum()*4),int(rects[k,4]*4),tuple(map(int,rects[k,:4]*2))
def exposure(im):
    h,w,_=im.shape
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    regions={'wall':(745,97,846,303),'lit':(556,166,647,265),'blue':(6,120,110,239),'sides':(1088,109,1224,245),'smoke':(960,300,1032,525),'fire':(421,218,509,373),'hud':(145,500,304,580)}
    d={}
    for name,(u,v,x,y) in regions.items():
        roi=gray[round(v*h/720):round(y*h/720),round(u*w/1280):round(x*w/1280)]
        d[name]=(round(float(roi.mean()),1),round(100.*float((roi>248).mean()),1))
    return d
if __name__=='__main__':
    for tag in sys.argv[1:]:
        timed=[]
        for img in (root/'QA'/tag/'captures').glob('*/present.bmp'):
            idx=int(img.parent.name[6:])
            if idx<2200:continue
            im=cv2.imread(str(img))
            s,m,where=pink(im)
            timed.append((m,s,idx,where))
        print(tag,sorted(timed,reverse=True)[:5])
