"""RoomScale standalone Tk viewer."""
import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import numpy as np
from PIL import Image, ImageTk
from plyfile import PlyData

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
OUTPUTS = ROOT / "outputs" if (ROOT / "outputs").is_dir() else ROOT

METHODS = dict(A="VGGT", B="GeoCalib", C="RANSAC + SVD", D="GeoCalib + RANSAC", E="自動選擇 B / D")

# Only apply the confirmed clockwise correction to this original reconstruction.
RIGHT_TURN_RUNS = {"20261220_205104_894825"}

def orientation_for(path):
    if path.name.lower() != "point_cloud.ply":
        return None
    return "classroom" if path.parent.name in RIGHT_TURN_RUNS and not (path.parent/"first_input.png").exists() else "camera"


def read(path):
    v = PlyData.read(str(path))['vertex'].data
    p = np.column_stack([v[k] for k in 'xyz']).astype(float)
    rgb = np.column_stack([v[k] for k in ('red','green','blue')]) if 'red' in v.dtype.names else np.full(p.shape,190)
    good = np.isfinite(p).all(1)
    if good.sum()<2: raise ValueError("有效點不足")
    fields={k.lower():k for k in v.dtype.names}
    conf=None
    for key in ('confidence','conf','point_conf','depth_conf','world_points_conf'):
        if key in fields:
            values=v[fields[key]][good].astype(float)
            if values.ndim==1 and np.isfinite(values).any():
                conf=values
                break
    return p[good], rgb[good].clip(0,255).astype('u1'),conf


STOPS=np.array([[66,90,215],[32,184,237],[52,213,155],[252,220,76],[245,79,51]])
LUT=np.column_stack([np.interp(np.linspace(0,4,256),np.arange(5),ch)
                     for ch in STOPS.T]).astype('u1')

def heatmap(values,idx):
    valid=values[np.isfinite(values)]
    low,high=np.percentile(valid,[2,98])
    if low==high:
        low,high=valid.min(),valid.max()
    data=values[idx]
    ok=np.isfinite(data)
    t=np.full(len(idx),.5)
    if high>low:
        t[ok]=np.clip((data[ok]-low)/(high-low),0,1)
    colors=LUT[np.rint(t*255).astype(int)]
    colors[~ok]=[150,150,150]
    return colors,low,high,len(valid)!=len(values)


def raster(x,y,depth,colors,w,h,size):
    # Depth rank 0 denotes background. Spread nearest ranks along both axes.
    pad=size
    grid=np.zeros((h+2*pad,w+2*pad),dtype=np.int32)
    ids=np.flatnonzero((x>=-pad)&(x<w+pad)&(y>=-pad)&(y<h+pad))
    ids=ids[np.argsort(depth[ids])]
    np.maximum.at(grid,(y[ids]+pad,x[ids]+pad),np.arange(1,len(ids)+1))
    start=pad-size//2
    rows=grid[:,start:start+w].copy()
    for i in range(1,size):
        np.maximum(rows,grid[:,start+i:start+i+w],out=rows)
    ranks=rows[start:start+h].copy()
    for i in range(1,size):
        np.maximum(ranks,rows[start+i:start+i+h],out=ranks)
    palette=np.empty((len(ids)+1,3),dtype='u1')
    palette[0]=[12,27,40]
    palette[1:]=colors[ids]
    return palette[ranks]

def projection(yaw,elev):
    a,b=np.radians([yaw,elev])
    c,s=np.cos(a),np.sin(a)
    u,v=np.cos(b),np.sin(b)
    return np.array([[c,s,0],[s*v,-c*v,-u],[s*u,-c*u,v]])

def demo():
    rng=np.random.default_rng(4)
    clouds=[]; colors=[]
    def plane(origin,d1,d2,color,n=12000):
        p=origin+rng.random((n,1))*d1+rng.random((n,1))*d2
        clouds.append(p); colors.append(np.tile(color,(n,1)))
    plane([0,0,0],[4,0,0],[0,3,0],[100,132,150],50000)
    plane([0,3,0],[4,0,0],[0,0,2.5],[80,112,128])
    plane([0,0,0],[0,3,0],[0,0,2.5],[124,155,168])
    plane([1,1,.75],[1.2,0,0],[0,.65,0],[246,178,92])
    for x in (1,2.2):
        for y in (1,1.65): plane([x,y,0],[.025,0,0],[0,0,.75],[246,178,92],800)
    plane([2.7,.7,0],[.297,0,0],[0,.21,0],[255]*3,3000)
    return np.vstack(clouds),np.vstack(colors).astype('u1')

