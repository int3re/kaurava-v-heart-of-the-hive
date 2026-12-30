"""Replay both retail GFX with local textures and an actual frame from the built WebM.
The browser receives only a temporary FWS and never loads network content.
"""
import base64
import io
from pathlib import Path
import struct
import subprocess
import sys
import zlib
from urllib.parse import urlparse

import test_movie32 as harness
import epilogue196 as ep
from gfx import a, tags
from qa_native import settings, seq
from selection import tag, u
from story import fates
from playwright.sync_api import sync_playwright
from PIL import Image

p = harness.p


def texture(ident,blob,size=None):
    # Flash lossless ARGB, premultiplied. Only the test movie gets embedded DDS.
    pic = Image.open(io.BytesIO(blob)).convert("RGBA")
    if size:
        pic = pic.resize(size,Image.Resampling.BILINEAR)
    rgba = pic.convert("RGBa").tobytes()
    payload = bytearray(len(rgba))
    for i in range(4):
        payload[i::4] = rgba[(i+3)%4::4]
    return tag(36,u(ident)+b"\x05"+u(pic.width)+u(pic.height)+zlib.compress(payload,1))


def still(symbol,asset,blob,width,height):
    out = texture(asset,blob,(3200,2400))
    # One shape. A halved coordinate space fits a 4096 px image in SWF
    # straight edges without a test-only seam down the middle of the film.
    out += ep._slice(asset+1,asset,0,3200,0,2400,round(width*10),round(height*10))
    display = ep._place(asset+1,1,0,0,2,2)
    return out+tag(39,u(symbol)+u(1)+display+p.SHOW+p.END)


def sample(data,history,back=False):
    screen,movie = ep.HISTORY if history else ep.NUGGET
    board = (data/movie).read_bytes()
    assert ep._offset(board)==21
    hook = harness.host_action("OnScreenEnter")
    loc = dict(line.split("\t",1) for line in (data.parent/"Locale/Russian/K5.ucs").read_text("utf-16").splitlines() if "\t" in line)
    if not history:
        hook += harness.host_action("ShowBack" if back else "ShowContinue")
        story = loc[str(18145150+list(fates).index("guard_race"))]
        assert story==fates["guard_race"]
        hook += p.set_field("Nugget.animation.Text","text",story)
    else:
        hook += p.set_field("screen.animation.Description","text",loc["18145104"])
        hook += p.set_field("screen.animation.History","text","\r".join(loc[str(i)] for i in range(18145240,18145247)))
        hook += p.set_field("screen.animation.TerritoryIconMovie.CommanderName","text",loc["18145006"])
    swf = harness.as_swf(board,hook)
    external = {p.short(d):(d[9:].decode("ascii").lower(),struct.unpack_from("<HH",d,4)) for i,k,d,x in tags(board,21) if k==1001}
    out = bytearray(swf[:21])
    for i,k,d,at in tags(swf,21):
        if k==36:
            ident = p.short(d)
            out += texture(ident,a.read("art/ui/swf/"+external[ident][0]+".dds"),external[ident][1])
            continue
        if not history and k==39 and p.short(d)==10:
            out += still(10,201,a.read("art/ui/swf/icons/background_loss_guard_race.dds"),4096,2048)
            continue
        if history and k==39 and p.short(d)==2:
            out += still(2,201,(data/"art/ui/swf/icons/territory_icon_k5_wastes.dds").read_bytes(),1024,512)
            continue
        if not history and k==26 and d.endswith(b"Nugget\0"):
            widgets = seq(settings((data/screen).read_bytes()).Screen.Widgets.Children)
            w, = [v for v in widgets if v.name=="ctmMovieWidget"]
            frame = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-ss","12.5",
                "-i",str(data.parent/"Movies/k5_standard.webm"),"-frames:v","1","-c:v","png","-f","image2pipe","pipe:1"])
            out += still(211,212,frame,w.size[1]*1024,w.size[2]*768)
            out += ep._place(211,1,w.position[1]*1024+768*8/9-512,w.position[2]*768)
            d = d[:1]+u(2)+d[3:]
        if k==37:
            for uid,button in ((b"$3213000","Назад"),(b"$3213001","Далее"),(b"$3214000","Назад")):
                d = d.replace(uid,button.encode())
        out += tag(k,d)
    struct.pack_into("<I",out,4,len(out))
    return bytes(out)


def verify(package,data,output):
    errors = []
    def serve(route):
        url = urlparse(route.request.url)
        if url.netloc!="movie.invalid":
            route.abort()
        elif url.path=="/":
            html = harness.HTML.replace("width:1024px;height:768px","width:1920px;height:1080px")
            route.fulfill(content_type="text/html",body=html)
        else:
            local = (package/url.path.lstrip("/")).resolve()
            if local.parent==package and local.is_file() and local.suffix in (".js",".wasm"):
                mime = "application/wasm" if local.suffix==".wasm" else "application/javascript"
                route.fulfill(content_type=mime,body=local.read_bytes())
            else:
                route.abort()
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport=dict(width=1920,height=1080),service_workers="block")
            page.on("pageerror",lambda exc: errors.append(str(exc)))
            page.route("**/*",serve)
            for history,back in ((False,False),(True,True),(False,True)):
                page.goto(harness.ORIGIN)
                movie = sample(data,history,back)
                page.evaluate("d=>window.loadSample(d)",base64.b64encode(movie).decode("ascii"))
                page.wait_for_timeout(2250)
                snap = page.screenshot()
                if not back or history:
                    (output/("history.png" if history else "epilogue.png")).write_bytes(snap)
                im = Image.open(io.BytesIO(snap))
                assert im.size==(1920,1080)
                for x in (4,190,1720,1915):
                    for y in (70,235,545,843,945):
                        assert 8<max(im.getpixel((x,y)))<255, (x,y,im.getpixel((x,y)))
                if not history:
                    # The stock metal shutters must reveal both different layers.
                    upper = im.getpixel((1500,140))
                    lower = im.getpixel((1300,680))
                    assert upper[1]>40 and lower[0]>lower[1]+20, (upper,lower)
                expected = "Back" if back else "Continue"
                for x,inside in ((1580,False),(1670,True),(1760,True),(1840,True),(1916,False)):
                    page.mouse.move(110,410)
                    page.wait_for_timeout(70)
                    page.evaluate("window.actions=[]")
                    page.mouse.move(x,1029)
                    page.wait_for_timeout(100)
                    page.mouse.click(x,1029,delay=90)
                    page.wait_for_timeout(100)
                    events = page.evaluate("window.actions")
                    assert not errors,errors
                    assert [arg for cmd,arg in events if cmd=="ButtonClicked"]==([expected] if inside else []), (x,events)
                    if inside:
                        assert harness.OVER in events and harness.CLICK in events,events
                print("SCREEN PASS", "history" if history else "epilogue",expected,
                      "1920x1080 | both margins, 3 clicks, 2 misses, hover and click sounds",flush=True)
        finally:
            browser.close()


if __name__=="__main__":
    verify(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:]))
