"""Check compiled investigation routes and the evidence notebook."""
from pathlib import Path
import ast, re, json, random, hashlib
from itertools import product
from build_prototype import ARGUMENTS, CARDS, SUSPECTS, SOLO_MARKS, WALK_X, camera_aspect
from collections import Counter
from functools import lru_cache
from PIL import Image, ImageChops, ImageOps
from scene_staging import (
    DINING_FOCUS, FLOOR_MARKS, FULL_SOURCE_WIDTH, GROUND_PAD, SEATED_POSES, TABLE_VIEWS,
    dialogue_camera, opaque_shape, seated_crop_bottom, seated_image, shoe_profiles, silhouette_floor, table_seat,
)
ROOT=Path(__file__).resolve().parent
story=json.loads((ROOT/'parsed_story.json').read_text('utf8'))
BG={b['id']:b for b in json.loads((ROOT/'build_manifest.json').read_text('utf8'))['backgrounds_planned']}
initial_vars=story['vars']
scenes={s['id']:s['actions'] for s in story['scenes']}
backgrounds=story['assets']['backgrounds']
seen_backgrounds=set()
visual_states={}
dialogue_views={}
exchanges=set()
placements={}
rendered_assets={item['destination']:item for item in json.loads((ROOT/'build_manifest.json').read_text('utf8'))['characters']}

@lru_cache(maxsize=None)
def image_size(path):
    with Image.open(path) as image:
        return image.size


@lru_cache(maxsize=None)
def compile_expression(s):
    s=s.replace('&&',' and ').replace('||',' or ')
    s=re.sub(r'\btrue\b','True',s);s=re.sub(r'\bfalse\b','False',s)
    tree=ast.parse(s.strip(),mode='eval')
    allowed=(ast.Expression,ast.BoolOp,ast.And,ast.Or,ast.Compare,ast.Eq,ast.NotEq,ast.GtE,ast.Name,ast.Load,ast.Constant,ast.BinOp,ast.Add)
    assert all(isinstance(n,allowed) for n in ast.walk(tree)),s
    return compile(tree,'<dsl>','eval')

def evaluate(s,v):
    return eval(compile_expression(s),{'__builtins__':{}},v)

