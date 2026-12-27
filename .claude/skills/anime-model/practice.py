"""反復練習の1周: 目標プリセットを作って描き、目標との差を測る。

    blender -b -t 2 --factory-startup --python-exit-code 1 \
        --python .claude/skills/anime-model/practice.py -- face1 <作業フォルダ>
出力: <作業フォルダ>/<名前>_{bare,hair}_cmp.png (参照, 生成 の順に正面と斜め) と差の表 (METRIC 行)。
"""
import sys, shutil, tempfile
from pathlib import Path
import bpy, numpy as np
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
sys.path[:0] = [str(Path(str(ROOT)) / d) for d in ("tools", "legacy", "kit", "characters", "hair")]
spec=ROOT/'.claude/skills/anime-model/overlay.py'
ov={'__file__':str(spec),'__name__':'ov'}
exec(compile(spec.read_text().replace('\nmain()\n','\n'),str(spec),'exec'),ov)
gb,cmp=ov['gb'],ov['cmp']
tag,work=sys.argv[sys.argv.index('--')+1:]
out=Path(work).resolve()
(out/'ref').mkdir(parents=True,exist_ok=True)
V=('face_front','face_34','face_side')
views={v:gb.VIEWS[v] for v in V}
bpy.ops.wm.read_factory_settings(use_empty=True)
gb.apply_preset(tag)
ov['HEIGHT']=gb.P.height
body,*_=gb.build(); gb.check(body)
gb.render(out,f'{tag}_gen',gb.P.height,views=views,samples=8)
for o in bpy.context.scene.objects:
    if o.name.startswith('hair'): o.hide_render=True
gb.render(out,f'{tag}_genbare',gb.P.height,views=views,samples=8)
ov['class_pass'](out,f'{tag}_cgen',-1)
if not (out/'ref'/f'{tag}_cref_face_front.png').exists():  # 参照は1回だけ描く (髪あり・髪なし・色分け)
    with tempfile.TemporaryDirectory() as t:
        real=gb.render
        def rr(d,prefix,height,front_sign=-1,**kw):
            real(d,prefix,height,front_sign=front_sign,views=views,samples=8)
            ov['strip'](False)
            real(d,prefix+'bare',height,front_sign=front_sign,views=views,samples=8)
        gb.render=rr
        n={'face1':'Victoria_Rubin','face4':'Sendagaya_Shino'}[tag]
        cmp.render_reference(str(ROOT/'bases'/f'{n}.vrm'),t,gb.P.height)
        gb.render=real
        for p in Path(t).glob('ref*.png'):
            shutil.copy(p,out/'ref'/f'{tag}_{p.name}')
        ov['class_pass'](out/'ref',f'{tag}_cref',1)
load=ov['load']
ref={v:load(out/'ref'/f'{tag}_cref_{v}.png') for v in V}
gen={v:load(out/f'{tag}_cgen_{v}.png') for v in V}
ov['measure'](ref,gen)
# 見た目の差 (髪なし・髪あり) と重ね画像
for kind,r,g in (('bare','refbare','genbare'),('hair','ref','gen')):
    rows=[]
    for v in ('face_front','face_34'):
        a=load(out/'ref'/f'{tag}_{r}_{v}.png'); b=load(out/f'{tag}_{g}_{v}.png')
        region=a[150:500,100:500,:3]-b[150:500,100:500,:3]
        print(f'METRIC {kind} {v} rgb_mae {np.abs(region).mean()*255:.2f}')
        rows+=[a,b]
    ov['save'](np.concatenate(rows,axis=1),out/f'{tag}_{kind}_cmp.png')
    print('SAVED',out/f'{tag}_{kind}_cmp.png')
for v in ('face_front','face_34'):
    a=ov['masks'](ref[v])[1]; b=ov['masks'](gen[v])[1]
    y0=150; y1=480
    print(f'METRIC silhouette {v} xor_px {(a[y0:y1]^b[y0:y1]).sum()}')
