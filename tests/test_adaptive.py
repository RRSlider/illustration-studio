import tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
import train_project as t
import vision


class Adaptive(unittest.TestCase):
    def test_rollback_resume_and_final(self):
        a=dict(rounds=10,patience=2,keep=2,seeds=1,final=1,port=8188,maxSize=1024,
               maxRank=64,renderSteps=20,hours=1,gain=1,strength=.8,cfg=5,
               weights=[55,35,10],prompts=["portrait"],negative="",resume=True,
               rollback=True,tune=["eyes","face","rate"])
        c=dict(family="SDXL",trigger="",steps=100,save=50,size=512,batch=1,rank=8,
               alpha=8,seed=42,rate=.0001,precision="fp16",adaptive=a)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ("holdout","train"):
                (root/name).mkdir()
            for name in ("holdout/a.png","holdout/b.png","train/c.png","train/c.txt",
                         "sdxl_train_network.py","base.safetensors"):
                (root/name).write_text(name)
            scores=iter([60,80,40,50,70,60,10])
            def evaluate(*args,final=False):
                self.assertEqual(args[4],"b" if final else "a")
                return dict(score=next(scores),regions=dict(eyes=10,face=30,frame=50),
                            copies=0,repeats=0)
            def train(args,*rest):
                folder=Path(args[args.index("--output_dir")+1])
                for i in range(2):
                    (folder/f"studio_style{i}.safetensors").write_bytes(b"model")
            job=(root,c,root,root/"base.safetensors",Mock(),Mock())
            with patch.object(t,"picture_key",return_value=0), patch.object(
                t,"references",side_effect=lambda d,p,w,k:(p[0].stem,[])
            ), patch.object(t,"prepare_round"), patch.object(t,"evaluate_checkpoint",evaluate), patch.object(
                t,"train_process",side_effect=[None]) as proc:
                proc.side_effect=[ValueError("interrupted")]
                with self.assertRaisesRegex(ValueError,"interrupted"):
                    t.adaptive_run(*job)
                proc.side_effect=train
                state=t.adaptive_run(*job)
                self.assertEqual(state["reason"],"Improvement plateau")
                self.assertEqual(state["best"]["score"],80)
                self.assertEqual(state["final"]["score"],10)
                self.assertEqual(len(list((root/"runs").rglob("*.safetensors"))),2)
                self.assertEqual(state["history"][1]["recipe"]["eyes"],1)
                self.assertEqual(state["history"][2]["recipe"]["eyes"],0)
                self.assertEqual(t.adaptive_run(*job),state)
                self.assertEqual(proc.call_count,4)

    def test_eye_details_and_visibility(self):
        sample=dict(frame=[[0]*28],face=[[0]*34+[None]*6],eyes=[[0]*40])
        profile=vision.quality_profile([sample])
        def score(eyes):
            return vision.quality_score(profile,dict(sample,eyes=eyes),[55,35,10])
        self.assertEqual(score(sample["eyes"])["points"],100)
        self.assertLess(score([[0]*28+[1]*12])["eyes"],80)
        self.assertFalse(score([])["visible"])
