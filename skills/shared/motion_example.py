"""Create original, self-contained astronaut layers and two example motion files."""
import argparse
import json
from pathlib import Path
import random
from PIL import Image, ImageDraw
from skeleton import idle_profile


def create(folder, wide=False):
    folder.mkdir()
    width,height = (960,516) if wide else (720,720)
    dx,dy = width//2-260,height//2-250
    def at(x,y):
        return [x+dx,y+dy]
    sky = Image.new("RGB",(width,height))
    draw = ImageDraw.Draw(sky)
    for y in range(height):
        t = y/height
        draw.line((0,y,width,y),fill=(round(11+52*t),round(17+58*t),round(52+96*t)))
    rng = random.Random(18)
    for _ in range(140):
        x,y = rng.randrange(width),rng.randrange(height)
        size = rng.choice([1,1,2,3])
        draw.ellipse((x-size,y-size,x+size,y+size),fill="#bee7ff")
    draw.ellipse((55,70,178,193),fill="#f39f76")
    draw.arc((17,106,215,149),0,180,fill="#ffe0a1",width=10)
    for x,y,r in [(138,116,12),(111,93,7),(95,116,14)]:
        draw.ellipse((x-r,y-r,x+r,y+r),fill="#d97d65")
    draw.ellipse((-width,height//2+160,width*2,height*2),fill="#65689c")
    draw.ellipse((*at(103,437),*at(424,481)),fill="#303052")
    sky.save(folder/"sky.png")

    ink,light,shadow,gold = "#171e3f","#f7f4e8","#a4b8d9","#ff964a"
    layers = []
    def start():
        im = Image.new("RGBA",(520,500))
        return im,ImageDraw.Draw(im)
    def save(name, joint):
        box = im.getbbox()
        file = name+".png"
        im.crop(box).save(folder/file)
        layers.append(dict(file=file,origin=at(*box[:2]),bone=joint))
    def roundbox(rect,r,fill,stroke=ink,n=7):
        d.rounded_rectangle(rect,r,fill,outline=stroke,width=n)

    im,d = start()
    for x in [185,275]:
        roundbox((x,336,x+67,441),24,shadow)
        roundbox((x-10,405,x+78,458),20,light)
        roundbox((x-9,435,x+77,458),10,shadow)
    save("boots","base")
    im,d = start()
    roundbox((97,242,215,374),50,shadow)
    roundbox((101,326,165,391),27,gold)
    save("left","chest")
    im,d = start()
    roundbox((314,270,453,340),35,light)
    save("upper","arm")
    im,d = start()
    roundbox((387,206,449,336),30,shadow)
    roundbox((385,205,451,292),27,light)
    save("lower","forearm")
    im,d = start()
    roundbox((380,163,455,249),34,gold)
    roundbox((366,204,397,243),15,gold)
    save("glove","hand")
    im,d = start()
    roundbox((152,221,371,386),55,shadow)
    roundbox((153,221,369,360),49,light)
    roundbox((199,267,322,339),18,ink)
    for x,c in [(216,gold),(248,"#86f9e9"),(280,"#899bce")]:
        d.ellipse((x,283,x+18,301),fill=c)
    d.line((219,320,300,320),fill="#a3aed8",width=6)
    save("body","chest")
    im,d = start()
    d.line((258,122,316,48),fill=ink,width=12)
    d.ellipse((299,32,333,66),fill=gold,outline=ink,width=5)
    roundbox((116,78,404,267),82,shadow)
    roundbox((120,78,400,242),82,light)
    for x in (105,380):
        roundbox((x,145,x+35,210),15,gold)
    roundbox((151,106,367,239),64,ink)
    d.arc((168,117,352,222),190,286,fill="#64719c",width=9)
    d.arc((239,175,281,208),10,170,fill="#8cf6ff",width=6)
    save("helmet","head")
    im,d = start()
    for x in (207,292):
        roundbox((x,146,x+21,187),10,"#80fff3",None,0)
    save("eyes","head")
    # Supply the eyes as a frame sequence, keeping the layer registration fixed.
    n = 100
    eye = Image.open(folder/"eyes.png").convert("RGBA")
    layers[-1]["file"]="eyes{frame}.png"
    for i in range(n):
        k = min(abs(i-29),abs(i-72))
        h = max(4,round(eye.height*min(1,k/3)))
        canvas = Image.new("RGBA",eye.size)
        canvas.paste(eye.resize((eye.width,h)),(0,(eye.height-h)//2))
        canvas.save(folder/f"eyes{i}.png")

    for moving in (False,True):
        bones = [dict(name="base",pivot=at(260,420)),
                 dict(name="chest",parent="base",pivot=at(260,376),y={"inhale":-12}),
                 dict(name="head",parent="chest",pivot=at(260,238),angle={"tilt":4})]
        if moving:
            bones.append(dict(name="arm",parent="chest",pivot=at(345,305),
                              ik=dict(joint=at(418,305),end=at(418,216),lower="forearm",
                                      effector="hand",targetParent="chest"),
                              x={"wave":33},y={"wave":6},angle={"wave":27}))
        else:
            # Apply the shared timing to this character's own dimensions and joints.
            bones[1].update(y={"inhale":-6}, angle={"sway":1.1})
            bones[2].update(y={"breathHead":-4,"inhale":3}, angle={"look":2.8})
            bones.extend([dict(name="arm",parent="chest",pivot=at(345,305)),
                          dict(name="forearm",parent="arm",pivot=at(418,305)),
                          dict(name="hand",parent="forearm",pivot=at(418,216))])
        scene = dict(motion="complex" if moving else "idle",held=False,background="sky.png",
                     fps=20,frames=n,layers=layers,bones=bones,
                     tracks=dict(inhale=dict(cycles=2,keys=[[0,0],[.44,1],[1,0]]),
                                 tilt=dict(keys=[[0,0],[.3,-1],[.73,1],[1,0]]),
                                 wave=dict(cycles=3,keys=[[0,0],[.3,1],[.7,-1],[1,0]])),
                     anchors=dict(foot=["base",at(213,458)],wrist=["hand",at(418,216)]))
        if not moving:
            scene.update(idle_profile(n/scene["fps"]))
        (folder/(scene["motion"]+".json")).write_text(json.dumps(scene,indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--wide",action="store_true")
    args = parser.parse_args()
    create(args.folder,args.wide)
