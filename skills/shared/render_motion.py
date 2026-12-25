"""Layered keyboard animation renderer. See references/skeletal-motion.md."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import os

import cv2 as cv
import numpy as np
from skeleton import timeline, mode

cv.setNumThreads(3)


def read(path, flags):
    data = cv.imread(str(path), flags)
    if data is None or data.dtype != np.uint8:
        raise ValueError(f"Missing or invalid 8-bit image {path}")
    return data


class Layer:
    """Rigid attachment or weighted vertex grid, with premultiplied alpha."""
    def __init__(self, root, spec):
        self.spec = spec
        self.path = str(root / spec["file"])
        self.x, self.y = spec.get("origin", [0,0])
        self.dynamic = "{frame}" in self.path
        self.source = self.load(0)
        self.h,self.w = self.source.shape[:2]
        self.weights = {}
        if "weights" in spec:
            if "bone" in spec or not spec["weights"]:
                raise ValueError("Choose one rigid bone or a list of weight maps")
            for name, file in spec["weights"].items():
                weight = read(root/file, cv.IMREAD_GRAYSCALE)
                if weight.shape != (self.h,self.w):
                    raise ValueError(f"{name} mask must match the layer")
                self.weights[name] = weight.astype(np.float32)
            total = sum(self.weights.values())
            if total.min() <= 0:
                raise ValueError(f"Weights must cover the grid including padding: {self.path}")
            for weight in self.weights.values():
                weight /= total

    def load(self, i):
        im = read(self.path.format(frame=i), cv.IMREAD_UNCHANGED)
        if im.ndim != 3 or im.shape[2] != 4:
            raise ValueError("Expected BGRA image: " + self.path)
        im[:,:,:3] = cv.multiply(im[:,:,:3], cv.cvtColor(im[:,:,3], cv.COLOR_GRAY2BGR), scale=1/255)
        return im

    def draw(self, dst, mats, i):
        im = self.load(i) if self.dynamic and i else self.source
        if im.shape != self.source.shape:
            raise ValueError("Layer size changed across frames")
        # Limit work to the union of transformed rest rectangles. Any
        # normalized nonnegative blend of the vertices stays inside.
        corners = np.array([[self.x,self.y,1],[self.x+self.w,self.y,1],
                            [self.x,self.y+self.h,1],[self.x+self.w,self.y+self.h,1]]).T
        bones = list(self.weights) or [self.spec.get("bone","world")]
        pts = np.hstack([mats[b][:2] @ corners for b in bones])
        left,top = np.maximum(0,np.floor(pts.min(axis=1)).astype(int)-2)
        right,bottom = np.minimum(dst.shape[1::-1],np.ceil(pts.max(axis=1)).astype(int)+2)
        w,h = int(right-left),int(bottom-top)
        if min(w,h) <= 0:
            return
        if self.weights:
            mx,my = self.inverse_grid(mats, left,top,w,h)
            pix = cv.remap(im,mx,my,cv.INTER_LINEAR)
        else:
            m = mats[bones[0]][:2].copy()
            m[:,2] += m[:,:2] @ [self.x,self.y] - [left,top]
            pix = cv.warpAffine(im,m,(w,h))
        area = dst[top:bottom,left:right]
        keep = cv.cvtColor(255-pix[:,:,3],cv.COLOR_GRAY2BGR)
        cv.add(pix[:,:,:3], cv.multiply(area,keep,scale=1/255),dst=area)

    def inverse_grid(self, mats, left, top, width, height):
        # Invert the forward blended transform at each sample. Sample on
        # a regular lattice then interpolate UVs at full output resolution.
        step = int(self.spec.get("grid", 4))
        if step < 1:
            raise ValueError("Invalid grid spacing")
        cols, rows = max(2,width//step), max(2,height//step)
        yy,xx = np.indices((rows,cols),np.float32)
        x = (xx+.5)*(width/cols) + float(left)-.5
        y = (yy+.5)*(height/rows) + float(top)-.5
        u,v = x-self.x, y-self.y
        for _ in range(6):
            c,s,tx,ty = 0.,0.,0.,0.
            for key,weight in self.weights.items():
                a = cv.remap(weight,u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
                m = mats[key].astype(np.float32)
                c += a*m[0,0]
                s += a*m[1,0]
                tx += a*m[0,2]
                ty += a*m[1,2]
            det = c*c+s*s
            if det.min() < .01:
                raise ValueError("Collapsed skinning grid, check joint weights")
            dx,dy = x-tx,y-ty
            u = (c*dx+s*dy)/det-self.x
            v = (c*dy-s*dx)/det-self.y
        # Interpolate offsets to preserve identity at the outermost pixels.
        du = cv.resize(u-x,(width,height),interpolation=cv.INTER_LINEAR)
        dv = cv.resize(v-y,(width,height),interpolation=cv.INTER_LINEAR)
        du += np.arange(width,dtype=np.float32)+float(left)
        dv += (np.arange(height,dtype=np.float32)+float(top))[:,None]
        return du,dv


class Scene:
    def __init__(self, path):
        root = path.parent
        self.spec = json.loads(path.read_text())
        self.poses = list(timeline(self.spec))
        self.bg = read(root/self.spec['background'],cv.IMREAD_COLOR)
        self.layers = [Layer(root,s) for s in self.spec["layers"]]
        if not self.layers:
            raise ValueError("No character layers")

    def frame(self,i):
        world = self.bg.copy()
        for layer in self.layers:
            layer.draw(world,self.poses[i][0],i)
        return world


def render(scene, output):
    if output.suffix.lower() != '.mp4' or os.path.lexists(output):
        raise ValueError("Choose a new .mp4 path")
    h,w = scene.bg.shape[:2]
    if h%2 or w%2:
        raise ValueError("Use even background dimensions for H.264")
    output.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        tmp = Path(temp)/'out.mp4'
        args = ['ffmpeg','-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','bgr24',
                '-s',f'{w}x{h}','-r',str(scene.spec['fps']),'-i','pipe:0','-an',
                '-c:v','libx264','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',str(tmp)]
        with subprocess.Popen(args,stdin=subprocess.PIPE) as proc:
            for i in range(len(scene.poses)):
                proc.stdin.write(scene.frame(i).tobytes())
        if proc.returncode:
            raise ValueError("Video encoding failed")
        os.link(tmp,output)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scene",type=Path)
    ap.add_argument("video",type=Path,nargs="?",help="Omit to validate the rig and poses only")
    ap.add_argument("--trace",type=Path,help="Save joint positions and animated channels")
    ap.add_argument("--preview",type=Path,help="New folder for PNG samples")
    ap.add_argument("--indices",type=int,nargs="+")
    args = ap.parse_args()
    scene = Scene(args.scene)
    if args.trace:
        with args.trace.open("x") as f:
            json.dump([log for _,log in scene.poses],f,ensure_ascii=False)
    count = len(scene.poses)
    if args.preview:
        args.preview.mkdir()
        for i in args.indices or [0,count//4,count//2,3*count//4,count-1]:
            if not cv.imwrite(str(args.preview/f'{i}.png'),scene.frame(i)):
                raise OSError("Cannot save preview")
    if args.video:
        render(scene,args.video)
    print(json.dumps(dict(mode=mode(scene.spec),frames=count,fps=scene.spec["fps"],
                          video=str(args.video) if args.video else None)))


if __name__ == '__main__':
    main()
