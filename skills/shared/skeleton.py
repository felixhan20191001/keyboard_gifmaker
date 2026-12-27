"""Periodic controls, weighted skeleton poses and two-link inverse kinematics.

All joint positions are in the same rest-image coordinate system, y down.
A pose maps a rest point to its current world point, including inherited motion.
"""
import math
import numpy as np


def mode(scene):
    if type(scene.get("held")) is not bool or scene.get("motion") not in ("idle", "complex"):
        raise ValueError("Declare held (boolean) and motion (idle or complex)")
    rig = scene.get("rig", "full")
    if rig == "local" and not scene["held"] and scene["motion"] == "idle":
        return rig
    if rig != "full":
        raise ValueError("Only unheld idle scenes can opt into rig=local")
    return rig


def idle_profile(seconds):
    """Reusable Red Moon Queen timing. Apply amplitudes and pivots in the target rig."""
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Loop duration must be positive")

    def curve(period, phase, rise=.48):
        cycles = max(1, math.floor(seconds / period + .5))
        return dict(cycles=cycles, phase=phase,
                    keys=[[0,-1,[.37,0,.57,1]], [rise,1,[.38,0,.64,1]], [1,-1]])

    tracks = dict(inhale=curve(4,.17,.43), sway=curve(8,.24), look=curve(4,.39),
                  gust=curve(8/3,.26,.4), breeze=curve(4,.57,.51),
                  offer=curve(4,.031,.45), nod=curve(8,.68))
    springs = [
        dict(input="inhale", links=[["bobL",.82,.62,1]]),
        dict(input="inhale", links=[["bobR",.88,.66,1]]),
        dict(input="inhale", links=[["breathHead",1.42,.85,1]]),
        dict(input="offer", links=[["silk1",1.19,.8,1],["silk2",.79,.69,1]]),
        dict(input="gust", links=[["air1",1.2,.71,1],["air2",1.05,.72,1],["air3",.83,.72,1]]),
        dict(input="breeze", links=[["skirt1",.87,.67,1],["skirt2",.73,.67,1]]),
        dict(input="look", links=[["hang1",1.11,.53,1],["hang2",.95,.59,1]]),
    ]
    return dict(tracks=tracks, springs=springs)


def bezier(x, handles):
    """Invert monotone Bezier time before evaluating the value component."""
    a, b, c, d = handles
    if not (0 <= a <= 1 and 0 <= c <= 1):
        raise ValueError("Time handles must be within [0,1]")
    def cubic(t, u, v):
        return 3*t*(1-t)*((1-t)*u + t*v) + t**3
    lo, hi = 0., 1.
    for _ in range(30):
        mid = (lo + hi) / 2
        if cubic(mid, a, c) < x:
            lo = mid
        else:
            hi = mid
    return cubic((lo+hi)/2, b, d) if 0 < x < 1 else x


def track(spec, phases):
    keys = spec["keys"]
    cycles = spec.get("cycles", 1)
    if (len(keys) < 2 or keys[0][0] != 0 or keys[-1][0] != 1 or
            keys[0][1] != keys[-1][1] or not isinstance(cycles, int) or cycles < 1 or
            any(a[0] >= b[0] for a, b in zip(keys, keys[1:]))):
        raise ValueError("Use increasing, closed 0..1 keys and positive integer cycles")
    def sample(t):
        for a, b in zip(keys, keys[1:]):
            if t <= b[0]:
                x = (t-a[0])/(b[0]-a[0])
                y = bezier(x, a[2] if len(a) > 2 else [.38, 0, .62, 1])
                return a[1] + y*(b[1]-a[1])
    u = (phases*cycles + spec.get("phase", 0)) % 1
    return spec.get("bias", 0) + spec.get("amplitude", 1)*np.array([sample(t) for t in u])


def signals(scene, n, fps):
    # The end sample repeats phase zero. Solve the steady-state, periodic
    # damped spring in frequency space so there is no startup transient.
    count = n - 1
    phases = np.arange(count) / count
    out = {k: track(v, phases) for k, v in scene.get("tracks", {}).items()}
    for chain in scene.get("springs", []):
        src = out[chain["input"]]
        for name, hz, damping, gain in chain["links"]:
            if hz <= 0 or damping <= 0 or name in out:
                raise ValueError(f"Invalid spring {name}")
            r = np.fft.rfftfreq(count, 1/fps) / hz
            response = gain / (1 - r*r + 2j*damping*r)
            src = np.fft.irfft(np.fft.rfft(src)*response, n=count)
            out[name] = src
    if any(not np.isfinite(v).all() for v in out.values()):
        raise ValueError("Non-finite motion")
    return out


def transform(pivot, dest, angle):
    c, s = math.cos(angle), math.sin(angle)
    mat = np.array([[c,-s,0.], [s,c,0.], [0.,0.,1.]])
    mat[:2,2] = dest - mat[:2,:2] @ pivot
    return mat


def point(mat, p):
    return mat[:2,:2] @ p + mat[:2,2]


def angle(v):
    return math.atan2(v[1], v[0])


