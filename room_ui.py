"""Local viewer for vggt-pointcloud-tools. Run beside run_all.py."""
import os
from run_paths import OUTPUTS, new_run, owner
import sys, subprocess, threading, queue
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import numpy as np
from PIL import Image, ImageTk
from plyfile import PlyData, PlyElement

ROOT = Path(__file__).resolve().parent
METHODS = dict(A="VGGT", B="GeoCalib", C0="RANSAC", C="RANSAC + SVD", D0="GeoCalib + RANSAC", D="GeoCalib + RANSAC + SVD", E="自動選擇 B / D")

def read(path):
    v = PlyData.read(str(path))['vertex'].data
    p = np.column_stack([v[k] for k in 'xyz']).astype(float)
    rgb = np.column_stack([v[k] for k in ('red','green','blue')]) if 'red' in v.dtype.names else np.full(p.shape,190)
    good = np.isfinite(p).all(1)
    if good.sum()<2: raise ValueError("有效點不足")
    return p[good], rgb[good].clip(0,255).astype('u1')

def save(path,p,rgb):
    a=np.empty(len(p),dtype=[(k,'f8') for k in 'xyz']+[(k,'u1') for k in ('red','green','blue')])
    for k,x in zip(a.dtype.names, (*p.T,*rgb.T)): a[k]=x
    PlyData([PlyElement.describe(a,'vertex')]).write(str(path))

def dimensions(a,b,scale):
    x,y,z=(np.asarray(a)-b)*scale
    return np.linalg.norm([x,y,z]),np.hypot(x,y),abs(z)

def factor(points,cm):
    length=np.linalg.norm(points[0]-points[1])
    if not np.isfinite(length) or length<=1e-10 or not np.isfinite(cm) or cm<=0:
        raise ValueError("請選兩個不同的有效點並輸入正數")
    return cm/length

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

def rectangle(points,length,width):
    """Fit one uniform scale by least squares over four ordered edges."""
    q=np.asarray(points,dtype=float)
    if q.shape!=(4,3) or not np.isfinite(q).all() or not all(np.isfinite(x) and x>0 for x in (length,width)):
        raise ValueError('請輸入正數並選四個有效角點')
    edges=np.roll(q,-1,axis=0)-q
    d=np.linalg.norm(edges,axis=1)
    if min(d)<1e-10:raise ValueError('角點重複，請重新選點')
    normals=np.cross(edges,np.roll(edges,-1,axis=0))
    if np.any(normals@normals.sum(axis=0)<=0):
        raise ValueError('角點順序有誤，請沿矩形周圍依序點選，避免交叉')
    target=np.array([length,width,length,width])
    scale=d@target/(d@d)
    ratios=target/d
    err=max(abs(d*scale/target-1))*100
    return scale,ratios,err

