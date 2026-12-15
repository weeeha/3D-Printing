"""Tiny signed-distance toolkit for chunky, smooth printable figures.

Shapes are functions of three float32 grids (X, Y, Z) returning distance in mm
(negative inside). Parts are blended with a smooth minimum so joints get soft
fillets, then the field is meshed with marching cubes. All units mm, Z up,
figures face -Y.
"""
import numpy as np


class Shape:
    def __init__(self, f, lo, hi):
        self.f, self.lo, self.hi = f, np.asarray(lo, float), np.asarray(hi, float)

    def __call__(self, X, Y, Z):
        return self.f(X, Y, Z)

    # boolean helpers ------------------------------------------------------
    def blend(self, other, k=2.0):
        return Shape(lambda X, Y, Z: smin(self(X, Y, Z), other(X, Y, Z), k),
                     np.minimum(self.lo, other.lo), np.maximum(self.hi, other.hi))

    def cut(self, other, k=0.6):
        return Shape(lambda X, Y, Z: smax(self(X, Y, Z), -other(X, Y, Z), k),
                     self.lo, self.hi)

    def floor(self, z0=0.0):
        """Flat bottom at z0 (for figures that stand on a shelf)."""
        lo = self.lo.copy(); lo[2] = max(lo[2], z0)
        return Shape(lambda X, Y, Z: np.maximum(self(X, Y, Z), z0 - Z), lo, self.hi)


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def union(shapes, k=2.0):
    out = shapes[0]
    for s in shapes[1:]:
        out = out.blend(s, k)
    return out


def rot(rx=0, ry=0, rz=0):
    """Rotation matrix from degrees, applied X then Y then Z."""
    rx, ry, rz = np.radians([rx, ry, rz])
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def _local(X, Y, Z, c, R):
    dx, dy, dz = X - c[0], Y - c[1], Z - c[2]
    # inverse rotation = transpose
    return (R[0, 0] * dx + R[1, 0] * dy + R[2, 0] * dz,
            R[0, 1] * dx + R[1, 1] * dy + R[2, 1] * dz,
            R[0, 2] * dx + R[1, 2] * dy + R[2, 2] * dz)


def sphere(c, r):
    c = np.asarray(c, float)
    return Shape(lambda X, Y, Z: np.sqrt((X - c[0])**2 + (Y - c[1])**2 + (Z - c[2])**2) - r,
                 c - r, c + r)


def ellipsoid(c, radii, R=None):
    c, rad = np.asarray(c, float), np.asarray(radii, float)
    R = np.eye(3) if R is None else R

    def f(X, Y, Z):
        x, y, z = _local(X, Y, Z, c, R)
        k0 = np.sqrt((x / rad[0])**2 + (y / rad[1])**2 + (z / rad[2])**2)
        k1 = np.sqrt((x / rad[0]**2)**2 + (y / rad[1]**2)**2 + (z / rad[2]**2)**2)
        return k0 * (k0 - 1.0) / np.maximum(k1, 1e-6)
    m = rad.max()
    return Shape(f, c - m, c + m)


def capsule(a, b, r1, r2=None):
    """Round cone: sphere r1 at a swept to sphere r2 at b."""
    r2 = r1 if r2 is None else r2
    a, b = np.asarray(a, float), np.asarray(b, float)
    ba = b - a
    L2 = ba @ ba

    def f(X, Y, Z):
        px, py, pz = X - a[0], Y - a[1], Z - a[2]
        h = np.clip((px * ba[0] + py * ba[1] + pz * ba[2]) / L2, 0, 1)
        d = np.sqrt((px - ba[0] * h)**2 + (py - ba[1] * h)**2 + (pz - ba[2] * h)**2)
        return d - (r1 + (r2 - r1) * h)
    m = max(r1, r2)
    return Shape(f, np.minimum(a, b) - m, np.maximum(a, b) + m)


def chain(points, radii, k=1.0):
    """Tapered tube through a list of points (one radius per point)."""
    parts = [capsule(points[i], points[i + 1], radii[i], radii[i + 1])
             for i in range(len(points) - 1)]
    return union(parts, k)


def arc(c, axis, R, r, a0, a1, r_end=None, width=None, round_=0.6):
    """Tube (or flat band when width is given) along a circular arc.

    axis: 'x' (arc in YZ plane, angle 0 = +Y, 90 = +Z), 'y' (XZ, 0 = +X, 90 = +Z)
    or 'z' (XY). r = tube radius, or band half-thickness when width is set.
    a0 < a1 in degrees, swept counter-clockwise.
    """
    c = np.asarray(c, float)
    t0, t1 = np.radians(a0), np.radians(a1)
    r_end = r if r_end is None else r_end

    def f(X, Y, Z):
        if axis == 'x':
            u, v, w = Y - c[1], Z - c[2], X - c[0]
        elif axis == 'y':
            u, v, w = X - c[0], Z - c[2], Y - c[1]
        else:
            u, v, w = X - c[0], Y - c[1], Z - c[2]
        t = np.arctan2(v, u)
        # unwrap into [t0, t0 + 2pi)
        t = t0 + np.mod(t - t0, 2 * np.pi)
        mid = 0.5 * (t1 + t0) + np.pi  # opposite of arc middle
        tc = np.where(t <= t1, t, np.where(t < mid, t1, t0))
        s = (tc - t0) / max(t1 - t0, 1e-6)
        rr = r + (r_end - r) * s
        qu, qv = R * np.cos(tc), R * np.sin(tc)
        if width is None:
            return np.sqrt((u - qu)**2 + (v - qv)**2 + w**2) - rr
        d2 = np.sqrt((u - qu)**2 + (v - qv)**2)
        a = d2 - (rr - round_)
        b = np.abs(w) - (width / 2 - round_)
        return (np.sqrt(np.maximum(a, 0)**2 + np.maximum(b, 0)**2)
                + np.minimum(np.maximum(a, b), 0) - round_)
    m = R + max(r, r_end) + (width or 0)
    return Shape(f, c - m, c + m)


# ---------------------------------------------------------------------------
def mesh(shape, step=0.3, pad=1.5):
    """Mesh a shape with marching cubes; returns (verts, faces)."""
    from skimage.measure import marching_cubes
    lo, hi = shape.lo - pad + 0.37 * step, shape.hi + pad  # offset: no grid plane on a flat face
    xs = np.arange(lo[0], hi[0] + step, step, dtype=np.float32)
    ys = np.arange(lo[1], hi[1] + step, step, dtype=np.float32)
    zs = np.arange(lo[2], hi[2] + step, step, dtype=np.float32)
    vol = np.empty((len(xs), len(ys), len(zs)), np.float32)
    Y2, Z2 = np.meshgrid(ys, zs, indexing='ij')
    # evaluate in X slabs to keep memory flat
    for i0 in range(0, len(xs), 24):
        X3 = xs[i0:i0 + 24, None, None] + 0 * Y2[None]
        Y3 = np.broadcast_to(Y2[None], X3.shape)
        Z3 = np.broadcast_to(Z2[None], X3.shape)
        vol[i0:i0 + 24] = shape(X3, Y3, Z3)
    vol[[0, -1], :, :] = np.abs(vol[[0, -1], :, :]) + 1
    vol[:, [0, -1], :] = np.abs(vol[:, [0, -1], :]) + 1
    vol[:, :, [0, -1]] = np.abs(vol[:, :, [0, -1]]) + 1
    v, f, _, _ = marching_cubes(vol, 0.0, spacing=(step, step, step))
    v += lo.astype(np.float32)
    return v, f
