import json, sys, itertools, re
sys.path.insert(0, "/home/user/sanqiaojun-figure/scripts")
from plan_images import plan, load
from collections import Counter
tech = json.load(open("/home/user/sanqiaojun-figure/examples/watermark/techniques.json"))
UI = re.compile("打开|点开|找到|进入|页面|界面|屏幕")
def fix(sh, text):
    if sh.get("kind") == "ui" and not UI.search(text): return {"kind": "none"}
    if UI.search(text) and sh.get("kind") != "ui":
        return {"kind": "ui", "elems": [e.split(":")[-1] for e in sh.get("elems", [])], "see": True}
    return sh
def run(files):
    S=[json.load(open(f)) for f in files]
    o=json.load(open("outline.json"))
    for n,nd in o["nodes"].items():
        for b in nd["beats"]:
            c=[fix(s.get(n,{}).get(b["id"],{"kind":"none"}), b["text"]) for s in S]
            k=Counter(x.get("kind","none") for x in c).most_common(1)[0][0]
            same=sorted([x for x in c if x.get("kind","none")==k], key=load)
            b["shape"]=same[len(same)//2]
    return tuple(f"{i['node']}.{i['beat']}:{i['type']}" for i in plan(o,tech)["images"])
allf=[f"shapes-{x}.json" for x in "ABC"]+[f"r2/shapes-{x}.json" for x in "ABC"]
print("single:", Counter(run([f]) for f in allf).most_common())
print("vote3:", Counter(run(list(t)) for t in itertools.combinations(allf,3)).most_common())
