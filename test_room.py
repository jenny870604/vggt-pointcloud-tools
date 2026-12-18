from room_ui import *
from export_frames import export_frames
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    p,rgb=demo()
    f=Path(tmp)/'sample.ply'
    save(f,p,rgb)
    a,b=read(f)
    assert np.allclose(a,p) and np.array_equal(b,rgb)
    assert np.allclose(dimensions([0,0,0],np.array([3,4,12]),2),[26,10,24])
    assert np.allclose(projection(23,40)@projection(23,40).T,np.eye(3))
    xyz=np.zeros((1,1,3,5,3));xyz[0,0,0,4,0]=.297
    d=export_frames(np.ones((1,1,3,3,5)),xyz,tmp)
    with np.load(d/'frame_000.npz') as z:
        assert z['rgb'].shape==(3,5,3)
        assert np.isclose(factor(z['xyz'][0,[0,4]],29.7),100)
    try:factor(np.zeros((2,3)),29.7)
    except ValueError:pass
    else:raise AssertionError
print('PASS')
# Headless smoke test for renderer and click handling
from unittest.mock import MagicMock, patch
from types import SimpleNamespace
v=Viewer.__new__(Viewer)
v.mode=MagicMock();v.mode.get.return_value=2;v.width=MagicMock();v.wentry=MagicMock();v.hint=MagicMock()
for field in ['cm','c','info','result','status','combo','log']:setattr(v,field,MagicMock())
v.c.winfo_width.return_value=720
v.c.winfo_height.return_value=520
with patch.object(ImageTk,'PhotoImage',side_effect=lambda x:x):
    v.example()
    for angle in [(0,90),(0,0),(90,0),(28,26)]:
        v.view(*angle)
        y,x=np.where(v.hit>=0)
        v.clear()
        for i in [0,-1]:
            e=SimpleNamespace(x=x[i],y=y[i])
            v.press(e);v.pick(e)
        assert len(v.sel)==2
print('Renderer / clicks PASS')
v.r=MagicMock()
with patch.object(ImageTk,'PhotoImage',side_effect=lambda x:x),patch.object(messagebox,'askyesno',return_value=True):
    for value,source in [('120','點雲'),('35.5','影像')]:
        v.cm.get.return_value=value
        v.apply_reference(np.array([[0,0,0],[0,2,0]]),v.length_cm(),source,v.r)
        assert v.scale==float(value)/2
    for bad in ('','0','-1','nan','inf','20cm'):
        v.cm.get.return_value=bad
        try:v.length_cm()
        except ValueError:pass
        else:raise AssertionError
print('Custom lengths PASS')
q=np.array([[0.,0,0],[1.2,0,0],[1.2,.6,0],[0,.6,0]])@projection(17,27)+3
s,r,e=rectangle(q,120,60)
assert np.allclose(r,100) and np.isclose(s,100) and e<1e-8
for bad in (q[[0,2,1,3]],q[[0,1,1,3]]):
    try:rectangle(bad,120,60)
    except ValueError:pass
    else:raise AssertionError
with patch.object(ImageTk,'PhotoImage',side_effect=lambda x:x),patch.object(messagebox,'askyesno',return_value=True):
    for src in ['點雲','影像']:
        v.mode.get.return_value=4
        v.cm.get.return_value='120';v.width.get.return_value='60'
        v.sel=list(q);v.draw();v.update()
        assert v.apply_reference(q,v.sizes(),src,v.r)
        assert np.isclose(v.scale,100) and not v.sel
        v.mode.set.assert_called_with(2)
print('Four corners PASS')
