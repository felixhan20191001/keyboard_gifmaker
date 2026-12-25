"""Run from the repository root with Python, Pillow, NumPy and OpenCV."""
from pathlib import Path
import tempfile
import unittest
import sys
import json
import numpy as np
import cv2 as cv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills"/"shared"))
from skeleton import bezier, mode, solve, timeline, track, signals
from render_motion import Layer, Scene
from motion_example import create


class MotionTests(unittest.TestCase):
    def test_routing(self):
        for held in (True,False):
            for requested in ("idle","complex"):
                expected = "full" if held or requested=="complex" else "local"
                self.assertEqual(mode(dict(held=held,motion=requested)),expected)
        with self.assertRaises(ValueError):
            mode(dict(motion="idle"))

    def test_bone_lengths_and_bend(self):
        a,b,c = np.array([[0.,0],[6,8],[12,0]])
        for bend in (-1,1):
            goal = np.array([15.,0])
            _,lower,elbow = solve(a,b,c,a,goal,bend)
            self.assertEqual(np.sign(elbow[1]),bend)
            self.assertAlmostEqual(np.linalg.norm(elbow-a),10)
            self.assertAlmostEqual(np.linalg.norm(goal-elbow),10)
            np.testing.assert_allclose(lower[:2,:2]@c+lower[:2,2],goal,atol=1e-9)
        with self.assertRaisesRegex(ValueError,"Unreachable"):
            solve(a,b,c,a,np.array([24,0]),1)

    def test_bezier_and_springs(self):
        self.assertAlmostEqual(bezier(.5,[.4,0,.6,1]),.5,places=6)
        self.assertLess(bezier(.4,[.8,0,.9,1]),.4)
        curve = dict(keys=[[0,0],[.5,1],[1,0]],amplitude=2,cycles=2)
        vals = signals(dict(tracks={"wind":curve},springs=[dict(input="wind",
                       links=[["a",2,.72,1],["b",1.5,.7,1]])]),121,30)
        self.assertAlmostEqual(vals["wind"].max(),2)
        self.assertFalse(np.allclose(vals["a"], vals["b"]))
        np.testing.assert_allclose(vals["b"][:60],vals["b"][60:],atol=1e-8)
        with self.assertRaises(ValueError):
            track({"keys":[[0,0],[1,3]]},np.arange(5)/5)

    def test_weighted_vertices(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            mask=np.zeros((84,64),np.uint8)
            mask[44:]=255
            cv.imwrite(str(folder/'a.png'),255-mask)
            cv.imwrite(str(folder/'b.png'),mask)
            src=np.zeros((84,64,4),np.uint8)
            src[10:15,12:17]=255
            src[60:65,12:17]=255
            cv.imwrite(str(folder/'layer.png'),src)
            layer=Layer(folder,dict(file='layer.png',weights=dict(a='a.png',b='b.png'),grid=1))
            m=np.eye(3)
            m[0,2]=8
            dst=np.zeros((84,80,3),np.uint8)
            layer.draw(dst,dict(a=np.eye(3),b=m),0)
            self.assertEqual(dst[12,14,0],255)
            self.assertEqual(dst[62,22,0],255)
            self.assertEqual(dst[62,14,0],0)

    def test_original_scenes_and_held_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"sample"
            create(folder)
            for action in ("idle","complex"):
                scene=Scene(folder/(action+".json"))
                np.testing.assert_array_equal(scene.frame(0),scene.frame(99))
                self.assertFalse(np.array_equal(scene.frame(0),scene.frame(10)))
                self.assertTrue(all(p["anchors"]["foot"]==scene.poses[0][1]["anchors"]["foot"]
                                    for _,p in scene.poses))
            cfg=json.loads((folder/"complex.json").read_text())
            cfg.update(held=True,motion="idle")
            with self.assertRaisesRegex(ValueError,"prop"):
                list(timeline(cfg))
            end=cfg["bones"][-1]["ik"]["end"]
            cfg["layers"].append(dict(bone="hand",grip=end))
            for mats,p in timeline(cfg):
                np.testing.assert_allclose(mats["hand"][:2,:2]@end+mats["hand"][:2,2],
                                           p["ik"]["arm"]["end"],atol=1e-8)
                self.assertEqual(p["mode"],"full")
            cfg["layers"][-1]["grip"]=[12,3]
            with self.assertRaisesRegex(ValueError,"endpoint"):
                list(timeline(cfg))


if __name__=="__main__":
    unittest.main()
