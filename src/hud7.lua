-- Extend the logical 4:3 canvas without stretching the minimap or buttons.
-- Screen coordinates use 1.0 per 4:3 width. Presentation coordinates are local.
do
    local dx = K5Margin
    local function find(g,key)
        for _,w in ipairs(g.Children) do
            if w.name == key then return w end
        end
        error(key)
    end
    local function shift(w,n)
        w.position[1] = w.position[1] + n
    end
    local function widen(w,n)
        w.size[1] = w.size[1] + n
    end
    local function duplicate(t)
        if type(t)~="table" then return t end
        local r={}
        for k,v in pairs(t) do r[k]=duplicate(v) end
        return r
    end
    local function skin(group,name,slices)
        local old=find(group,name)
        local items={}
        for _,w in ipairs(group.Children) do
            if w~=old then
                table.insert(items,w)
            else
                for i,cut in ipairs(slices) do
                    local x0,x1,to,width=cut[1],cut[2],cut[3],cut[4]
                    local art=duplicate(old)
                    local scale=width/(x1-x0)
                    art.position[1]=-x0*scale
                    art.size[1]=scale
                    art.name=i==1 and name or name.."K5"..i
                    art.Presentation.Art[1].ID=art.Presentation.Art[1].ID+500000+i
                    table.insert(items,{type="Group",name="K5"..name..i,
                       position={to,0},size={width,group.size[2]},Clip=true,
                       HitArea={},Children={art}})
                end
            end
        end
        group.Children=items
    end
    local root=Screen.Widgets
    local bg=find(root,"grpBackground")
    local bar=find(bg,"grpTaskbar")
    local top=find(bg,"grpMenubar")
    -- FreeUI paints the brain *behind* the taskbar frame. Keep that draw
    -- order and its SCAR button, but split the two overlapping input boxes.
    -- The upper quarter of the standard toggle covers the glowing lobes.
    -- Its lower three quarters (the jaw) remain the mouse toggle. Both move
    -- with grpTaskbar. The Dark Eldar have their own untouched button.
    local brain=find(bar,"btnTyranidBrain")
    local jaw=find(bar,"btnHideTaskbar")
    local split=jaw.position[2]+jaw.size[2]*.25
    local bottom=(split-brain.position[2])/brain.size[2]
    brain.HitArea={{type="Rectangle",position={.075,.06},size={.85,bottom-.06}}}
    jaw.HitArea={{type="Rectangle",position={0,.25},size={1,.75}}}
    -- Native 4:3 keeps its original art, minimap and input canvas.
    if dx==0 then return end
    -- FreeUI's 4:3 input rectangles end at x=1, inside the first command
    -- column at 1920x1080. Use the DE play screen's input extents on both
    -- layers. Keep the 4:3 coordinate origin so the world and HUD stay put.
    local world=find(root,"ctmSimVis")
    Screen.AspectRatio=1.33333
    for _,widget in ipairs({root,world}) do
        widget.HitArea={{type="Rectangle",position={-2,0},size={5,1}}}
    end
    world.size[2]=1
    root.Clip=false
    bg.Clip=false
    bar.Clip=false
    shift(bg,-dx)
    widen(bg,2*dx)
    for _,w in ipairs(bg.Children) do
        if w==top or w==bar or w.name=="grpWarnings" then
            widen(w,2*dx)
        elseif w.name=="grpAllHelpText" then
            shift(w,2*dx)
        elseif w.name~="grpMinimap" and w.name~="grpHero" and w.name~="grpEventCue" and w.name~="grpScarUI" then
            shift(w,dx)
        end
    end
    for _,w in ipairs(find(bg,"grpWarnings").Children) do
        shift(w,w.name=="txtCriticalWarning" and dx or 2*dx)
    end
    for _,w in ipairs(top.Children) do
        if w.position[1]>.30 then shift(w,2*dx) end
    end
    for _,w in ipairs(bar.Children) do
        if w.name=="txtPlayerName" or w.name=="txtForceName" or w.name=="btnTyranidBG"
           or w.name=="btnOrdoXenosBG" or w.name=="btnKhorneBG" or w.name=="grpMultipage"
           or w.name=="grpAddOns" or w.name=="grpMultiSquadSelection" or w.name=="grpSquadHold" then
            shift(w,dx)
        elseif w.position[1]>.62 then shift(w,2*dx)
        elseif w.position[1]>.40 then shift(w,dx) end
    end
    local single=find(bar,"grpSingleSquadSelection")
    widen(single,2*dx)
    shift(find(single,"grpStats"),dx)
    widen(find(bar,"grpStructureSelection"),2*dx)
    -- Only expand the quiet areas of the skin on either side of the brain.
    skin(bar,"artTaskbar",{{0,.378,0,.378},{.378,.447,.378,.069+dx},
        {.447,.552,.447+dx,.105},{.552,.615,.552+dx,.063+dx},{.615,1,.615+2*dx,.385}})
    skin(top,"artMenubar",{{0,.5,0,.5},{.5,1,.5+2*dx,.5}})
end
