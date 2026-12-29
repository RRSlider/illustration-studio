import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import postcheck as p
import studio


class Review(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for mock in (patch.object(p,'dbfile',Path(temp.name)/'db'),patch.object(p,'_uploads',{})):
            mock.start()
            self.addCleanup(mock.stop)
        with p.database() as db:
            for i in range(12):
                db.execute('INSERT INTO lessons VALUES(?,?,?)',(i+1,str(i),json.dumps(dict(
                    portrait=-.21, upper_body=.84, green_eyes=-.21))))
            db.execute("INSERT INTO gallery_checks VALUES('other',?)",(json.dumps(dict(portrait=[.4,False])),))
            db.execute("INSERT INTO gallery_checks VALUES('1',?)",(json.dumps(dict(portrait=[.4,True])),))
            db.execute("INSERT INTO upload_feedback VALUES('mine','smile',1)")
        self.addCleanup(p.quick_image.cache_clear)

    def call(self,op='state',state=None,**kw):
        if state:
            kw.update(index=state['index'],session=state['session'])
        return studio.action(dict(action='quickReview',op=op,**kw))

    def scan(self):
        with p.database() as db:
            return p.upload_scores(db,base64.b64encode(b'local'),dict(portrait=.5))['scores']['portrait']

    def test_resume_preload_undo_and_no_repeats(self):
        original=self.scan()
        a=self.call('start',group='Framing',size=10)
        self.assertEqual(a['total'],10)
        self.assertEqual(a['tag'],'portrait')
        self.assertNotIn('last',a)
        with patch.object(p,'quick_image',side_effect=lambda pid,*args:pid):
            ids=[self.call('image',a),self.call('image',a,next=True)]
        self.assertNotEqual(*ids)
        b=self.call('answer',a,vote=-1)
        self.assertEqual(self.call(),b)
        self.assertLess(self.scan(),original)
        with self.assertRaises(ValueError):
            self.call('answer',a,vote=1)
        self.assertEqual(self.call('undo',b),a)
        self.assertEqual(self.scan(),original)
        c=self.call('answer',a,vote=0)
        self.assertEqual(self.scan(),original)
        for _ in range(9):
            c=self.call('answer',c,vote=1)
        self.assertGreater(self.scan(),original)
        self.assertEqual(c['report']['images'],1)
        self.assertNotEqual(c['report']['counts'][0],c['report']['counts'][1])
        c=self.call('undo',c)
        self.assertEqual(c['index'],9)
        self.call('answer',c,vote=1)
        with p.database() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM quick_votes').fetchone()[0],10)
            self.assertEqual(db.execute('SELECT count(*) FROM lessons').fetchone()[0],12)
            self.assertEqual(db.execute('SELECT * FROM upload_feedback').fetchall(),[('mine','smile',1)])
            # The same post can be asked about a different tag in a later batch.
            new=p.quick_plan(db,'Framing',25)
            self.assertEqual(len({i['post'] for i in new['items']}),12)
            seen=set(db.execute('SELECT digest,tag FROM quick_votes'))
            self.assertFalse(seen.intersection((i['digest'],i['tag']) for i in new['items']))

    def test_unavailable_paused_and_invalid(self):
        with self.assertRaises(ValueError):
            self.call('start',size=1000)
        with p.database() as db:
            db.execute("INSERT INTO paused_tags VALUES('portrait',0,0,0)")
        a=self.call('start',group='Framing')
        self.assertEqual(a['tag'],'upper_body')
        with patch.object(p,'load',return_value=(b'different',{})):
            with self.assertRaisesRegex(ValueError,'changed'):
                self.call('image',a)
        with self.assertRaises(ValueError):
            self.call('answer',a,vote=True)
        with self.assertRaises(ValueError):
            self.call('start')
        a=self.call('answer',a,vote=None)
        with p.database() as db:
            self.assertEqual(p.quick_offsets(db),{})
        self.assertEqual(self.call('undo',a)['index'],0)
