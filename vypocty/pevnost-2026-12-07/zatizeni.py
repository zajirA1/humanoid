"""Vnitřní síly a momenty v kloubech (co přenáší rám) při přelezu R16 – MuJoCo cfrc_int."""
import sys,json,numpy as np
sys.path.insert(0,'/home/claude/humanoid/kontrola')
import mujoco, prepocet as P, tempo_schodu as T
REV=T.KONTROLA.parent/'zdroj/revize/R16'
tempo=json.loads((REV/'tempo-schodu.json').read_text())
data=T.nacti_prizpusobeni((210,))[210]
geo,_=P.nacti_geometrii(data['edits'],pouze_vrcholy=True)
T.DATA={210:data}
rozvrh=T.casova_osa(tempo['vybrany']['delka_s'],'běžný')
rec={'t':[],'F':[],'M':[],'ax':[],'R':[],'tau':[]}
real=mujoco.mj_step; cnt=[0]; st={}
def step(m,d):
    real(m,d); cnt[0]+=1
    if 'ids' not in st:
        st['ids']=[m.body(f'b{j}').id for j in range(22)]; st['jid']=[m.joint(f'j{j}').id for j in range(22)]
    if cnt[0]%5: return
    mujoco.mj_rnePostConstraint(m,d)
    c=d.subtree_com[1].copy(); F=[];M=[];A=[];R=[]
    for j in range(22):
        b=st['ids'][j]; w=d.cfrc_int[b]; p=d.xanchor[st['jid'][j]]
        f=w[3:].copy(); mc=w[:3].copy(); mp=mc+np.cross(c-p,f)
        F.append(f);M.append(mp);A.append(d.xaxis[st['jid'][j]].copy());R.append(d.xmat[b].reshape(3,3).copy())
    rec['t'].append(d.time);rec['F'].append(F);rec['M'].append(M);rec['ax'].append(A);rec['R'].append(R);rec['tau'].append(d.actuator_force.copy())
P.mujoco_step=step
mujoco.mj_step=step
res,_=P.simuluj(data['frames'],data['P'],data['E'],data['links'],geo,data['dopredny_moment'],casy_s=rozvrh,pohon=T.POHON,hz_zaznamu=50)
print('vysledek',{k:res[k] for k in ('uspech','pad_s','moment_max','moment_kloub')})
np.savez_compressed('zatizeni.npz',**{k:np.array(v) for k,v in rec.items()})
print('mass total kg',sum(l[0] for l in data['links']))