class Viewer:
    def __init__(self,r):
        self.r=r; r.title("RoomScale   /   VGGT × GeoCalib"); r.geometry("1120x760")
        side=tk.Frame(r,bg='#f1f5f6',width=280); side.pack(side='left',fill='y')
        def label(s,size=12):
            t=tk.Label(side,text=s,bg='#f1f5f6',fg='#173746',font=('',size,'bold'),justify='left',wraplength=250)
            t.pack(anchor='w',padx=16,pady=1); return t
        def btn(s,fn):
            t=ttk.Button(side,text=s,command=fn); t.pack(fill='x',padx=12,pady=1); return t
        label('RoomScale',23); label("01    場景與校正")
        btn('開啟 A～E 結果資料夾',self.open_folder)
        btn('開啟單一 PLY',self.single)
        self.combo=ttk.Combobox(side,state='readonly',width=27); self.combo.pack(pady=2,padx=12)
        self.combo.bind('<<ComboboxSelected>>',lambda e:self.load(self.files[self.combo.current()]))

        def section(title):
            ttk.Separator(side).pack(fill='x',padx=16,pady=12)
            label(title)
        section("02    點雲色彩")
        self.mode=tk.StringVar(value='rgb')
        self.radios={}
        for key,title in [('rgb','原始色彩 RGB'),('conf','信心分數熱力圖'),('z','高度熱力圖（Z 軸）')]:
            b=tk.Radiobutton(side,text=title,variable=self.mode,value=key,
                command=self.recolor,bg='#f1f5f6',fg='#173746',anchor='w',
                highlightthickness=0,activebackground='#e0ecee')
            b.pack(fill='x',padx=14)
            self.radios[key]=b
        self.radios['conf'].config(state='disabled')
        self.bar=tk.Canvas(side,width=220,height=40,bg='#f1f5f6',highlightthickness=0)
        self.bar.pack(pady=3)
        self.hint=label('開啟 PLY 後可查看色彩範圍',10)
        section("03    點大小")
        self.size=tk.IntVar(value=2)
        tk.Scale(side,from_=1,to=8,orient='horizontal',variable=self.size,
                 resolution=1,bg='#f1f5f6',highlightthickness=0,label='像素（px）',
                 command=self.resize_points).pack(fill='x',padx=14)
        section("04    視角操作")
        label("拖曳旋轉  ·  滾輪縮放\nShift ＋ 拖曳平移",11)
        btn("重設視角",lambda:self.view(28,26))
        top=tk.Frame(r); top.pack(fill='x')
        for title,a,b in [('斜視',28,26),('俯視',0,90),('正面',0,0),('側面',90,0)]:
            ttk.Button(top,text=title,command=lambda x=a,y=b:self.view(x,y)).pack(side='left')
        self.info=tk.Label(r,anchor='w'); self.info.pack(fill='x')
        self.c=c=tk.Canvas(r,bg='#0c1b28',highlightthickness=0); c.pack(fill='both',expand=True)
        c.bind('<Configure>',lambda e:self.draw())
        c.bind('<Button-1>',self.press); c.bind('<B1-Motion>',self.drag)
        c.bind('<MouseWheel>',lambda e:self.zoom(e,1.13 if e.delta>0 else 1/1.13))
        if sys.platform.startswith('linux'):
            for n,k in [(4,1.13),(5,1/1.13)]: c.bind(f'<Button-{n}>',lambda e,k=k:self.zoom(e,k))

        r.bind("<KeyPress-r>",self.rotate_raw)
        self.files=[]
        self.view(28,26)
        if '--smoke-test' in sys.argv:
            self.set_data(*demo(),'Test')
    def single(self):
        f=filedialog.askopenfilename(filetypes=[('PLY','*.ply')])
        if f:

            if self.load(Path(f),reset=True):
                self.files=[]
                self.combo.set('')
                self.combo['values']=()
    def open_folder(self,path=None):
        if not path: path=filedialog.askdirectory(initialdir=OUTPUTS)
        if not path:return
        path=Path(path)
        if (path/'alignment').is_dir():
            options=sorted((path/'alignment').glob('*/B.ply'))
            if options:path=options[-1].parent
        files=[Path(path)/(k+'.ply') for k in METHODS if (Path(path)/(k+'.ply')).exists()]
        if not files: return messagebox.showerror('找不到點雲','請選直接含有 A.ply、B.ply 等檔案的資料夾')

        if not self.load(files[0],reset=True):return
        self.files=files
        self.combo['values']=[f.stem+'   '+METHODS[f.stem] for f in files]
        self.combo.current(0)

    def load(self,f,reset=False):
        try:
            p,rgb,conf=read(f)
        except Exception as ex:
            if self.files:self.combo.current(self.active)
            messagebox.showerror('讀取失敗',str(ex))
            return False
        self.active=0 if reset else self.files.index(f)
        orientation=orientation_for(f)
        self.set_data(p,rgb,f.parent.name+' / '+f.name,reset,conf,orientation)
        return True

    def set_data(self,p,rgb,name,reset=False,conf=None,orientation=None):
        self.is_raw=orientation is not None
        self.raw=p
        self.caption=f'{name}  ·  {len(p):,} 點'
        self.idx=np.random.default_rng(1).choice(len(p),min(120000,len(p)),replace=False)
        self.rgb=rgb[self.idx]
        self.maps={}
        if conf is not None:
            self.maps['conf']=heatmap(conf,self.idx)
        elif self.mode.get()=='conf':
            self.mode.set('rgb')
        self.radios['conf'].config(state='normal' if conf is not None else 'disabled')
        if reset or not hasattr(self,'basis'):
            if orientation=='classroom':
                self.basis=np.array([[0,-1,0],[0,0,1],[-1,0,0]])
                self.axis_name='教室 · 順時針 90°'
            elif orientation:
                self.basis=np.array([[1,0,0],[0,0,1],[0,-1,0]])
                self.axis_name='相機座標 · R 右轉'
            else:
                self.basis=np.eye(3)
                self.axis_name='Z 朝上'
            self.orient(True)
        else:
            self.orient(False)

    def rotate_raw(self,event=None):
        if not getattr(self,"is_raw",False):
            return
        self.basis=np.array([[0,0,1],[0,1,0],[-1,0,0]])@self.basis
        self.axis_name="自訂正面 · R 右轉"
        self.orient(True)

    def orient(self,front):
        self.sample=self.raw[self.idx]@self.basis.T
        self.maps['z']=heatmap(self.raw@self.basis[2],self.idx)
        self.recolor(False)
        lo,hi=np.percentile(self.sample,[1,99],axis=0)
        self.center=(hi+lo)/2
        self.span=max(np.linalg.norm(hi-lo),1e-6)
        self.info.config(text=self.caption+'  ·  '+self.axis_name)
        if front:self.view(0,0)
        else:self.draw()

    def resize_points(self,value):
        if hasattr(self,'pending') and self.pending:
            self.r.after_cancel(self.pending)
        self.pending=self.r.after(25,self.refresh)

    def refresh(self):
        self.pending=None
        self.draw()

    def recolor(self,redraw=True):
        if not hasattr(self,'rgb'):return
        mode=self.mode.get()
        bar=self.bar
        bar.delete('all')
        if mode=='rgb':
            self.colors=self.rgb
            bar.create_text(110,20,text='RGB  ·  點雲原色',fill='#386475')
            note='可切換熱力圖比較分布' if 'conf' in self.maps else '此檔無有效信心分數，可查看高度'
        else:
            self.colors,lo,hi,missing=self.maps[mode]
            for x in range(220):
                color=LUT[round(x*255/219) if hi>lo else 128]
                bar.create_line(x,3,x,16,fill='#%02x%02x%02x'%tuple(color))
            for x,anchor,value in [(0,'w',lo),(219,'e',hi)]:
                bar.create_text(x,29,text=f'{value:.4g}',anchor=anchor,fill='#173746')
            note='信心分數' if mode=='conf' else 'Z 高度（模型單位）'
            note+=' · 藍低紅高' if hi>lo else ' · 全部相同'
            if missing:note+=' · 灰色為缺值'
        self.hint.config(text=note)
        if redraw:self.draw()

    def view(self,a,b):
        self.a=a;self.b=b; self.offset=np.zeros(2); self.mag=1.; self.draw()
    def draw(self):
        c=self.c; w,h=c.winfo_width(),c.winfo_height()
        if min(w,h)<5:return
        mat=projection(self.a,self.b)

        if not hasattr(self,'sample'):
            c.delete('all')
            c.create_text(w/2,h/2,text='請開啟 A～E 結果資料夾或單一 PLY',fill='#adcedc',font=('',15))
            return
        q=(self.sample-self.center)@mat.T
        m=min(w,h)*self.mag/self.span
        mid=np.array([w,h])/2+self.offset
        xy=np.rint(q[:,:2]*m+mid).astype(int)
        x,y=xy.T
        pixels=raster(x,y,q[:,2],self.colors,w,h,self.size.get())
        self.img=ImageTk.PhotoImage(Image.fromarray(pixels)); c.delete('all')
        c.create_image(0,0,image=self.img,anchor='nw')
    def press(self,e):
        self.start=np.array([e.x,e.y]);self.old=self.a,self.b,self.offset.copy()
    def drag(self,e):
        d=np.array([e.x,e.y])-self.start
        if np.linalg.norm(d)<4:return
        a,b,o=self.old
        if e.state&1:self.offset=o+d
        else:self.a=a-d[0]*.4; self.b=np.clip(b+d[1]*.4,-90,90)
        self.draw()
    def zoom(self,e,k):
        z=np.clip(self.mag*k,.1,80); v=np.array([e.x-self.c.winfo_width()/2,e.y-self.c.winfo_height()/2])
        self.offset=v+(self.offset-v)*z/self.mag;self.mag=z;self.draw()

if __name__ == '__main__':
    root = tk.Tk()
    viewer = Viewer(root)
    if '--smoke-test' in sys.argv:
        root.update()
        viewer.mode.set('z')
        viewer.size.set(6)
        viewer.recolor()
        root.update()
        if not hasattr(viewer, 'img'):
            raise RuntimeError('Viewer initialization failed')
        root.destroy()
    else:
        root.mainloop()
