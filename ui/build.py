"""Assemble a self-contained UI for desktop, browser and legacy updaters."""
from pathlib import Path
import json
import sys

ui = Path(__file__).resolve().parent
root = ui.parent
modules = """editor artist prompt generation tasks autocomplete tagging learning galleries
training captions export manga navigation references builder quality tutorials optimizer controls""".split()


def build():
    def read(name):
        return (ui / name).read_text(encoding="utf8")

    page = read("shell.html").replace("<!-- CSS -->", read("theme.css"))
    for name in ("manga","generate","references","tagger","lora","learning"):
        page = page.replace(f"<!-- {name} -->\n", read(name+".html"))
    js = "".join(read(name+".js") for name in modules)
    for key in ("categories","vocabulary"):
        js = js.replace("/* "+key+" */",read(key+".json").strip().replace("<",r"\u003c"))
    trainer = "\n".join("const "+key+"="+json.dumps((root/file).read_text(encoding="utf8"))
                       for key,file in (("trainingScript","train_project.py"), ("visionScript","vision.py")))
    js = js.replace("/* TRAINER */",trainer)
    return page.replace("<!-- SCRIPTS -->",js)


if __name__ == "__main__":
    html = build()
    dest = root/"index.html"
    if "--check" in sys.argv:
        if html != dest.read_text(encoding="utf8"):
            sys.exit("Run python ui/build.py to refresh index.html.")
    else:
        dest.write_bytes(html.encode("utf8"))
