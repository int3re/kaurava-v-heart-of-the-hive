"""Reflow FreeUI at build time. Keep unmodified FreeUI available to all other mods."""
from pathlib import Path
import re,os
from qa_native import fresh
root=Path(__file__).parent

def check_hits(screen,width,height):
    """Test the serialized legacy canvas, including both sides of the 4:3 frame."""
    def child(w,key):
        return next(v for v in w.Children.values() if v.name==key)
    def hit(w,x,y):
        rect=w.HitArea[1]
        assert rect.type=='Rectangle',w.name
        return all(rect.position[i]<=p<=rect.position[i]+rect.size[i]
                   for i,p in ((1,x),(2,y)))

    root=screen.Widgets
    world=child(root,'ctmSimVis')
    bg=child(root,'grpBackground')
    bar=child(bg,'grpTaskbar')
    margin=(width*3/(height*4)-1)/2
    for surface in (root,world):
        for x in (-margin,1+margin):
            for y in (0,1):
                assert hit(surface,x,y),(surface.name,'unreachable viewport',x,y)
    assert root.Clip==False and bg.Clip==False
    for key,count,start in [('grpCommandIcons',12,1),('grpUpgrades',8,13)]:
        group=child(bar,key)
        # Some buttons inherit cmd_Temp dimensions from UIStyles. An explicit
        # sibling in the same grid uses the same dimensions.
        default=child(group,'CommandIcon%02d'%(start+2)).size
        for index in range(start,start+count):
            button=child(group,'CommandIcon%02d'%index)
            size=button.size or default
            for u,v in ((.05,.05),(.5,.5),(.95,.95)):
                x=button.position[1]+u*size[1]
                y=button.position[2]+v*size[2]
                assert hit(button,u,v) and hit(group,x/group.size[1],y/group.size[2]),button.name
                x+=group.position[1]+bar.position[1]+bg.position[1]
                y+=group.position[2]+bar.position[2]+bg.position[2]
                assert -margin<=x<=1+margin and 0<=y<=1 and hit(root,x,y),(button.name,x,y)

def layout(mods,data,width,height):
    if width*3<=height*4:return
    free=mods/'FreeUI/FreeUI/Data'
    path='art/ui/screens/gamescreen.screen'
    vm=fresh()
    vm.globals().K5Margin=min(.375,(width*3/(height*4)-1)/2)
    vm.execute((free/path).read_bytes())
    vm.execute((root/'hud7.lua').read_bytes())
    serialize=vm.eval(r'''function(root)
        local function write(t)
            if type(t)=="string" then return string.format("%q",t) end
            if type(t)~="table" then return tostring(t) end
            local keys={}
            for key in pairs(t) do table.insert(keys,key) end
            table.sort(keys,function(a,b)
                if type(a)==type(b) then return a<b end
                return type(a)=="number"
            end)
            local tokens={}
            for _,key in ipairs(keys) do
                local index=type(key)=="number" and "" or key.." = "
                table.insert(tokens,index..write(t[key]))
            end
            return "{"..table.concat(tokens,",\n").."}"
        end
        return "Screen = "..write(root).."\n"
    end''')
    doc=serialize(vm.globals().Screen)
    # The game's screen reader does not accept exponent notation.
    doc=re.sub(r'-?\d+(?:\.\d+)?e-\d+',lambda m:'%.8f'%float(m[0]),doc)
    check=fresh()
    check.execute(doc)
    check_hits(check.globals().Screen,width,height)
    output=data/path
    output.parent.mkdir(exist_ok=True,parents=True)
    output.write_text(doc,'latin1',newline='\r\n')
    scripts='game/taskbar.lua'
    src=(free/scripts).read_text('latin1')
    for key,count in [('artTaskbar',5),('artMenubar',2)]:
        row=next(t for t in src.splitlines() if 'ui = "'+key+'"' in t and 'race_image' in t)
        src=src.replace(row,'\n'.join([row]+[row.replace(key,key+'K5'+str(i)) for i in range(2,count+1)]))
    (data/scripts).parent.mkdir(exist_ok=True,parents=True)
    (data/scripts).write_text(src,'latin1')
def build(mods,data):
    ini=(mods.parent/'Local.ini').read_text('latin1')
    def setting(key,fallback):
        match=re.search(r'(?mi)^'+key+r'=(\d+)',ini)
        return int(match[1]) if match else fallback
    width=int(os.getenv("K5_WIDTH",setting("screenwidth",1920)))
    height=int(os.getenv("K5_HEIGHT",setting("screenheight",1080)))
    layout(mods,data,width,height)
    print('K5 HUD',width,height)
