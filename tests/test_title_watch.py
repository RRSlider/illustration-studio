import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import gallery_sources as g
import postcheck, batch

def result(gid, title):
    return f'<a href="https://e-hentai.org/g/{gid}/abcdef1234/"><div class="glink">{title}</div></a>'

class Watch(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p=patch.object(postcheck,"dbfile",Path(tmp.name)/"watch.sqlite")
        p.start()
        self.addCleanup(p.stop)
        self.cfg=dict(action="watchAdd",words="Studio Ink",exclude="draft, review",
                      phrase=True,depth=2,hours=6,images=1,mode="study")

    def test_one_off(self):
        with patch.object(g,"fetch",return_value=result(4,"Studio Ink")):
            self.assertEqual(g.search_once(dict(words="Studio",depth=1))[0]["title"],"Studio Ink")
        self.assertFalse(g.watch_action(dict(action="watchState"))["rules"])

    def test_pages(self):
        first=result(3,"STUDIO Ink &amp; Co")+result(2,"Studio draft Ink")
        first+='<a id="unext" href="https://other.example/?next=22">Next</a>'
        more=result(3,"STUDIO Ink &amp; Co")+result(1,"Studio Ink Draft")+result(4,"Studio Ink Final")
        with patch.object(g,"fetch",side_effect=[first,more]) as get:
            rows=g.search_titles(self.cfg)
        self.assertEqual(set(rows),{3,4})
        self.assertEqual(rows[3][1],"STUDIO Ink & Co")
        self.assertEqual(get.call_args.args[0],"https://e-hentai.org/?f_search=title%3A%22Studio+Ink%22&next=22")

    def test_baseline_deliver_and_pause(self):
        rule=g.watch_action(self.cfg)["rules"][0]
        def call(op):
            return g.watch_action(dict(action=op,id=rule["id"]))
        a={1:("https://e-hentai.org/g/1/abcdef1234/","Studio Ink")}
        b={**a,2:("https://e-hentai.org/g/2/abcdef1234/","Studio Ink New")}
        with patch.object(g,"search_titles",side_effect=[a,b,b]):
            self.assertEqual(g.search_due(),0)
            self.assertIsNone(g.search_due())
            call("watchNow")
            self.assertEqual(g.search_due(),1)
            call("watchNow")
            self.assertEqual(g.search_due(),0)
        self.assertEqual(call("watchList")[0]["title"],"Studio Ink New")
        self.assertEqual(call("watchState")["rules"][0]["pending"],1)
        with patch.object(batch,"action") as start:
            call("watchToggle")
            g.dispatch_watch(None)
            start.assert_not_called()
            call("watchToggle")
            g.dispatch_watch(None)
            g.dispatch_watch(None)
            start.assert_called_once()
            self.assertEqual(start.call_args.args[1]["links"],b[2][0])
        self.assertEqual(call("watchRead")["rules"][0]["unread"],0)
        self.assertEqual(call("watchRemove")["rules"],[])
        self.assertEqual(call("watchList"),[])

    def test_blocked_is_not_empty_baseline(self):
        g.watch_action(self.cfg)
        with patch.object(g,"fetch",return_value="<html>Access check</html>"):
            g.search_due()
        r=g.watch_action(dict(action="watchState"))["rules"][0]
        self.assertTrue(r["error"])
        self.assertFalse(r["checked"])

    def test_invalid(self):
        for update in (dict(depth=0),dict(hours=-1),dict(mode="learn"),dict(words="title:bad")):
            with self.assertRaises(ValueError):
                g.watch_action(self.cfg|update)