def execute(actions,v,seen=None,texts=None):
    for a in actions or []:
        t=a['type']
        if t=='set':
            key,expr=a['expression'].split('=',1);v[key.strip()]=evaluate(expr,v)
        elif t=='if_block':
            chosen=next((b['actions'] for b in a['branches'] if evaluate(b['condition'],v)),a.get('elseActions',[]))
            result=execute(chosen,v,seen,texts)
            if result:return result
        elif t=='if_expr' and evaluate(a['condition'],v):return ('goto',a['target'])
        elif t=='goto':return ('goto',a['target'])
        elif t=='choice':return ('menu',a['choices'])
        elif t=='bg':
            bg=a['bgId']
            assert bg in backgrounds and bg==v['background_slot'],(bg,v['background_slot'])
            v['_shown_background']=bg
            seen_backgrounds.add(bg)
        elif t in ('say','text'):
            if t=='say':
                if a['charVar']=='ilya' and not v.get('_shown_character') and BG[v['_shown_background']].get('base',v['_shown_background']) in ('BG24','BG232'):
                    # Explicit first-person inspection requested by the author.
                    continue
                assert v.get('_shown_character')==a['charVar'],('speaker portrait missing',a)
                bg=v.get('_shown_background')
                visual=v['_visual']
                image_path=story['assets']['characters'][visual['charId']]['images'][visual['emotion']]
                image=rendered_assets[image_path]
                group=image.get('layers')
                shot=bg
                view=BG[shot]
                bg=view.get('base',shot)
                if 'speaker' in view:
                    assert shot.startswith(bg+'_'+visual['charId']+'_'),shot
                if group:
                    assert bg==image['camera'] and BG[bg]['type']=='Общий вид',(bg,image)
                    assert image['speaker'] in {layer['character'] for layer in group},image
                    zoom=view['zoom']
                    dx=(view['focus']-DINING_FOCUS.get(bg,.5))*camera_aspect(bg)
                    if view.get('hall_closeup'):
                        assert len(group)==1 and visual['scale']*.85>zoom,visual
                    else:
                        assert abs(visual['scale']*.85-zoom)<.0001,visual
                        assert abs(1-.85*visual['focusY']-.5*zoom-view['origin']*(1-zoom))<.0001
                        assert abs(visual['focusX']-.5-dx)<.0001
                    if len(group)>1:
                        assert shot in (bg+'_shared',bg+'_shared_table_moved'),shot
                    else:
                        assert image['speaker']==view['speaker']
                    seat=None
                else:
                    pose=image['pose']
                    assert bg==dialogue_camera(pose,v['conversation_slot']) and BG[bg]['type']=='Общий вид',('wrong conversation background',a,bg,visual,v['conversation_slot'])
                    assert (pose in SEATED_POSES)==(bg in TABLE_VIEWS),(pose,bg)
                    seat=table_seat(pose,bg) if bg in TABLE_VIEWS else None
                rim_ratio=None
                foot_ratio=None
                floor_y=None
                offset_x=(.5-visual['focusX'])*.85*visual['scale'] if group else 0
                top=1-.85*visual['focusY']-.425*visual['scale']
                if seat is not None:
                    crop=image['seating']
                    height=seated_crop_bottom(crop['row'],crop['slope'])-crop['top']
                    rim_ratio=(crop['row']-crop['top'])/height
                    rim=top+.85*visual['scale']*rim_ratio
                    offset_x=(.5-visual['focusX'])*.85*visual['scale']*FULL_SOURCE_WIDTH/height
                    assert abs(rim-seat.rim_y)<.0001 and abs(offset_x-seat.x)<.0001,(bg,pose,rim,offset_x,seat)
                elif not group:
                    source=ROOT.parent/Path(image['source'])
                    width,height=image_size(source)
                    mark=FLOOR_MARKS.get(bg)
                    expected_x=0
                    if image['grounded']:
                        height+=GROUND_PAD
                        foot_ratio=silhouette_floor(source)/height
                        floor_y=mark.y
                        expected_x=mark.x+WALK_X.get(view["speaker"],0)
                        assert abs(top+.85*visual['scale']*foot_ratio-floor_y)<.0001, (bg,visual)
                    else:
                        expected_x=SOLO_MARKS[view['speaker']][1]
                        assert image['reverse']==(visual['charId']!='ilya')
                        assert top>=.1349 and top+.85*visual['scale']>=.9939, (bg,visual)
                    offset_x=(.5-visual['focusX'])*.85*visual['scale']*width/height
                    assert abs(offset_x-expected_x)<.0001,(bg,visual)
                scene=v.get('_scene','')
                actor=visual['charId']
                angle=(view['path'],view.get('focus'),view.get('zoom'),view.get('origin'))
                cast=tuple(row['character'][0] for row in group) if group else ()
                placements.setdefault(scene,{})[actor+' '+bg+' '+''.join(cast)]=v['conversation_slot']
                previous=v.get('_last_angle')
                if previous and previous[0]!=actor:
                    exchanges.add((scene,previous[1],shot))
                    # A fixed camera at the room centre is explicitly allowed.
                    # Speaker identity is checked against the visible portrait
                    # and the group above, not inferred from a changed angle.
                v['_last_angle']=(actor,shot,angle)
                dialogue_views.setdefault((scene,angle),set()).add(actor)
                key=(shot,visual['charId'],visual['emotion'],visual['scale'])
                visual_states[key]={
                    'background':shot,'backgroundPath':view['path'],
                    'backgroundFocus':view.get('focus',DINING_FOCUS.get(bg)),'zoom':view.get('zoom',1),'origin':view.get('origin',.5),'show':visual,'text':a['text'],
                    'tableEdge':seat.rim_y if seat else None,'rimRatio':rim_ratio,
                    'footY':floor_y,'footRatio':foot_ratio,
                    'top':top,'seatX':offset_x,'group':bool(group),
                }
            if a['text'].startswith('Осмотр · '):
                bg=v['_shown_background']
                assert BG[bg]['type']!='Общий вид' and v['detail_shot'] and not v.get('_shown_character'),bg
            if texts is not None:texts.append(a['text'])
        elif t=='char':
            v['_shown_character']=a.get('charId')
            if a.get('charId'):
                v['_visual']=a
                assert not v['detail_shot'], 'sprite overlaps a detail shot'
                assert a['emotion'] in story['assets']['characters'][a['charId']]['images']