class Viewer:
    def __init__(self,r):
        self.r=r; r.title("RoomScale   /   VGGT × GeoCalib"); r.geometry("1120x760")
        self.folder=None; self.busy=False; self.messages=queue.Queue()
        side=tk.Frame(r,bg='#f1f5f6',width=280); side.pack(side='left',fill='y')
        def label(s,size=12):
            t=tk.Label(side,text=s,bg='#f1f5f6',fg='#173746',font=('',size,'bold'),justify='left',wraplength=250)
            t.pack(anchor='w',padx=16,pady=1); return t
        def btn(s,fn):
            t=ttk.Button(side,text=s,command=fn); t.pack(fill='x',padx=12,pady=1); return t
        label('RoomScale',23); label("01    場景與校正")
        self.runbtn=btn('從 my_images 重建與校正',self.run)
        btn('開啟 A～E 結果資料夾',self.open_folder)
        btn('開啟單一 PLY',self.single)
        self.combo=ttk.Combobox(side,state='readonly',width=27); self.combo.pack(pady=2,padx=12)
        self.combo.bind('<<ComboboxSelected>>',lambda e:self.load(self.files[self.combo.current()]))
        label("02    已知長度校正（cm）")
        self.mode=tk.IntVar(value=2)
        self.cm=tk.StringVar(); self.width=tk.StringVar()
        row=ttk.Frame(side);row.pack()
        for n,title in [(2,'兩點 · 線段'),(4,'四點 · 矩形')]:
            ttk.Radiobutton(row,text=title,variable=self.mode,value=n,command=self.switch).pack(side='left',padx=5)
        row=ttk.Frame(side);row.pack(pady=3)
        ttk.Label(row,text='長').pack(side='left')
        ttk.Entry(row,textvariable=self.cm,width=8).pack(side='left')
        ttk.Label(row,text='  寬').pack(side='left')
        self.wentry=ttk.Entry(row,textvariable=self.width,width=8,state='disabled')
        self.wentry.pack(side='left')
        self.hint=label('輸入長度，點選線段兩端',11)
        btn('套用點雲選點',self.calibrate)
        btn('從影像選點（NPZ）',self.photo)
        self.status=label('未校正')
        label('03    空間測量')
        btn('清除選點（保留比例尺）',self.clear)
        self.result=label('請點選兩點',13)
        top=tk.Frame(r); top.pack(fill='x')
        for title,a,b in [('斜視',28,26),('俯視',0,90),('正面',0,0),('側面',90,0)]:
            ttk.Button(top,text=title,command=lambda x=a,y=b:self.view(x,y)).pack(side='left')
        self.info=tk.Label(r,anchor='w'); self.info.pack(fill='x')
        self.log=tk.Text(r,height=3,bg='#132e40',fg='#9adbd4',wrap='word'); self.log.pack(side='bottom',fill='x')
        self.c=c=tk.Canvas(r,bg='#0c1b28',highlightthickness=0); c.pack(fill='both',expand=True)
        c.bind('<Configure>',lambda e:self.draw())
        c.bind('<Button-1>',self.press); c.bind('<B1-Motion>',self.drag); c.bind('<ButtonRelease-1>',self.pick)
        c.bind('<MouseWheel>',lambda e:self.zoom(e,1.13 if e.delta>0 else 1/1.13))
        for n,k in [(4,1.13),(5,1/1.13)]: c.bind(f'<Button-{n}>',lambda e,k=k:self.zoom(e,k))
        self.example(); self.poll()
        self.note('點一下選點，拖曳旋轉，Shift＋拖曳平移，滾輪縮放。第三次點擊開始新測量。')

    def note(self,s):
        self.log.insert('end',str(s)+'\n'); self.log.see('end')
    def example(self):
        self.frames=None; self.files=[]; self.combo.set(''); self.combo['values']=()
        self.set_data(*demo(),'合成示範  ·  桌寬 120 cm  /  高 75 cm',100.)
    def single(self):
        f=filedialog.askopenfilename(filetypes=[('PLY','*.ply')])
        if f:
            self.combo.set(''); self.combo['values']=(); self.load(Path(f))
    def open_folder(self,path=None):
        if not path: path=filedialog.askdirectory(initialdir=OUTPUTS)
        if not path:return
        path=Path(path)
        if (path/'alignment').is_dir():
            options=sorted((path/'alignment').glob('*/B.ply'))
            if options:path=options[-1].parent
        files=[Path(path)/(k+'.ply') for k in METHODS if (Path(path)/(k+'.ply')).exists()]
        if not files: return messagebox.showerror('找不到點雲','請選直接含有 A.ply、B.ply 等檔案的資料夾')
        self.files=files
        self.combo['values']=[f.stem+'   '+METHODS[f.stem] for f in files]
        self.combo.current(len(files)-1); self.load(files[-1])
    def load(self,f):
        try:
            self.set_data(*read(f),f.parent.name+' / '+f.name,None)
            run=owner(f.parent)
            self.frames=run/'frames' if run else None
        except Exception as ex:messagebox.showerror('讀取失敗',str(ex))
    def set_data(self,p,rgb,name,scale):
        self.p=p; self.rgb=rgb; self.scale=scale
        self.reference='合成示範' if scale else ''
        self.cm.set(''); self.width.set(''); self.mode.set(2); self.controls()
        idx=np.random.default_rng(1).choice(len(p),min(120000,len(p)),replace=False)
        self.sample=p[idx]; self.colors=rgb[idx]
        lo,hi=np.percentile(self.sample,[1,99],axis=0)
        self.center=(hi+lo)/2; self.span=max(np.linalg.norm(hi-lo),1e-6)
        self.info.config(text=f'  {name}    ·    {len(p):,} 點    ·    Z 軸朝上')
        self.sel=[]; self.view(28,26); self.update()
    def view(self,a,b):
        self.a=a;self.b=b; self.offset=np.zeros(2); self.mag=1.; self.draw()
    def draw(self):
        c=self.c; w,h=c.winfo_width(),c.winfo_height()
        if min(w,h)<5:return
        mat=projection(self.a,self.b)
        q=(self.sample-self.center)@mat.T
        m=min(w,h)*self.mag/self.span
        mid=np.array([w,h])/2+self.offset
        xy=np.rint(q[:,:2]*m+mid).astype(int)
        x,y=xy.T
        good=np.where((x>=0)&(x<w-1)&(y>=0)&(y<h-1))[0]
        ids=good[np.argsort(q[good,2])]
        pixels=np.full((h,w,3),[12,27,40],dtype='u1')
        self.hit=np.full((h,w),-1,dtype=int)
        for i,j in [(0,0),(1,0),(0,1),(1,1)]:
            pixels[y[ids]+j,x[ids]+i]=self.colors[ids]
            self.hit[y[ids]+j,x[ids]+i]=ids
        self.img=ImageTk.PhotoImage(Image.fromarray(pixels)); c.delete('all')
        c.create_image(0,0,image=self.img,anchor='nw')
        dots=[]
        for n,p in enumerate(self.sel):
            u,v=((p-self.center)@mat.T)[:2]*m+mid; dots.extend([u,v])
            c.create_oval(u-5,v-5,u+5,v+5,fill='#46f4d8')
            c.create_text(u+10,v-12,text=str(n+1),fill='white')
        if len(dots)>4:
            c.create_line(*(dots+dots[:2] if len(dots)==8 else dots),fill='#46f4d8',width=2)
        if len(dots)==4:c.create_line(*dots,fill='#46f4d8',width=2)
    def press(self,e):
        self.start=np.array([e.x,e.y]);self.old=self.a,self.b,self.offset.copy();self.moved=False
    def drag(self,e):
        d=np.array([e.x,e.y])-self.start
        if np.linalg.norm(d)<4:return
        self.moved=True;a,b,o=self.old
        if e.state&1:self.offset=o+d
        else:self.a=a-d[0]*.4; self.b=np.clip(b+d[1]*.4,-90,90)
        self.draw()
    def zoom(self,e,k):
        z=np.clip(self.mag*k,.1,80); v=np.array([e.x-self.c.winfo_width()/2,e.y-self.c.winfo_height()/2])
        self.offset=v+(self.offset-v)*z/self.mag;self.mag=z;self.draw()
    def pick(self,e):
        if self.moved:return
        y,x=np.ogrid[max(0,e.y-6):min(self.hit.shape[0],e.y+7),max(0,e.x-6):min(self.hit.shape[1],e.x+7)]
        a=self.hit[y,x]; d=(y-e.y)**2+(x-e.x)**2
        if not np.any(a>=0):return self.note('附近沒有顯示點，請放大或換角度。')
        i=a.flat[np.where(a>=0,d,999).argmin()]
        if len(self.sel)==self.mode.get():
            if self.mode.get()==4:return self.note('四點已選好，請套用或清除選點。')
            self.sel=[]
        self.sel.append(self.sample[i]);self.update();self.draw()
    def controls(self):
        four=self.mode.get()==4
        self.wentry.config(state='normal' if four else 'disabled')
        self.hint.config(text='沿四角依序點選，1→2 長、2→3 寬' if four else '輸入長度，點選線段兩端')
    def switch(self):
        self.controls();self.clear()
    def clear(self):
        self.sel=[];self.update();self.draw()
    def update(self):
        self.status.config(text=f'{self.reference}\n{self.scale:.5g} cm / 單位' if self.scale else '未校正 · 模型單位')
        t='再點另一端' if self.sel else ('請點選待測物的兩端' if self.scale else '請先校正比例尺')
        if self.mode.get()==4:
            t=f'已選 {len(self.sel)} / 4 角' if len(self.sel)<4 else '四角已選好，請套用點雲選點'
        elif len(self.sel)==2:
            a,b,c=dimensions(*self.sel,self.scale or 1.)
            t=f'直線  {a:.3f}'+(' cm' if self.scale else ' 單位')+f'\n水平  {b:.3f}    高差  {c:.3f}'
        self.result.config(text=t)
    def length_cm(self):
        try:
            length=float(self.cm.get().strip())
            if np.isfinite(length) and length>0:
                return length
        except ValueError:
            pass
        raise ValueError('請在上方填入大於 0 的公分數，例如桌寬 120，僅填數字。')

    def sizes(self):
        length=self.length_cm()
        if self.mode.get()==2:return length
        try:
            w=float(self.width.get())
            if np.isfinite(w) and w>0:return length,w
        except ValueError:pass
        raise ValueError('請輸入大於 0 的寬度（cm）')

    def apply_reference(self,pts,length,source,parent):
        if isinstance(length,tuple):
            scale,r,err=rectangle(pts,*length)
            desc=f'四點 {length[0]:g} × {length[1]:g} cm'
            detail=(f'長邊比例  {r[0]:.5g}、{r[2]:.5g}\n寬邊比例  {r[1]:.5g}、{r[3]:.5g}\n'
                    f'四邊最大相對偏差 {err:.2f}%（僅供檢查選點）\n')
            if err>10:detail+='偏差超過 10%，建議先確認長寬順序及深度。\n'
        else:
            scale=factor(pts,length)
            desc=f'兩點 {length:g} cm'
            detail=''
        if not np.isfinite(scale) or scale<=0:raise ValueError('比例異常，請重新選點')
        prompt=f'{desc}\n{detail}統一比例 {scale:.6g} cm / 單位。套用至整個場景？'
        if not messagebox.askyesno('確認參考長度',prompt,parent=parent):
            return False
        self.scale=scale
        self.reference=f'{source} · {desc}'
        self.mode.set(2);self.controls()
        self.clear()
        self.note('校正完成，請改點其他物件的兩端測量。')
        return True

    def calibrate(self):
        try:
            if len(self.sel)!=self.mode.get():raise ValueError(f'請先選取 {self.mode.get()} 個點')
            self.apply_reference(self.sel,self.sizes(),'點雲',self.r)
        except Exception as ex:messagebox.showerror('校正失敗',str(ex))
    def photo(self):
        try:length=self.sizes(); count=self.mode.get()
        except ValueError as ex:return messagebox.showerror('請輸入參考長度',str(ex))
        f=filedialog.askopenfilename(initialdir=self.frames or ROOT,filetypes=[('RGB + XYZ','*.npz')])
        if not f:return
        try:
            if self.frames and Path(f).resolve().parent!=self.frames.resolve():
                raise ValueError('請選擇同一次重建的 frames 檔案')
            with np.load(f,allow_pickle=False) as z: im=z['rgb'];xyz=z['xyz']
            if im.shape!=xyz.shape or im.ndim!=3 or im.shape[-1]!=3:raise ValueError('需要相同 H×W×3 的 rgb 與 xyz')
            if not messagebox.askyesno('確認來源','這張影像的 xyz 和目前點雲來自同一次 VGGT 推論，且沒有額外縮放嗎？'):return
            win=tk.Toplevel(self.r);win.title('沿矩形依序點四角，1→2 長、2→3 寬' if count==4 else '點選線段兩端')
            h,w=im.shape[:2]; m=min(980/w,620/h)
            size=(int(w*m),int(h*m))
            cv=tk.Canvas(win,width=size[0],height=size[1],highlightthickness=0);cv.pack()
            cv.img=ImageTk.PhotoImage(Image.fromarray(im).resize(size))
            cv.create_image(0,0,image=cv.img,anchor='nw')
            pts=[]
            marks=[]
            def reset(e=None):pts.clear();marks.clear();cv.delete('dot')
            ttk.Button(win,text='清除影像選點',command=reset).pack()
            def click(e):
                i=min(h-1,int(e.y*h/size[1])); j=min(w-1,int(e.x*w/size[0]))
                pts.append(xyz[i,j].astype(float))
                cv.create_oval(e.x-4,e.y-4,e.x+4,e.y+4,fill='red',tags='dot')
                marks.extend([e.x,e.y])
                cv.create_text(e.x+9,e.y+10,text=str(len(pts)),fill='red',tags='dot')
                if len(pts)>1:cv.create_line(*marks[-4:],fill='red',tags='dot')
                if len(pts)==count:
                    if count==4:cv.create_line(*(marks[-2:]+marks[:2]),fill='red',tags='dot')
                    cv.update_idletasks()
                    try:
                        if self.apply_reference(pts,length,'影像',win):
                            win.destroy()
                            return
                    except ValueError as ex:
                        messagebox.showerror('無效點',str(ex),parent=win)
                    reset()
            cv.bind('<Button-1>',click);cv.bind('<Button-3>',reset);win.grab_set()
        except Exception as ex:messagebox.showerror('請使用 run_vggt.py 的 frames 輸出',str(ex))
    def run(self):
        if self.busy:return
        if not messagebox.askyesno('執行原專案','將從 my_images 重建並校正，結果存入 outputs 的新資料夾。確定開始？'):return
        self.busy=True;self.runbtn.config(state='disabled')
        threading.Thread(target=self.worker,daemon=True).start()
    def worker(self):
        try:
            scripts=['run_vggt.py','run_geocalib.py','run_all.py']
            if not all((ROOT/f).is_file() for f in scripts):raise ValueError('請把 room_ui.py 放在 run_all.py 同層，並確認三支程式都在。')
            if not (ROOT/'my_images').is_dir():raise ValueError('缺少 my_images')
            run=new_run()
            env=dict(os.environ,ROOMSCALE_RUN=str(run),MPLBACKEND='Agg')
            self.messages.put(str(run))
            for f in scripts:
                self.messages.put('開始 '+f)
                with subprocess.Popen([sys.executable,'-u',f],cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace') as proc:
                    for line in proc.stdout:self.messages.put(line.strip())
                    if proc.wait():raise RuntimeError(f+' 執行失敗，請查看紀錄')
            results=sorted((run/'alignment').glob('*/B.ply'))
            if not results:raise ValueError('未找到新 B.ply')
            self.messages.put(results[-1].parent)
        except Exception as ex:self.messages.put(str(ex))
        finally:self.messages.put(None)
    def poll(self):
        for _ in range(80):
            if self.messages.empty():break
            v=self.messages.get()
            if v is None:self.busy=False;self.runbtn.config(state='normal')
            elif isinstance(v,Path):self.open_folder(v)
            else:self.note(v)
        self.r.after(150,self.poll)

if __name__=='__main__':
    root=tk.Tk();Viewer(root);root.mainloop()
