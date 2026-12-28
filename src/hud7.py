"""Reflow FreeUI at build time. Keep unmodified FreeUI available to all other mods."""
from pathlib import Path
import re,os
from qa_native import fresh
root=Path(__file__).parent

def _check_fleet(bg,bar,child):
    """Verify the two click surfaces and the unmodified ability row.

    Compare in logical units. Pixel samples are from the 1920x1061 client
    area, even when the file is built from a 1920x1080 display setting.
    """
    def rect(group,name):
        button=child(group,name)
        area=button.HitArea[1]
        assert area.type=='Rectangle' and button.type=='Button'
        pos=[bg.position[i]+group.position[i]+button.position[i]+
             button.size[i]*area.position[i] for i in (1,2)]
        return (*pos,*(pos[i-1]+button.size[i]*area.size[i] for i in (1,2)))

    def inside(r,x,y):
        u=.5+(x-960)*.75/1061
        v=y/1061
        return r[0]<=u<=r[2] and r[1]<=v<=r[3]

    brain=rect(bar,'btnTyranidBrain')
    jaw=rect(bar,'btnHideTaskbar')
    dark=rect(bar,'btnHideTaskbarDE')
    assert abs(brain[3]-jaw[1])<1e-6 and jaw[3]-jaw[1]>=.04
    assert inside(dark,953,806) and abs((dark[3]-dark[1])-.054)<1e-6
    for x in (930,958,962,990):
        for y in range(756,817):
            assert inside(brain,x,y) and not inside(jaw,x,y),('brain',x,y)
        for y in (826,844,858):
            assert inside(jaw,x,y) and not inside(brain,x,y),('toggle',x,y)
    for index in range(10):
        side='grpSoulAbilities1' if index in (0,1,2,3,9) else 'grpSoulAbilities2'
        skill=rect(child(bg,side),'btnSoulAbility%02d'%index)
        assert skill[2]<brain[0] or skill[0]>brain[2],('fleet ability',index)
        assert abs(skill[2]-skill[0]-.03)<1e-6 and abs(skill[3]-skill[1]-.04)<1e-6
    for slot,x in ((3,841),(9,888),(4,1029),(5,1075),(6,1121)):
        side='grpSoulAbilities1' if x<960 else 'grpSoulAbilities2'
        assert inside(rect(child(bg,side),'btnSoulAbility%02d'%slot),x,801),slot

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
    _check_fleet(bg,bar,child)
    if width*3<=height*4:return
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
    free=mods/'FreeUI/FreeUI/Data'
    path='art/ui/screens/gamescreen.screen'
    vm=fresh()
    vm.globals().K5Margin=max(0,min(.375,(width*3/(height*4)-1)/2))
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
    if width*3<=height*4:return
    scripts='game/taskbar.lua'
    src=(free/scripts).read_text('latin1')
    for key,count in [('artTaskbar',5),('artMenubar',2)]:
        row=next(t for t in src.splitlines() if 'ui = "'+key+'"' in t and 'race_image' in t)
        src=src.replace(row,'\n'.join([row]+[row.replace(key,key+'K5'+str(i)) for i in range(2,count+1)]))
    (data/scripts).parent.mkdir(exist_ok=True,parents=True)
    (data/scripts).write_text(src,'latin1')
def build(mods,data):
    config=mods.parent/'Local.ini'
    ini=config.read_text('latin1') if config.is_file() else ''
    def setting(key,fallback):
        match=re.search(r'(?mi)^'+key+r'=(\d+)',ini)
        return int(match[1]) if match else fallback
    width=int(os.getenv("K5_WIDTH",setting("screenwidth",1920)))
    height=int(os.getenv("K5_HEIGHT",setting("screenheight",1080)))
    layout(mods,data,width,height)
    print('K5 HUD',width,height)