def walk(start, route, variables=None, rng=None, stop=()):
    v=dict(initial_vars if variables is None else variables)
    visited=[]; clicks=[]; texts=[]; sid=start
    for _ in range(400):
        if sid in stop:return sid,v,visited,clicks,texts
        v['_shown_character']=None  # gotoScene hides the character in the native engine.
        visited.append(sid)
        v['_scene']=sid
        result=execute(scenes[sid],v,texts=texts)
        if not result:
            assert re.fullmatch(r'E[1-8]',sid),sid
            return sid,v,visited,clicks,texts
        kind,target=result
        if kind=='menu':
            opts={o['actions'][0]['target']:o['text'] for o in target}
            requested=route.get(sid)
            if isinstance(requested,list):
                requested=requested.pop(0)
            if requested is None:
                available=[k for k in opts if not k.startswith('review_')]
                requested=rng.choice(available) if rng else available[0]
            assert requested in opts,(sid,requested,opts)
            clicks.append(opts[requested])
            target=requested
        sid=target
    raise AssertionError(('nonterminating route',visited[-15:]))

def selected_verdict(state, selected, suspect):
    v=dict(state,suspect='arkady' if suspect in ('private','public') else suspect,
           private_accusation=suspect=='private',journal_presenting=True)
    for key,_,_,_ in CARDS:v['take_'+key]=key in selected
    return walk('submit_argument',{},v)

def route_for(early,middle,late):
    route={'s02':'s02A','s08':'s08B' if early else 's08A',
           's15':'s15_night' if middle else 's15_objects',
           's20':'s20A','s21_menu':'start_witnesses' if late else 's22',
           's27_menu':'s27_arkady','s27_arkady':'s27B','s28':'s28A'}
    if late and not middle:route['r22']='r22_n'
    if not late and not middle:route['s24']='s24B'
    return route

def card_title(key):
    return next(title for k,_,title,_ in CARDS if k==key)

def verify_search_by_scheme():
    for trace, plan, corner, packing_map in product((False, True), repeat=4):
        clues=dict(trace=trace,plan=plan,corner=corner,packing_map=packing_map)
        expected=(trace or plan) and (corner or packing_map)
        _,state,_,_,lines=walk('s20',{'s20':'s20B'},dict(initial_vars,**clues),
                               stop={'s20_after'})
        assert state['found']==expected and state['search_incomplete']==(not expected),clues
        assert any(line.startswith('Нашёл.') for line in lines)==expected,clues
        assert any('поиск по схеме не дал результата' in line for line in lines)==(not expected),clues
        assert ('Осмотр · Край покрывала.' in lines)==expected,clues
        _,_,_,_,cards=walk('journal_open_0',{},state,stop={'next_found','journal_0'})
        assert any(line.startswith(card_title('found')+'.') for line in cards)==expected,clues
        if not expected:
            _,late,_,_,late_lines=walk('s24A',{},state,stop={'s25'})
            assert late['found'] and 'Осмотр · Край покрывала.' in late_lines,clues

