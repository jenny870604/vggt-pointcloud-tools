"""Shared geometry. Each result contains rotation, translation, status and correction in degrees."""
import numpy as np

CAMERA = np.array([[1.,0,0],[0,0,1],[0,-1,0]])

def gravity_rotation(up, frame=CAMERA):
    """以相機前方在水平面的投影為 +Y，垂直向上為 +Z。"""
    up = np.asarray(up, dtype=float).reshape(3)
    length = np.linalg.norm(up)
    if not np.isfinite(length) or length < 1e-8:
        raise ValueError("gravity 必須是有限且非零的三維向量")
    z = up / length
    x = np.cross(frame[1], z)
    if np.linalg.norm(x) < 1e-6:
        x = np.cross(-frame[2], z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z])

def _candidate(points, tol):
    if len(points)<30 or not np.isfinite(points).all():
        raise ValueError("需要至少 30 個有限點")
    rng = np.random.default_rng(17)
    q = points[rng.choice(len(points), min(8000,len(points)), replace=False)]
    span = np.ptp(np.percentile(q,[2,98],axis=0),axis=0)
    scale = np.linalg.norm(span)
    if scale <= 0 or not 0 < tol < .1:
        raise ValueError("請檢查點雲或 --tol")
    eps = scale*tol
    low = q[q[:,2]<=np.percentile(q[:,2],65)]
    best = 0
    limit = np.cos(np.radians(25))
    for _ in range(800):
        a,b,c = low[rng.choice(len(low),3,replace=False)]
        n = np.cross(b-a,c-a)
        if np.linalg.norm(n)<1e-9*scale**2:
            continue
        n /= np.linalg.norm(n)
        if abs(n[2]) < limit:
            continue
        if n[2]<0:
            n = -n
        d = np.einsum("ij,j->i",q,n)-a@n
        mask = abs(d)<eps
        if mask.sum()<30 or np.mean(d < -2*eps)>.18:
            continue
        score = mask.sum()-2*(d < -2*eps).sum()
        if score>best:
            best, keep = score, mask
            winner = n.copy(), a@n
    if best<=0:
        raise ValueError("找不到可信的下方平面，請檢查原始方向或調整 --tol")
    return q, eps, limit, keep, *winner


def _finish(points, candidate, refine):
    q, eps, limit, keep, n, offset = candidate
    for _ in range(4 if refine else 0):
        if keep.mean()<.05 or keep.sum()<30:
            raise ValueError("候選點不足")
        center = q[keep].mean(0)
        _, _, V = np.linalg.svd(q[keep]-center, full_matrices=False)
        n = V[-1] if V[-1,2]>=0 else -V[-1]
        offset = center@n
        keep = abs(q@n-offset)<eps
    dist = q@n-offset
    if (n[2]<limit or keep.sum()<30 or keep.mean()<.05
            or np.mean(dist < -2*eps)>.18):
        raise ValueError("平面可靠度不足")
    # Eigenvalues of X.T @ X are squared singular values. Quality check only.
    X = q[keep]-q[keep].mean(0)
    vals = np.linalg.eigvalsh(X.T@X).clip(min=0)
    if vals[1] <= 4*vals[0]:
        raise ValueError("平面可靠度不足：內點分布過窄")
    # 最短旋轉，保留原水平朝向
    a,b,_ = np.cross(n,[0,0,1])
    K = np.array([[0,0,b],[0,0,-a],[-b,a,0]])
    B = np.eye(3)+K+K@K/(1+n[2])
    return B, np.array([0.,0.,-offset]), abs(points@n-offset)<eps


def fit_support_plane(points, tol, *, refine=True):
    points = np.asarray(points, dtype=float)
    return _finish(points, _candidate(points, tol), refine)


def _pair(points, R, tol):
    cloud = points @ R.T
    try:
        candidate = _candidate(cloud, tol)
    except ValueError as exc:
        return [(None, None, str(exc), None)]*2
    results = []
    for refine in (False, True):
        try:
            M, t, _ = _finish(cloud, candidate, refine)
            delta = float(np.degrees(np.arccos(M[2,2].clip(-1,1))))
            results.append((M@R, t, "OK", delta))
        except (ValueError, np.linalg.LinAlgError) as exc:
            results.append((None, None, str(exc), None))
    return results


def compare(points, up, tol, max_angle, frame=CAMERA):
    G = gravity_rotation(up, frame)
    zero = np.zeros(3)
    C0, C = _pair(points, frame, tol)
    D0, D = _pair(points, G, tol)
    if D[0] is None:
        E = (G, zero, "B: D failed", None)
    elif D[3] > max_angle:
        E = (G, zero, "B: over limit", D[3])
    else:
        E = (*D[:2], "D", D[3])
    return dict(A=(frame, zero, "input", None), B=(G, zero, "gravity", None),
                C0=C0, C=C, D0=D0, D=D, E=E)
