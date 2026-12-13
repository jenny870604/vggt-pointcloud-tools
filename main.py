"""VGGT → GeoCalib → RANSAC → 原生分割與移動視窗。"""
import argparse
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime
import numpy as np

ROOT = Path(__file__).resolve().parent

def run(*args):
    subprocess.run([sys.executable, *map(str,args)], cwd=ROOT, check=True)

def first_image(folder, images):
    with np.load(folder/'prediction.npz', allow_pickle=False) as data:
        if 'image_names' not in data:
            raise ValueError('prediction.npz 缺少 image_names，請用相容的 run_vggt.py 重建')
        name = str(data['image_names'].reshape(-1)[0])
    first = images / Path(name).name
    if not first.is_file():
        raise FileNotFoundError(f'找不到第一張照片 {first}，請用 --images 指定原始照片資料夾')
    return first

def calibrate(first, dest):
    import torch
    from geocalib import GeoCalib
    model = GeoCalib().cpu().eval()
    with torch.no_grad():
        result = model.calibrate(model.load_image(str(first)).cpu())
    g = result['gravity']
    roll,pitch = torch.rad2deg(g.rp[0]).tolist()
    np.savez(dest, gravity=g.vec3d[0].detach().cpu().numpy(), roll_deg=roll,
             pitch_deg=pitch, vfov_deg=torch.rad2deg(result['camera'].vfov).item(),
             image=str(first))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--images',type=Path,default=ROOT/'my_images')
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--reuse',type=Path,help='已有 prediction.npz 和 point_cloud.ply 的資料夾')
    mode.add_argument('--edit',type=Path,help='直接編輯已校正的 PLY')
    p.add_argument('--tol',type=float,default=.012)
    p.add_argument('--flip',choices=['x','y','z','xy','xz','yz','xyz'])
    p.add_argument('--no-editor',action='store_true')
    a=p.parse_args()
    os.environ.setdefault('PYTORCH_ENABLE_MPS_FALLBACK','1')
    if a.edit:
        if a.no_editor or not a.edit.is_file():
            p.error('請指定有效 PLY，並移除 --no-editor')
        run('manual_split_move.py',a.edit.resolve())
        return
    images=a.images.resolve()
    dest=ROOT/'runs'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    dest.mkdir(parents=True)
    src=a.reuse.resolve() if a.reuse else dest
    if not a.reuse:
        print('1/4 VGGT 重建',dest,flush=True)
        run('-c','import sys, pathlib, run_vggt as m; m.IMAGE_DIR=pathlib.Path(sys.argv[1]); m.OUTPUT_DIR=pathlib.Path(sys.argv[2]); m.main()',images,dest)
    for f in ('point_cloud.ply','prediction.npz'):
        if not (src/f).is_file():
            p.error(f'找不到 {src/f}，請確認 run_vggt.py 版本及資料夾')
    first=first_image(src,images)
    print('2/4 GeoCalib 使用',first,flush=True)
    params=dest/'geocalib_params.npz'
    calibrate(first,params)
    out=dest/'point_cloud_plane_aligned.ply'
    print('3/4 支撐平面校正',flush=True)
    run('align_pointcloud_ransac.py','--ply',src/'point_cloud.ply','--params',params,
        '--out',out,'--tol',a.tol,*(['--flip',a.flip] if a.flip else []))
    if not a.no_editor:
        print('4/4 選取與移動',flush=True)
        run('manual_split_move.py',out)

if __name__=='__main__':
    main()