def verify():
    verify_search_by_scheme()
    menu=lambda sid: execute(scenes[sid],dict(initial_vars))[1]
    final=menu('final_menu')
    assert [option['text'] for option in final[:5]]==list(SUSPECTS.values())
    assert [option['actions'][0]['target'] for option in final[:5]]==['choose_'+key for key in SUSPECTS]
    assert [option['text'] for option in menu('s27_menu')[:5]]==list(SUSPECTS.values())
    assert all(len(menu('s27_'+key))==3 for key in SUSPECTS)
    for key in SUSPECTS:
        _,v,visited,_,_=walk('choose_'+key,{},stop={'evidence_home'})
        assert visited==['choose_'+key] and v['suspect']==key
    examples={}; endings=Counter()
    expected={'found','claim','book_checked','bundle'}
    for bits in product((False,True),repeat=3):
        name=''.join('B' if bit else 'A' for bit in bits)
        _,v,visited,clicks,_=walk('s01',route_for(*bits),stop={'final_menu'})
        assert {f's{i:02}' for i in range(1,30)}<=set(visited),(name,visited)
        assert set(k for k in expected if v[k])==expected,(name,v)
        alternates={'r09','r10','r11','r12','r13'} if bits[0] else set()
        if bits[1]:alternates|={'r16','r17','r18','r19'}
        if bits[2]:alternates|={'r22','r23','r24'}
        assert alternates <= set(visited),(name,alternates,visited)
        e,*_=selected_verdict(v,expected,'private')
        assert e=='E1',(name,e)
        examples[name]={'choices_to_final_menu':clicks,'facts':{key:v[guard] for key,guard,_,_ in CARDS}}

    for route, expected_scenes in (
        (dict(route_for(False,True,True),s06='s06A',s09='s09A',s15='s15C',r16='r16A'),{'s15C','r16A'}),
        (dict(route_for(False,True,True),s06='s06B',s13='s13B',r17='s17C',s20='s20C'),{'s17C','s20C'}),
        (dict(route_for(False,False,False),s12='s12A',s16='s16B',s24='s24D'),{'s24D'}),
    ):
        _,_,visited,_,_=walk('s01',route,stop={'final_menu'})
        assert expected_scenes<=set(visited)

    _,unconfirmed,_,_,_=walk('s01',dict(route_for(False,True,False),s13='s13A',s24='s24_access',s27_arkady='s27A'),
                              stop={'final_menu'})
    assert unconfirmed['album_hearsay'] and not unconfirmed['claim']
    for argument in ARGUMENTS[1:]:
        route=dict(route_for(False,True,False),s10='s10A',r18='r18A',s23_objects='s23_patch')
        if 'denial' in argument:route['s27_arkady']='s27A'
        _,v,_,_,_=walk('s01',route,stop={'final_menu'})
        assert argument <= {key for key,guard,_,_ in CARDS if v[guard]}
        assert selected_verdict(v,argument,'public')[0]=='E2'

    rng=random.Random(20261106)
    for _ in range(256):
        _,v,visited,_,_=walk('s01',{},rng=rng,stop={'final_menu'})
        assert {f's{i:02}' for i in range(1,30)}<=set(visited)
        avail={key for key,guard,_,_ in CARDS if v[guard]}
        for suspect,ending in (('vera','E3'),('nikita','E4'),('sofya','E5'),('tamara','E6')):
            result,*_=selected_verdict(v,avail,suspect)
            assert result==ending
            endings[result]+=1
        for argument in ARGUMENTS:
            selected=argument&avail
            e,*_=selected_verdict(v,selected,'public')
            assert e==('E2' if argument<=avail else 'E7'),(selected,e)
            endings[e]+=1
        result,*_=walk('accuse_refuse',{},v)
        assert result=='E8'
        endings[result]+=1

    final_room=dict(initial_vars,background_slot='BG79',conversation_slot='BG79',_shown_background='BG79')
    available=dict(final_room,**{guard:True for _,guard,_,_ in CARDS})
    for argument in ARGUMENTS:
        ending,*_=selected_verdict(available,argument,'public')
        assert ending=='E2'
        for key,guard,_,_ in CARDS:
            changed=argument^{key}
            assert selected_verdict(available,changed,'public')[0]=='E7'
            if key in argument:
                assert selected_verdict(dict(available,**{guard:False}),argument,'public')[0]=='E7'

    # Walk the actual reader menus. Unseen records are skipped in either direction
    # and cannot be selected, even if navigation enters their generated scene.
    state=dict(final_room,found=True,dust_seen=True,journal_presenting=True,suspect='arkady')
    _,v,visited,_,texts=walk('evidence_home',{
        'evidence_home':['journal_open_0','review_argument'],
        'card_found':['pick_found','next_found','journal_0'],
        'card_dust_seen':['pick_dust_seen','unpick_dust_seen','back_dust_seen'],
        'review_argument':'accusation_format','accusation_format':'submit_public',
    },state,stop={'E7'})
    assert v['take_found'] and not v['take_dust_seen']
    assert not any(card_title(k) in line for k in ('book_checked','cover_match','key_seen','photo_seen') for line in texts)
    assert v['argument_summary']==card_title('found')

    manifest=json.loads((ROOT/'build_manifest.json').read_text('utf8'))
    assert len(backgrounds)==manifest['active_backgrounds']
    for bg,asset in backgrounds.items():
        path=asset['file'] if isinstance(asset,dict) else asset
        assert path==BG[bg]['path'] and (ROOT.parent/'game'/path).is_file(),bg
        if bg in TABLE_VIEWS:
            with Image.open(ROOT.parent/'game'/path) as image:
                assert image.width/image.height >= 10/16, (bg,image.size)
    for item in manifest['characters']:
        dst=(ROOT.parent/item['outside_game'] if not item.get('runtime',True)
             else ROOT.parent/'game'/item['destination'])
        assert hashlib.sha256(dst.read_bytes()).hexdigest()==item['sha256']
        if 'layers' in item:
            assert [rendered_assets[layer['path']]['sha256'] for layer in item['layers']]==item['layer_hashes']
            with Image.open(dst) as group:
                assert group.mode=='RGBA' and group.size==(item['canvas_height'],)*2
                assert group.getchannel('A').getbbox() is not None
            continue
        source=ROOT.parent/Path(item['source'].replace('\\','/'))
        assert hashlib.sha256(source.read_bytes()).hexdigest()==item['source_sha256'],source
        with Image.open(source) as original,Image.open(dst) as rendered:
            seating=item.get('seating')
            if seating:
                full_path=ROOT.parent/seating['full']
                assert hashlib.sha256(full_path.read_bytes()).hexdigest()==seating['full_sha256']
                alpha=seated_image(full_path,seating['top'],seating['row'],
                                   seating['slope'],seating['mirrored']).getchannel('A')
                assert alpha.size==rendered.size
                assert ImageChops.difference(alpha,rendered.getchannel('A')).getbbox() is None,dst
            else:
                source_alpha=original.getchannel('A')
                if item.get('reverse'):source_alpha=ImageOps.mirror(source_alpha)
                rendered_alpha=rendered.getchannel('A')
                if item['grounded']:
                    assert rendered.size==(original.width,original.height+GROUND_PAD),dst
                    source_alpha=ImageOps.expand(source_alpha,(0,0,0,GROUND_PAD))
                    shadow=ImageChops.subtract(rendered_alpha,source_alpha)
                    added=shadow.getbbox()
                    assert ImageChops.subtract(source_alpha,rendered_alpha).getbbox() is None,dst
                    assert added and added[1] > original.height * .75,dst
                    shape=opaque_shape(original)
                    for profile in shoe_profiles(shape,shape.getbbox()[3]):
                        assert any(shadow.getpixel((x,y+3))>=48 for x,y in profile),dst
                else:
                    assert original.size==rendered.size
                    assert ImageChops.difference(source_alpha,rendered_alpha).getbbox() is None,dst
    approved=json.loads((ROOT.parent/'characters/scene_ready_v1/manifest.json').read_text('utf8'))
    for asset in approved['assets']:
        original=ROOT.parent/'characters/scene_ready_v1'/asset['path']
        assert hashlib.sha256(original.read_bytes()).hexdigest()==asset['sha256'],original
    (ROOT/'scene_placements.json').write_text(json.dumps(placements,ensure_ascii=False,indent=2),encoding='utf8')
    report={'status':'passed','dialogue_exchanges':len(exchanges),'scene_views':len(dialogue_views),'block_combinations':len(examples),'story_moments_per_route':30,
            'planned_consequential_decisions':22,'random_investigations':256,
            'endings':dict(endings),'final_verdicts_checked':sum(endings.values()),
            'three_exact_evidence_sets':True,'seen_only_and_unmark_checked':True,'symmetric_suspect_menus':True,
            'registered_backgrounds':len(backgrounds),'backgrounds_seen_on_test_routes':len(seen_backgrounds),
            'examples':examples}
    (ROOT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT/'visual_states.json').write_text(json.dumps(list(visual_states.values()),ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if k!='examples'},ensure_ascii=False))

if __name__=='__main__':
    verify()