def solve(a, b, c, start, goal, bend):
    """Return rigid rest-to-world transforms and a joint, never stretch bones."""
    u, v = b-a, c-b
    r, s = np.linalg.norm(u), np.linalg.norm(v)
    length = np.linalg.norm(goal-start)
    if min(r, s, length) < 1e-6 or length < abs(r-s)-1e-6 or length > r+s+1e-6:
        raise ValueError(f"Unreachable IK target ({length:.2f} vs {abs(r-s):.2f}..{r+s:.2f})")
    axis = (goal-start)/length
    along = (length*length + r*r - s*s)/(2*length)
    joint = start + along*axis + bend*math.sqrt(max(0, r*r - along*along))*np.array([-axis[1], axis[0]])
    return (transform(a, start, angle(joint-start)-angle(u)),
            transform(b, joint, angle(goal-joint)-angle(v)), joint)


def pose(scene, values):
    mats = {"world": np.eye(3)}
    joints = {}
    def put(name, mat):
        if name in mats or not np.isfinite(mat).all():
            raise ValueError(f"Invalid or duplicate bone {name}")
        mats[name] = mat

    def val(expr):
        # Constants, named tracks, or a sum of weighted channels.
        if isinstance(expr, dict):
            return sum(values[k] * v for k, v in expr.items())
        return values[expr] if isinstance(expr, str) else expr

    for bone in scene["bones"]:
        base = mats[bone.get("parent", "world")]
        name = bone["name"]
        pivot = np.array(bone["pivot"], float)
        delta = np.array([val(bone.get(k, 0)) for k in ("x", "y")])
        turn = math.radians(val(bone.get("angle", 0)))
        if "ik" not in bone:
            put(name, base @ transform(pivot, pivot+delta, turn))
            continue

        ik = bone["ik"]
        mid, tip = np.array(ik["joint"], float), np.array(ik["end"], float)
        start = point(base, pivot)
        ref = mats[ik.get("targetParent", "world")]
        goal = point(ref, np.array(ik.get("target", tip)) + delta)
        cross = (tip[0]-pivot[0])*(mid[1]-pivot[1]) - (tip[1]-pivot[1])*(mid[0]-pivot[0])
        side = ik.get("bend", int(np.sign(cross)))
        if side not in (-1, 1):
            raise ValueError("Provide bend ±1 for a straight rest chain")
        upper, lower, joint = solve(pivot, mid, tip, start, goal, side)
        put(name, upper)
        put(ik["lower"], lower)
        put(ik["effector"], transform(tip, goal, turn + angle(ref[:2,0])))
        joints[name] = {"start": start.tolist(), "joint": joint.tolist(), "end": goal.tolist(),
                        "error": float(np.linalg.norm(point(lower, tip)-goal))}
    return mats, joints


def timeline(scene):
    n, fps = scene["frames"], scene["fps"]
    if not isinstance(n,int) or n < 3 or fps <= 0:
        raise ValueError("Need at least three frames and a positive frame rate")
    kind = mode(scene)
    bones = scene["bones"]
    if kind == "full" and (not bones or not any("ik" in b or b.get("parent","world") != "world" for b in bones)):
        raise ValueError("Full motion needs a joint hierarchy")
    if not scene["held"] and any("grip" in layer for layer in scene["layers"]):
        raise ValueError("A grip requires held=true")
    if scene["held"]:
        hands = {b["ik"]["effector"]: b["ik"]["end"] for b in bones if "ik" in b}
        props = [layer for layer in scene["layers"] if "grip" in layer]
        if not props:
            raise ValueError("A held object requires a rigid prop layer with a grip")
        for layer in props:
            hand = layer.get("bone")
            if hand not in hands or "weights" in layer or not np.allclose(layer["grip"], hands[hand]):
                raise ValueError("Bind rigid prop at the IK hand endpoint")
            if not any(l is not layer and l.get("bone")==hand and "grip" not in l for l in scene["layers"]):
                raise ValueError("Hand and prop need the same effector")
    tracks = signals(scene, n, fps)
    # Never accept an empty hierarchy disconnected from the visible artwork.
    driven = set()
    for layer in scene["layers"]:
        driven.update(layer.get("weights", {}))
        if "bone" in layer:
            driven.add(layer["bone"])
    if kind == "full":
        for bone in bones:
            if "ik" in bone and not {bone["name"], bone["ik"]["lower"]} <= driven:
                raise ValueError("Each IK segment must drive a layer or weight channel")
        children = {b["name"] for b in bones if b.get("parent","world") != "world"}
        children.update(b["ik"]["lower"] for b in bones if "ik" in b)
        if not driven & children:
            raise ValueError("Full motion needs layer bindings to child bones")
    for i in range(n):
        values = {k:float(v[i % (n-1)]) for k,v in tracks.items()}
        try:
            matrices, joints = pose(scene, values)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Frame {i}: {exc}") from exc
        yield matrices, {"frame":i, "mode":kind, "values":values, "ik":joints,
                         "anchors":{k:point(matrices[b],p).tolist()
                                    for k,(b,p) in scene.get("anchors",{}).items()}}
