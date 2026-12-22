"""Compile the complete v9 staging script into the teacher's unmodified DSL."""
from pathlib import Path
import re, json, hashlib, subprocess
from PIL import Image, ImageChops, ImageDraw
from functools import lru_cache
from scene_staging import (
    CONVERSATION_VIEWS, DINING_DAY, DINING_EVENING, DINING_FOCUS, DINING_HEAD_SHOTS, DINING_VIEWS, FLOOR_MARKS, FULL_SOURCE_WIDTH,
    GROUND_PAD, LOW_TABLE, LOW_TABLE_EXTRA_ROWS, ROOM_LIGHT_KEYS, SOURCE_HEIGHT, STANDING_HEIGHT,
    SEATED_POSES, SEATED_ROWS, TABLE_VIEWS, dialogue_camera, framing_for, grade_character, opaque_shape, shoe_profiles,
    lighting_for, seated_camera, seated_crop_bottom, silhouette_floor, table_seat,
)

ROOT = Path(__file__).resolve().parent.parent
DEV = ROOT / 'prototype_dev'
SRC = DEV / 'scenario_v9'
GAME = ROOT / 'game'
GALLERY_DEV=DEV/'house_audit_2026_12_14'
GALLERY_PROJECTIONS=json.loads((GALLERY_DEV/'geometry/projections.json').read_text('utf8'))
HALL_PROJECTIONS=json.loads((DEV/'final_visual_2026_12_16/hall/hall_projections.json').read_text('utf8'))
HALL_MODEL=json.loads((DEV/'final_visual_2026_12_16/hall/hall_model.json').read_text('utf8'))
GALLERY_VIEWS={'BG15':'wide','BG16':'north','BG18':'south','BG19':'wide','BG21':'north',
               'BG24':'threshold','BG30':'measure','BG219':'window','BG220':'south','BG223':'window','BG230':'south','BG232':'threshold'}
PEOPLE = {
    'Илья': ('ilya', 'ilya_sokolov', '#B7CCDC'),
    'Аркадий': ('arkady', 'arkady_vorontsov', '#BED0B0'),
    'Вера': ('vera', 'vera_vorontsova', '#E1B9BF'),
    'Никита': ('nikita', 'nikita_vorontsov', '#CEC9BD'),
    'Софья': ('sofya', 'sofya_lebedeva', '#BDD1D4'),
    'Тамара': ('tamara', 'tamara', '#C4C3DD'),
}
EMOTIONS = dict(zip(('обычный','грустный','злой','удивлённый','весёлый'), ('normal','sad','angry','surprised','happy')))
LETTERS = {'А':'A', 'Б':'B', 'В':'C'}
FLAGS = set()
GROUP_ASSETS = {}
STAGING = []
COUNTS = {'dialogue': 0, 'narration': 0, 'background_cues': 0, 'item_view_steps': 0}
SCENE_ROOT=ROOT/'characters/scene_ready_v1'
SCENE_MANIFEST=json.loads((SCENE_ROOT/'manifest.json').read_text('utf8'))
ASSETS={a['resource_key']:dict(a,source_file=str((SCENE_ROOT/a['path']).relative_to(ROOT)),resolution='scene_ready') for a in SCENE_MANIFEST['assets']}
SOURCE_BANK={}
for name,(_,folder,_) in PEOPLE.items():
    for a in json.loads((ROOT/'characters'/folder/'staging_v1/manifest.json').read_text('utf8'))['assets']:
        SOURCE_BANK[(name,a['pose'],a['emotion'])]=(folder,a)

@lru_cache(maxsize=None)
def resolve_asset(name,pose,emotion,crop):
    if pose=='base':pose={'Илья':'I01','Аркадий':'A01','Вера':'V01','Никита':'N01','Софья':'S01','Тамара':'T01'}[name]
    key=f'{pose.lower()}_{emotion}_{crop}'
    if key in ASSETS:return ASSETS[key]
    cid,folder,_=PEOPLE[name]
    short={'sofya':'sofia'}.get(cid,cid)
    source=None
    if key=='a01_sad_full':
        source=DEV/'december_art/arkady_quiet_sad.png'
        ASSETS[key]=dict(ASSETS['a01_normal_full'],emotion=emotion,resource_key=key,
                         path=f'assets/characters/arkady/{key}.png',source_file=str(source.relative_to(ROOT)),
                         sha256=hashlib.sha256(source.read_bytes()).hexdigest(),resolution='december_derivative')
        return ASSETS[key]
    bank=SOURCE_BANK.get((name,pose,emotion))
    if bank:
        _,a=bank
        if crop=='full':source=ROOT/'characters'/folder/'staging_v1'/a['full']
        else:
            export=next((e for e in a['exports'] if e['crop']==crop),None)
            if export:source=ROOT/'characters'/folder/'staging_v1'/export['path']
    if source is None:
        # Some exact base crops were not needed in the original 104 exports.
        base=base_png(folder,crop,emotion)
        if base.stem.startswith(pose.lower()+'_'):source=base
    if source is not None:
        asset={'character':name,'pose':pose,'emotion':emotion,'crop':crop,'resource_key':key,
               'path':f'assets/characters/{short}/{key}.png','source_file':str(source.relative_to(ROOT)),
               'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'pose_override':None,'resolution':'approved_source_export'}
    else:
        # Newly visible item-dialogue combinations were outside v9's 104-art
        # brief. Preserve the correct emotion/crop with an explicit pose alias.
        candidates=[a for a in ASSETS.values() if a['character']==name and a['emotion']==emotion
                    and a['crop']==crop and a['resolution']=='scene_ready' and 'lighting' not in a
                    and (pose in SEATED_POSES or a['pose'] not in SEATED_POSES)]
        candidates.sort(key=lambda a:(a['pose'].endswith('04')!=pose.endswith('04'),not a['pose'].endswith('01'),a['resource_key']))
        if not candidates:
            source=base_png(folder,crop,emotion)
            actual={'character':name,'pose':source.stem.split('_')[0].upper() if re.match(r'^[a-z]\d\d_',source.stem) else 'base','emotion':emotion,'crop':crop,
                    'path':f'assets/characters/{short}/base_{emotion}_{crop}.png','source_file':str(source.relative_to(ROOT)),
                    'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'pose_override':None}
        else:actual=candidates[0]
        asset=dict(actual,resource_key=key,requested_pose=pose,resolution='closest_approved_pose')
    ASSETS[key]=asset
    return asset

@lru_cache(maxsize=None)
def base_png(folder,crop,emotion):
    pattern='angry_arms_down.png' if folder=='sofya_lebedeva' and emotion=='angry' else '*'+emotion+'.png'
    candidates=list((ROOT/'characters/tone_matched_v2'/folder/crop).glob(pattern))
    assert len(candidates)==1,(folder,crop,emotion,candidates)
    return candidates[0]

@lru_cache(maxsize=None)
def standing_bounds(source):
    with Image.open(source) as image:
        _,crown,_,feet=image.getchannel('A').point(lambda alpha:255 if alpha>=128 else 0).getbbox()
    return crown,feet


def tamara_at_floor(source, nominal_gain, floor, ilya_pose='I01'):
    """Project Tamara at 94% of Ilya's height on the same floor plane."""
    reference=ROOT/resolve_asset('Илья',ilya_pose,'normal','full')['source_file']
    reference_head,reference_feet=standing_bounds(reference)
    head,feet=standing_bounds(source)
    gain=nominal_gain*(reference_feet-reference_head)*STANDING_HEIGHT['Тамара']/(feet-head)
    return gain,floor-gain*feet


@lru_cache(maxsize=None)
def placement(resource_key, framing, camera):
    asset=ASSETS[resource_key]
    seating=asset.get('seating')
    if seating:
        height=seated_crop_bottom(seating['row'],seating['slope'])-seating['top']
        layer=seated_layer(resource_key,camera,camera)
        gain,top=layer['gain'],layer['top']
        focusx=.5-layer['x']/(gain*FULL_SOURCE_WIDTH)
        scale=gain*height/.85
    else:
        source=ROOT/asset['source_file']
        with Image.open(source) as image:
            width, height=image.size
        mark=FLOOR_MARKS.get(camera)
        if framing=='full':
            gain=mark.projection*STANDING_HEIGHT[asset['character']]/SOURCE_HEIGHT
            top=mark.y-gain*silhouette_floor(source)
            height+=GROUND_PAD
            x=mark.x+WALK_X.get(asset['character'],0)
        else:
            # Fixed three-quarter portrait, with the same eye line for all
            # expressions. Full sources let the dialogue cover the lower crop.
            gain=1.20/SOURCE_HEIGHT
            top=.135
            x=SOLO_MARKS[asset['character']][1]
            if asset['character']=='Тамара':
                _,feet=standing_bounds(source)
                gain,top=tamara_at_floor(source,gain,top+gain*feet)
        scale=gain*height/.85
        focusx=.5-x/(gain*width)
    # The engine draws the sprite at .85 * scale times the stage height.
    focusy=(1.-top)/.85-scale/2
    return f'pos=center focusx={focusx:.6f} focusy={focusy:.6f} scale={scale:.6f}'


def lit_asset(asset, lighting, camera, grounded=False, reverse=False):
    suffix='_'+lighting
    room_light=ROOM_LIGHT_KEYS.get(camera)
    if asset['pose'] in SEATED_POSES:
        if camera in DINING_VIEWS:
            suffix = '_'+lighting.removeprefix('dining_')+'_dining'
        else:
            suffix += '_low_table' if camera == LOW_TABLE else '_table'
    if grounded:
        suffix += '_floor'
    if room_light:
        suffix += '_'+room_light
    if reverse: suffix += '_reverse'
    key=asset['resource_key']+suffix
    if key not in ASSETS:
        path=Path(asset['path'])
        ASSETS[key]=dict(asset,resource_key=key,reverse=reverse,lighting=lighting,grounded=grounded,room_light=room_light,
                         path=path.with_stem(path.stem+suffix).as_posix())
        if asset['pose'] in SEATED_POSES:
            folder,source_asset=SOURCE_BANK[(asset['character'],asset['pose'],asset['emotion'])]
            top=next(e['crop_box'][1] for e in source_asset['exports'] if e['crop']=='waist')
            row=SEATED_ROWS[asset['pose']]+(LOW_TABLE_EXTRA_ROWS if camera==LOW_TABLE else 0)
            if asset['pose']=='N04' and camera in ('BG89','BG90'):
                row=890
            ASSETS[key]['seating']={'full':asset.get('pocket_full',str(Path('characters')/folder/'staging_v1'/source_asset['full'])),
                                   'top':top,'row':row,'slope':table_seat(asset['pose'],camera).slope,
                                   'mirrored':camera in DINING_HEAD_SHOTS.values()}
    return key


# Reverse angles are separate paintings. They are never used as room or
# clue identifiers, so reading the notebook cannot change the scene.
REVERSES = {
    # id: (description, exposure, light direction)
    201: ('Кабинет: резервный ID единого дневного вида', 'day','wl'),
    203: ('Холл: от входа к лестнице','cool_day','wr'),
    204: ('Библиотека: вдоль книжных полок','day','wl'),
    205: ('Комната Ильи: от двери к изножью и письменному столу','cool_day','wl'),
    207: ('Холл: от галереи обратно к входной двери ночью','night','nr'),
    208: ('Кабинет: резервный ID единого вечернего вида','evening','el'),
    210: ('Холл: от лестницы в сторону прохода вечером','evening','hl'),
    211: ('Библиотека: вдоль полок ночью','night','nl'),
    213: ('Холл: справа от входной двери у перил','evening','hl'),
    215: ('Комната Ильи: обратный вид к изножью вечером','evening','el'),
    219: ('Галерея: у окна утром','cool_day','wl'),
    220: ('Галерея: стенд с каталогом утром','cool_day','wr'),
    222: ('Библиотека: от стола на дверь','day','wr'),
    223: ('Галерея: у окна вечером','evening','el'),
    225: ('Холл: южная стена с сундуком, банкеткой и консолью','cool_day','wr'),
    226: ('Холл: косой вид на консоль и входное остекление','cool_day','wl'),
    227: ('Холл: вид со стороны окна на нижний пролёт','evening','hl'),
    229: ('Холл: открытая входная дверь от консоли','cool_day','wl'),
    230: ('Галерея: южный вид после перестановки рабочего столика','cool_day','wr'),
    232: ('Галерея: с порога после перестановки рабочего столика','cool_day','wl'),
    228: ('Холл: дневной свет у нижней ступени','cool_day','wl'),
}
REVERSE_VIEWS={'BG'+str(i):row for i,row in REVERSES.items()}
ROOM_LIGHT_KEYS.update({k:v[2] for k,v in REVERSE_VIEWS.items()})

# A wide view establishes both places. The reverse looks past the other
# actor at one mark. Stay on the same side of the line of action.
COVERAGE={
    'BG96': {'Софья':227},
    'BG01': {'Тамара':213,'Никита':96},
    'BG13': {'Илья':203,'Тамара':225},
    'BG14': {'Тамара':225,'Аркадий':226,'Софья':203,'Никита':228},
    'BG15': {'Илья':18,'Софья':18}, 'BG16': {'Илья':18,'Софья':18},
    'BG18': {'Илья':223},
    'BG19': {'Илья':220,'Софья':220}, 'BG21': {'Илья':220,'Софья':220},
    'BG24': {'Илья':203}, 'BG30': {'Илья':219,'Софья':220,'Вера':219},
    # Library dialogue stays on the established centre camera. The former
    # independent reverses invented another room and displaced furniture.
    'BG47': {'Илья':215}, 'BG87': {'Илья':205},
    'BG70': {'Илья':82}, 'BG74': {'Илья':81,'Никита':89},
    'BG75': {'Илья':81,'Софья':89},
    'BG78': {'Софья':89},'BG79': {'Софья':89},
    'BG81': {'Вера':81}, 'BG82': {'Вера':82}, 'BG86': {'Вера':86},
    'BG89': {'Софья':89,'Тамара':89}, 'BG90': {'Софья':90,'Тамара':90},
}

def reverse_pan(camera,name):
    if camera=='BG210': return 1.09,-.042
    if camera=='BG213': return 1.14,-.043
    if camera=='BG18': return 1.18,.012
    if camera in ('BG221','BG224'):
        return 1.36,-.093
    if camera in ('BG214','BG218'):
        return (1.29,.085) if name=='Никита' else (1.25,.079)
    return {'Илья':(1.09,-.022),'Вера':(1.12,.032),'Никита':(1.16,-.042),
            'Софья':(1.10,.016),'Тамара':(1.19,-.046),'Аркадий':(1.08,.005)}[name]

def reverse_portrait(asset,camera,pose,scene,mirror):
    name=asset['character']
    number=COVERAGE.get(camera,{}).get(name)
    if not number or (camera=='BG36' and name=='Илья' and scene!='single'):
        return None
    target=f'BG{number:02}'
    seated=pose in SEATED_POSES
    if target in DINING_VIEWS:
        # A camera from the centre of the dining room still sees the table.
        # Keep each floor mark beside that person's actual chair.
        if seated and name != 'Тамара':
            return group_portrait(asset,camera,'solo')
        seat=table_seat(DINERS.get(name,'S04'),target)
        height=.600 if name=='Илья' else .643*STANDING_HEIGHT[name]
        layer=actor_layer(name,pose,asset['emotion'],target,seat.x,.245,height,
                          seat.rim_y,mirrored=mirror)
        return register_table_portrait(asset,target,scene+'_reverse_'+camera.lower()+'_'+pose.lower(),[layer])
    if pose in ('I03','I05'): pose='I02'
    if pose=='N05': pose='N03'
    if pose in ('S02','S05'): pose='S03'
    if pose in ('T02','T03','T05'): pose='T04'
    # Keep the seat and any adjacent empty space below the dialogue panel.
    height=1.42 if seated else (.96 if target in ('BG221','BG224') else 1.12)
    if target in ('BG210','BG213','BG227'): height=1.01
    x=(-.035 if name=='Илья' else .034)+reverse_pan(target,name)[1]
    if pose=='turn_left': mirror=False
    if pose=='I04': x+=.065
    if pose=='S04':
        x-=.06
        height=1.56
    if pose in ('V04','S04'): mirror=False
    top={'S04':.075,'I04':.092}.get(pose,.134)
    directed=beat_pose(asset,name,pose,asset['emotion'],target)
    if pose == 'turn_left' and directed != pose:
        mirror=True
    if pose=='V04' and asset['emotion']!='normal':
        mirror=True
    pocket=name=='Илья' and directed in ('I04','I05') and asset.get('book_away')
    layer=actor_layer(name,directed,directed_emotion(asset,name,directed,asset['emotion']),
                      target,x,top,height,mirrored=mirror,book_away=pocket)
    label=scene+'_reverse_'+camera.lower()+'_'+directed.lower()+('_pocket' if pocket else '')
    return register_table_portrait(asset,target,label,[layer])

def staged_portrait(asset, bg):
    if bg in ('BG04','BG05'):
        # The library latch is its own close-up. Replies return to the
        # established night view of the stairs and closed gallery door.
        name=asset['character']
        return room_group(asset,'BG04',[(name,asset['pose'],(-.09 if name=='Илья' else .085,.25,.54))],
                          'hall_night_'+asset['pose'].lower())
    if bg in ('BG31','BG35','BG36','BG42','BG43','BG233') and asset['pose'] not in SEATED_POSES:
        return room_group(asset,bg,[(asset['character'],asset['pose'],(0.,.25,.54))],
                          'library_solo_'+asset['pose'].lower())
    if bg in ('BG57','BG58','BG60','BG66') and asset['pose'] not in SEATED_POSES:
        pose = asset['pose']
        directed = beat_pose(asset, asset['character'], pose, asset['emotion'], bg)
        mirrored=bg=='BG57' and asset['character']=='Аркадий' and directed!='turn_left'
        layer=actor_layer(asset['character'],directed,directed_emotion(asset,asset['character'],directed,asset['emotion']),
                          bg,0,0,.435,mirrored=mirrored,book_away=asset.get('book_away',False))
        label=beat_label('study_solo',[directed] if directed != pose else [])
        return register_table_portrait(asset,bg,label,[layer])
    if bg=='BG49':
        return room_group(asset,bg,[(asset['character'],'I02',(0.,.24,.72))],'night_room')
    # A standalone answer at the dining table uses the same fixed seats as
    # the surrounding conversation. Source pose tags must not introduce a
    # foreground standing portrait between two seated shots.
    if bg in (DINING_DAY | DINING_EVENING) and asset['character']=='Тамара':
        return group_portrait(asset,bg,'solo')
    if bg in (DINING_DAY | DINING_EVENING) and asset['character'] in DINERS:
        seated=resolve_asset(asset['character'],DINERS[asset['character']],asset['emotion'],'waist')
        return group_portrait(seated,bg,'solo')
    if asset['pose'] in SEATED_POSES and seated_camera(asset['pose'],bg) is None:
        # Corridors, the gallery door and the epilogue have no seat at this mark.
        # Keep the speaking character and emotion from the approved artwork.
        asset=resolve_asset(asset['character'],'base',asset['emotion'],'waist')
    camera=dialogue_camera(asset['pose'],bg)
    if camera in DINING_VIEWS and asset['pose'] in ('A04','V04'):
        return register_table_portrait(asset,camera,'solo',[
            dining_featured_seat(asset['character'],asset['emotion'],camera),
        ])
    if asset['pose'] in SEATED_POSES and camera in GLASS_FOREGROUNDS:
        key=lit_asset(asset,lighting_for(camera),camera)
        return register_table_portrait(asset,camera,'solo',[seated_layer(key,camera,camera)])
    framing=framing_for(asset,camera)
    if framing=='full' and asset['pose'] not in ('I05','V05','N05'):
        framing='close'
    if camera=='BG14' and asset['pose']=='I05':
        asset=resolve_asset('Илья','I05',asset['emotion'],'full')
        return room_group(asset,'BG14',[('Илья','I05',(-.045,.16,.66))],'departure')
    if framing=='close':
        # A pointing hand extends well outside a narrow portrait. Switch to
        # the matching listening/writing pose before grading, never shrink
        # the face or move it sideways to follow that hand.
        close_pose={'I03':'I02','A05':'A01','A02':'A01','S02':'S03','V02':'V03','V05':'V03',
                    'T02':'T01','T03':'T04','T05':'T01'}.get(asset['pose'],asset['pose'])
        if asset['character']=='Софья' and asset['emotion']=='surprised':
            close_pose='S05'
        asset=resolve_asset(asset['character'],close_pose,asset['emotion'],'full')
        if asset['pose'] in ('I03','A05','S02','V02','T02','T03','T05'):
            asset=resolve_asset(asset['character'],'base',asset['emotion'],'full')
    if camera=='BG60' and asset['character']=='Аркадий':
        src=DEV/'house_audit_2026_12_14/arkady_shirt_full.png'
        asset=dict(asset,resource_key='arkady_shirt',pose='shirt',path='assets/characters/arkady/arkady_shirt.png',
                   source_file=str(src.relative_to(ROOT)),sha256=hashlib.sha256(src.read_bytes()).hexdigest())
    if framing=='close' or (camera=='BG14' and asset['character']=='Никита'):
        reverse=reverse_portrait(asset,camera,asset['pose'],'single',asset['character']!='Илья')
        if reverse: return reverse
    lighting=lighting_for(camera)
    if camera not in DINING_VIEWS:
        lighting=lighting.removeprefix('dining_')
    key=lit_asset(asset,lighting,camera,grounded=framing=='full',
                  reverse=framing=='close' and asset['character']!='Илья')
    return camera,key,placement(key,framing,camera)


DINERS = dict(zip(('Илья', 'Вера', 'Аркадий', 'Никита', 'Софья'), ('I04', 'V04', 'A04', 'N04', 'S04')))
# Match the approved seated art to the scale of the neighboring chair.
DINING_SPRITE_SCALE = {'Софья': .94}
DINING_CAST = {
    'BG81': ('Илья', 'Вера'), 'BG82': ('Илья', 'Вера'), 'BG86': ('Илья', 'Вера'),
    'BG91': ('Аркадий',), 'BG92': ('Аркадий',),
    'BG89': ('Тамара', 'Никита', 'Софья'), 'BG90': ('Тамара', 'Никита', 'Софья'),
}
STUDY_FORWARD_VIEWS = {'BG57','BG58','BG60','BG66'}
STUDY_REVERSE_VIEWS = {'BG234','BG235'}
PARTY_BACKGROUNDS = {
    'dinner': {'BG69', 'BG70'}, 'breakfast': {'BG74'}, 'approach': {'BG78'}, 'private': {'BG76','BG78'},
    'public': {'BG79', 'BG80'}, 'public_after_vera': {'BG80'},
}
GROUP_HEIGHT = 1254
HALL_CLOSEUP_SPEAKERS = {'BG225': 'Тамара', 'BG226': 'Аркадий'}
HALL_CLOSEUP_HEIGHT = 3072
# Fit the scene-height canvas within the engine's 85%-height character frame.
GROUP_POSITION = 'pos=center focusx=0.5 focusy=0.588235 scale=1.176471'
# Only the unchanged sideboard shot needs a glass foreground. The new
# window/head views keep tableware below the straight actor cutoff.
GLASS_FOREGROUNDS = {
    'BG90': ('BG90-glasses.png', (270, 924)),
}


# Rooms where both investigators can be framed together on unobstructed floor.
# The camera retains a separate single-speaker shot at a desk or in a doorway.
FLOOR_CONVERSATIONS = {
    'Никита': {
        'BG13': ('09','09A','09B','09_after','r09','r09A','r09B'),
        'BG43': ('r16A','r16C','r22_n','r23_n','r23_secret','s24B','s24_secret','s27_nikita_night'),
        'BG18': ('03','03A','03B','03_after'),
    },
    'Тамара': {
        'BG13': ('10','10A','10B','10C','10_after','r10','r10A','r10B'),
        'BG58': ('18','18A','18B','r18','r18A','r18B','s24C','s27_tamara_cover'),
    },
    'Софья': {
        'BG19': ('11','11A','11_after','12','12A','12B','16','16A','16B','16_after'),
        'BG21': ('11','11A','11_after','12','12A','12B','16','16A','16B','16_after'),
        'BG35': ('20','20A','20B','s24A','s24D'),
        'BG36': ('20A','s24A','s24D'),
    },
    'Вера': {
        'BG13': ('13','13A','13B','r13','r13A','r13B','r17B'),
        'BG24': ('17A','17_after','17_shared','r17A','s27_vera_path'),
        'BG31': ('futureA','futureB','s27_vera_plan'),
    },
    'Аркадий': {'BG60': ('19','22B','s23_patch','r24_patch'), 'BG57':('05',)},

}
FLOOR_CONVERSATIONS['Никита'].update({
    'BG42': ('15C','r16','r16A','r16C','r22_n','r23_n','r23_secret','s24_secret'),
    'BG87': ('r16B','s24B','s27_nikita_buyer','s27_nikita_night'),
})
FLOOR_CONVERSATIONS['Никита']['BG13']+=('15C',)
FLOOR_CONVERSATIONS['Тамара'].update({
    'BG31': ('18B','s24C'), 'BG42':('r23_order',),
    'BG66': ('r22_t','r23_t','s27_tamara_cover'),
    'BG47': ('05',), 'BG60':('s24C',), 'BG36':('s24C','s23_patch','r24_patch'),
})
FLOOR_CONVERSATIONS['Тамара']['BG58']+=('r10','r10A','r10B')
FLOOR_CONVERSATIONS['Софья']['BG19']+=('s27_sofya_photo','s27_sofya_reply')
FLOOR_CONVERSATIONS['Софья']['BG36']+=('20B',)
FLOOR_CAST = {(scene,bg):name for name,rooms in FLOOR_CONVERSATIONS.items()
              for bg,contexts in rooms.items() for scene in contexts}
FLOOR_SCENES = {scene for scene,_ in FLOOR_CAST}

def party_for_scene(context):
    if context=='h13': return 'table_return'
    if context in ('02','02A','02B','02_after'): return 'gallery_evening'
    if context in ('11B','r11B'): return 'threshold_tamara'
    if context in ('07','08','08A','08B','08_after'): return 'gallery_morning'
    if context in FLOOR_SCENES and context not in ('17_shared','17_after'): return context
    if context.startswith('reconstruction'): return 'night_walk'
    if context in ('discrepancy','discrepancyA'): return 'tamara_walk'
    if context=='discrepancyB': return 'nikita_walk'
    if context == '01': return 'hall'
    if context in ('29_private','E7_private','bridge'): return 'office'
    if context in ('04', '04A', '04B', '04_after'):
        return 'dinner'
    if context=='20C': return 'library_vera'
    if context=='future': return 'futureA'
    if context=='h16': return 'approach'
    if context in ('17', '17B', '17_shared', '17_after', '17C', 'r17'):
        return 'private'
    if context == '14':
        return 'breakfast'
    if context in ('29', '29_public', '29_refuse', '29_vera', '29_nikita', '29_sofya', '29_tamara',
                   'E1', 'E2', 'E3', 'E4', 'E5', 'E6', 'E7', 'E8', 'P', 'P_book', 'P_cover'):
        return 'public'
    return None


def dining_featured_seat(name, emotion, camera):
    head_view = camera in DINING_HEAD_SHOTS.values()
    if head_view:
        assert name == 'Аркадий', (name,camera)
        seat = table_seat('A04',camera)
        height = .780
        top = seat.rim_y-SEATED_ROWS['A04']/1536*height
        return actor_layer(name,'A04',emotion,camera,seat.x,top,height,seat.rim_y,mirrored=True)
    seat = table_seat('V04',camera)
    # Keep the table edge on the same row of Vera's drawing when scaling it.
    height = .625
    top = seat.rim_y - .564*height
    return actor_layer(name,'V04',emotion,camera,seat.x,top,height,seat.rim_y,mirrored=emotion!='normal')


def group_portrait(asset, bg, party):
    speaker = asset['character']
    if speaker == 'Тамара':
        camera = 'BG90' if party == 'dinner' or bg in DINING_EVENING else 'BG89'
    elif speaker == 'Илья' and (party.startswith('public') or party=='approach'):
        camera = 'BG81'
    else:
        seating_bg=('BG70' if bg in DINING_EVENING else 'BG74') if bg in DINING_VIEWS or bg=='BG78' else bg
        camera = seated_camera(DINERS[speaker], seating_bg)
    members = [name for name in DINING_CAST[camera]
               if party not in ('public_after_vera','table_return') or name != 'Вера']
    assert speaker in members, (speaker, bg, party)
    layers = []; changes = []
    for name in members:
        emotion = asset['emotion'] if name == speaker else 'normal'
        bottom = None
        # Tamara serves by the buffet. Ilya addresses the final gathering standing.
        if name == 'Тамара':
            pose = beat_pose(asset, name, 'base', emotion)
            if pose != 'base':
                changes.append(pose)
            standing = resolve_asset(name, pose, emotion, 'full')
            key = lit_asset(standing, lighting_for(camera), camera)
            x, top, bottom = 0., .24, .766
            gain = .643/1536
            standard=ROOT/resolve_asset('Тамара','T04','normal','full')['source_file']
            _,feet=standing_bounds(standard)
            gain,top=tamara_at_floor(ROOT/standing['source_file'],gain,top+gain*feet)
        else:
            pose = DINERS[name]
            if name=='Никита' and speaker!=name:
                layers.append(actor_layer(name,'listen','normal',camera,-.113,.328,.756,.766))
                continue
            if name in ('Вера','Аркадий'):
                layers.append(dining_featured_seat(name,emotion,camera))
                continue
            seated = resolve_asset(name, pose, emotion, 'waist')
            if seated['pose'] != pose:
                seated = resolve_asset(name, pose, 'normal', 'waist')
            assert seated['pose'] == pose, name
            native_camera = seated_camera(pose, bg) or camera
            if pose=='I04' and asset.get('book_away'):
                seated=pocket_seated_asset(seated)
                changes.append('I04Pocket')
            key = lit_asset(seated, lighting_for(native_camera), native_camera)
            layers.append(seated_layer(key,native_camera,camera))
            continue
        layers.append({'character': name, 'path': ASSETS[key]['path'], 'x': x, 'top': top,
                       'gain': gain, 'bottom': bottom})
    if camera in ('BG89','BG90') and asset.get('speaking'):
        pair = {speaker,asset.get('addressee')}
        if pair == {'Софья','Никита'}:
            for layer in layers:
                if layer['character']=='Софья':
                    layer['mirrored']=True
                    changes.append('S04L')
    return register_table_portrait(asset,camera,beat_label(party,changes),layers)


def pocket_seated_asset(asset):
    stem=f"i04_{asset['emotion']}_pocket"
    full=DEV/'pose_prop_variants'/f'{stem}.png'
    waist=full.with_stem(stem+'_waist')
    key=asset['resource_key']+'_pocket'
    return ASSETS.setdefault(key,dict(asset,resource_key=key,
                           path=Path(asset['path']).with_stem(key).as_posix(),
                           source_file=str(waist.relative_to(ROOT)),
                           pocket_full=str(full.relative_to(ROOT)),
                           sha256=hashlib.sha256(waist.read_bytes()).hexdigest()))


def actor_layer(name, pose, emotion, camera, x, top, height, bottom=None, mirrored=False, floor_mark=None, book_away=False):
    """Scale a complete drawing once per floor or chair mark."""
    if name=='Аркадий' and camera=='BG60':
        pose_key='arkady_shirt_full'
        source=GALLERY_DEV/(pose_key+'.png')
        mirrored=True
    elif pose == 'listen':
        pose_key='nikita_listening'
        source=DEV/'december_art/nikita_listening.png'
    elif name == 'Тамара' and pose == 'T05_to_ilya':
        pose_key='t05_to_ilya'
        source=ROOT/'characters/tamara/t05_to_ilya.png'
    elif pose == 'A04' and camera in ('BG85','BG97'):
        pose_key='arkady_chair'
        source=DEV/'december_art/arkady_chair.png'
    elif pose == 'turn_left':
        pose_key = PEOPLE[name][0]+'_left'
        source = DEV/'december_art'/('vera_standing.png' if name=='Вера' else PEOPLE[name][0]+'.png')
    elif name == 'Вера' and pose == 'V04' and emotion == 'normal':
        source = DEV/'december_art/vera_seated_reposed.png'
        pose_key = 'v04_reposed'
    elif pose in SEATED_POSES:
        folder, row = SOURCE_BANK.get((name, pose, emotion), SOURCE_BANK[(name, pose, 'normal')])
        source = ROOT/'characters'/folder/'staging_v1'/row['full']
        pose_key = source.stem
    else:
        asset = resolve_asset(name, pose, emotion, 'full')
        source = ROOT/asset['source_file']
        pose_key = asset['resource_key']
    if name == 'Илья' and book_away and pose in ('I04','I05'):
        alternate=DEV/'pose_prop_variants'/f'{pose.lower()}_{emotion}_pocket.png'
        if not alternate.is_file():
            alternate=DEV/'pose_prop_variants'/f'{pose.lower()}_normal_pocket.png'
        source=alternate
        pose_key+='_'+'pocket'
    uncut_source=source
    cid = PEOPLE[name][0]
    key = f'{cid}_{pose_key}_uncropped'
    if key not in ASSETS:
        ASSETS[key] = dict(character=name, pose='layer', emotion=emotion, crop='full', resource_key=key,
                           source_file=str(source.relative_to(ROOT)), sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                           path=f'assets/characters/{cid}/{key}.png', resolution='staging_layer')
    reference={'BG93':'BG83','BG95':'BG01','BG96':'BG01','BG97':'BG68',
               'BG234':'BG58','BG235':'BG57'}.get(camera,camera)
    light=REVERSE_VIEWS[reference][1] if reference in REVERSE_VIEWS else lighting_for(reference)
    if camera in GALLERY_VIEWS and light=='evening':
        light='gallery_evening'
    if reference in REVERSE_VIEWS and mirrored and camera not in ('BG214','BG218','BG219','BG223'):
        # Apply the reflection before the directional lighting.
        lit=lit_asset(ASSETS[key],light,reference,reverse=True)
        mirrored=False
    else:
        lit = lit_asset(ASSETS[key], light, reference,
                    grounded=pose_key!='arkady_shirt' and (camera in GALLERY_VIEWS or camera in ('BG04','BG225','BG226','BG214','BG218','BG219','BG223','BG01','BG13','BG14','BG15','BG18','BG19','BG21','BG24','BG31','BG35','BG36',
                                        'BG43','BG47','BG57','BG58','BG60','BG66','BG68','BG85','BG87','BG93','BG95','BG96','BG97','BG233')
                                      or camera in STUDY_REVERSE_VIEWS))
    gain=height/1536
    if name=='Тамара' and camera not in GALLERY_VIEWS:
        standard=ROOT/resolve_asset(name,'T04','normal','full')['source_file']
        _,feet=standing_bounds(standard)
        gain,top=tamara_at_floor(uncut_source,gain,top+gain*feet,'I05' if camera=='BG01' else 'I01')
    if camera in STUDY_FORWARD_VIEWS | STUDY_REVERSE_VIEWS and pose not in SEATED_POSES and bottom is None:
        # A metre has the same projection for every person on this floor mark.
        # Calibrate with the normal pose so an emotion never changes the scale.
        reference_source=uncut_source
        if name!='Тамара' and pose not in ('turn_left','listen') and not pose_key.startswith('arkady_'):
            reference_source=ROOT/resolve_asset(name,'base','normal','full')['source_file']
        with Image.open(reference_source) as reference_image:
            silhouette=reference_image.getchannel('A').point(lambda alpha:255 if alpha>=128 else 0)
            _,head,_,feet=silhouette.getbbox()
        # Both sides of the conversation stand on the open rug.
        gain=.555*STANDING_HEIGHT[name]/(feet-head)
        top=.800-gain*feet
    calibrated_floor = camera in ('BG04','BG31','BG35','BG36','BG42','BG43','BG13','BG14','BG233')
    if (calibrated_floor or floor_mark is not None and camera in ('BG47','BG87')) and pose not in SEATED_POSES and bottom is None:
        # Same real height at the same floor depth, including Ilya's turned
        # pose. Transparent margins must not decide a person's body scale.
        reference_source=uncut_source
        if name!='Тамара' and pose not in ('turn_left','listen','T05_to_ilya'):
            reference_source=ROOT/resolve_asset(name,pose,'normal','full')['source_file']
        with Image.open(reference_source) as ref:
            _,head,_,feet=ref.getchannel('A').point(lambda alpha:255 if alpha>=128 else 0).getbbox()
        # Match the reverse view to the opposite actors' scale. The foreground
        # mark reads closer than the door, with the head between its lintel and the picture top.
        # BG13: the foreground people need to read at the scale of the
        # entrance door. Other cameras keep their existing floor marks.
        default_mark = ((.64, .86) if camera == 'BG13' else
                        (.61, .836) if camera=='BG233' else (.54, .83))
        stage_height, floor_y = floor_mark or default_mark
        projected_height=stage_height*STANDING_HEIGHT[name]
        gain=projected_height/(feet-head)
        top=floor_y-gain*feet
    if camera in ('BG225','BG226') and pose not in SEATED_POSES:
        # Project the visible figure onto the measured free-floor mark of
        # the user's hall model, rather than enlarging a waist portrait.
        view='furnitureWide' if camera=='BG225' else 'furnitureOblique'
        mark=HALL_PROJECTIONS[view]['actors'].get(name)
        if mark:
            reference_source=uncut_source if name=='Тамара' or pose in ('turn_left','listen') else ROOT/resolve_asset(name,pose,'normal','full')['source_file']
            with Image.open(reference_source) as ref:
                _,head,_,feet=ref.getchannel('A').point(lambda alpha:255 if alpha>=128 else 0).getbbox()
            gain=(mark['feet']['y']-mark['head']['y'])/(feet-head)
            top=mark['feet']['y']-gain*feet
            x=mark['stageHeightX']
    layer = dict(character=name,path=ASSETS[lit]['path'],x=x,top=top,gain=gain,bottom=bottom)
    if mirrored:
        layer['mirrored'] = True
    return layer


# Preset poses and facing directions from the approved drawings.
REST_POSE = {
    'Илья':'I01', 'Аркадий':'A01', 'Вера':'V01', 'Никита':'N01',
    'Софья':'S03', 'Тамара':'T04',
}
SPEAKING_GESTURE = {
    'Илья':'I03', 'Аркадий':'A02', 'Вера':'V02', 'Никита':'N03',
    'Софья':'S02', 'Тамара':'T05',
}
DIRECT_ADDRESS = re.compile(
    r'(?:^|[.!?]\s+|,\s+)(?P<name>Илья(?: Соколов)?|Ильюша|Аркадий(?: Сергеевич)?|Вера|Никита|Софья|Тамара)'
    r'(?=,|[!.?](?:\s|$))', re.I)
GESTURE_CUE = re.compile(
    r'(?:^|[.!?] )(?:посмотр|покаж|вот |возьми|давай|поэтому |подожд|смотрите|'
    r'объясните|пойдём|идём|пожалуйста, подойд|не тяните)', re.I)
WRITING_CUE = re.compile(r'^\s*(?:записываю|запишу|так и запишу|отмечаю|сверю записи|фиксирую)', re.I)
BOOK_AWAY = re.compile(
    r'(?:^|[.!?] )я (?:убираю|откладываю|закрываю|кладу|оставляю|складываю) '
    r'(?:свой )?блокнот|закрыв блокнот|блокнот пока останется в кармане|'
    r'^я завязываю тес[её]мку|^я уберу карандаш', re.I)
BOOK_OUT = re.compile(
    r'(?:^|[.!?] )я (?:беру|достаю|забираю|открываю|раскрываю) (?:свой )?блокнот|'
    r'забираю свой блокнот|записываю [^.]* в блокнот', re.I)


def addressee_for(name, speech, previous):
    addressed = DIRECT_ADDRESS.search(speech)
    if addressed:
        called = addressed['name'].split()[0].capitalize()
        return 'Илья' if called == 'Ильюша' else called
    return previous if previous != name else None


def next_dialogue_pose(name, speech, previous):
    if name == 'Илья' and WRITING_CUE.search(speech):
        return 'I02'
    rest = REST_POSE[name]
    if GESTURE_CUE.search(speech) or (speech.endswith('?') and len(speech.split()) > 7):
        gesture = SPEAKING_GESTURE[name]
        return rest if previous == gesture else gesture
    return rest


def book_state(text, current):
    if BOOK_AWAY.search(text):
        return True
    if BOOK_OUT.search(text):
        return False
    return current


def has_drawn_pose(name, pose, emotion):
    available=ASSETS.get(f'{pose.lower()}_{emotion}_full')
    return ((available and available['pose']==pose) or (name,pose,emotion) in SOURCE_BANK
            or base_png(PEOPLE[name][1],'full',emotion).stem.startswith(pose.lower()+'_'))


def beat_pose(asset, name, original, emotion, camera=None):
    if not asset.get('speaking') or original in SEATED_POSES or original == 'listen':
        return original
    if camera == 'BG60' and name == 'Аркадий':
        return original  # this scene requires the existing shirt drawing
    if name == 'Илья' and asset.get('book_away'):
        return 'I05'
    if original in ('I05','V05','N05'):
        return original  # a scripted step or turn
    speaking = name == asset['character']
    choice = asset.get('spoken_pose') if speaking else REST_POSE[name]
    if choice == 'S02' and camera in ('BG18','BG220','BG96'):
        choice = 'S05'  # her extended hand reaches Nikita in these views
    if name == 'Илья' and camera in GALLERY_VIEWS and camera != 'BG30':
        choice = 'I01'  # keep the notebook and pen on their original sides
    if choice and has_drawn_pose(name, choice, emotion):
        return choice
    if speaking and original == 'turn_left' and asset['pose'] not in SEATED_POSES:
        if has_drawn_pose(name,asset['pose'],emotion):
            return asset['pose']  # restore the authored expression in the reverse shot
    return original


def directed_emotion(asset, name, pose, emotion):
    if name == 'Илья' and pose == 'I05' and asset.get('book_away'):
        return 'normal'  # this is the only approved empty-handed standing drawing
    return asset.get('standing_expression',emotion) if name==asset['character'] and pose not in SEATED_POSES else emotion


def hall_entrance_side(asset, name, camera, marks):
    if not (camera=='BG95' and asset.get('addressee')=='Илья' and 'Илья' not in marks
            and name in ('Вера','Аркадий')):
        return None
    # Project the entry mark relative to the speaker using the hall camera.
    origin=HALL_PROJECTIONS['gallery']['actors'][name]['world']
    target=HALL_PROJECTIONS['entry']['actors']['Илья']['world']
    eye=HALL_MODEL['cameras']['gallery']['eye']
    aim=HALL_MODEL['cameras']['gallery']['target']
    dx,dz=target[0]-origin[0],target[2]-origin[2]
    fx,fz=aim[0]-eye[0],aim[2]-eye[2]
    return dz*fx-dx*fz


def face_partner(asset, name, pose, x_by_name, mirror, camera, offscreen_x=None):
    """Turn a standing drawing on its existing floor mark."""
    if not asset.get('speaking') or pose in SEATED_POSES or pose == 'listen':
        return mirror
    if name == 'Илья' and pose in ('I01','I02','I03'):
        return mirror  # do not swap notebook and pen between hands
    if name == 'Аркадий' and camera == 'BG60':
        return mirror
    speaker = asset['character']
    partner = asset.get('addressee')
    if speaker not in x_by_name:
        return mirror
    entrance=hall_entrance_side(asset,name,camera,x_by_name)
    if entrance is not None and abs(entrance)>.1:
        return (pose=='turn_left') != (entrance<0)
    if name == speaker:
        if partner not in x_by_name or partner == name:
            if asset.get('explicit_address') and partner != name:
                if offscreen_x is not None and abs(offscreen_x-x_by_name[name])>=.04:
                    return (pose in ('turn_left','T05_to_ilya')) != (offscreen_x<x_by_name[name])
                return mirror
            others = [other for other in x_by_name if other != name]
            partner = min(others,key=lambda other:abs(x_by_name[other]-x_by_name[name]),default=None)
    elif partner == name or partner not in x_by_name:
        partner = speaker
    else:
        return mirror  # a bystander keeps the neutral pose and orientation
    if partner is None:
        return mirror
    gap = x_by_name[partner]-x_by_name[name]
    if abs(gap)<.04:
        return mirror
    faces_left = pose in ('turn_left','T05_to_ilya')
    return faces_left != (gap < 0)


def beat_label(label, changes):
    return label + ('_beat_' + '_'.join(pose.lower() for pose in changes) if changes else '')


def gallery_group(asset,camera,marks,label,projection='common'):
    if camera in ('BG24','BG232'):
        # Establish the sightline with an empty threshold view, then show
        # conversation on open floor inside the gallery, clear of the jamb.
        camera='BG230' if camera=='BG232' else 'BG220'
        projection='entry_talk'
    view=GALLERY_VIEWS[camera]
    data=GALLERY_PROJECTIONS[projection if projection!='common' else view]
    positions=data['actors'];speaker=asset['character'];layers=[];changes=[]
    center=sum(positions[PEOPLE[name][0].replace('sofya','sofia')]['feet']['x'] for name,_,_ in marks)/len(marks)
    x_by_name={who:positions[PEOPLE[who][0].replace('sofya','sofia')]['feet']['x'] for who,_,_ in marks}
    offscreen_x=None
    partner=asset.get('addressee')
    if asset.get('explicit_address') and partner in PEOPLE and partner not in x_by_name:
        remote=positions.get(PEOPLE[partner][0].replace('sofya','sofia'))
        if remote and remote['depth']>0 and remote['feet']['x'] is not None:
            offscreen_x=remote['feet']['x']
    for name,pose,_ in marks:
        cid=PEOPLE[name][0].replace('sofya','sofia');mark=positions[cid]
        if projection=='threshold' and len(marks)==1:
            # A lone visitor uses the centre of the opening; the side mark
            # belongs to the listener in a two-person conversation.
            centre=positions['ilya']
            mark={**mark,'world':centre['world'],'feet':centre['feet'],
                  'head':{**centre['head'],'y':centre['feet']['y']-(centre['feet']['y']-centre['head']['y'])*mark['height']/centre['height']}}
        if pose in SEATED_POSES:pose='base'
        if name=='Илья' and pose in ('I02','I03'):
            pose='I01'
        emotion = asset['emotion'] if name == speaker else 'normal'
        directed = beat_pose(asset, name, pose, emotion, camera)
        old_mirror=name!='Илья' and mark['feet']['x']>center
        mirrored=face_partner(asset,name,directed,x_by_name,old_mirror,camera,offscreen_x)
        pocket=name=='Илья' and directed in ('I04','I05') and asset.get('book_away')
        expression=directed_emotion(asset,name,directed,emotion)
        if directed != pose or mirrored != old_mirror or pocket or expression != emotion:
            changes.append(directed+('L' if mirrored else 'R')+('Pocket' if pocket else '')+
                           (expression.capitalize() if expression != emotion else ''))
        layer=actor_layer(name,directed,expression,camera,0,0,1,
                          mirrored=mirrored,book_away=pocket)
        source_asset=next(row for row in ASSETS.values() if row['path']==layer['path'])
        reference=ROOT/(source_asset['source_file'] if name=='Тамара' else resolve_asset(name,'base','normal','full')['source_file'])
        with Image.open(reference) as im:
            _,head,_,feet=im.getchannel('A').point(lambda a:255 if a>=128 else 0).getbbox()
        with Image.open(ROOT/source_asset['source_file']) as im:
            actual_feet=im.getchannel('A').point(lambda a:255 if a>=128 else 0).getbbox()[3]
        gain=(mark['feet']['y']-mark['head']['y'])/(feet-head)
        layer.update(x=(mark['feet']['x']-.5)*data['aspect'],top=mark['feet']['y']-gain*feet,gain=gain,
                     native_source=str((GAME/layer['path']).relative_to(ROOT)),native_mirrored=layer.get('mirrored',False),referenceHead=head,referenceFeet=feet,sourceFeet=actual_feet,
                     world=mark['world'],metres=mark['height'])
        layers.append(layer)
    return register_table_portrait(asset,camera,beat_label(label,changes),layers,gallery_view=view,gallery_projection=projection,
                                   pov=(view=='threshold' and len(marks)==1 and speaker=='Илья'))


def room_group(asset, camera, marks, label):
    speaker = asset['character']
    if camera in ('BG31','BG42') and all(pose not in SEATED_POSES for _,pose,_ in marks):
        camera='BG35'
        marks=[(name,pose,((-.113 if name=='Илья' else .111) if len(marks)>1 else 0.,.23,.54)) for name,pose,_ in marks]
    # In the narrow two-shot the book stays in Ilya's own hands. The other
    # actor faces him with closed hands. Do not flip the book or the pen.
    quiet={'Никита':'N03','Тамара':'T04','Вера':'V03'}
    if label.startswith('pair_') or label in ('night_walk','tamara_walk','nikita_walk','hall'):
        marks=[(name,quiet[name],(*mark[:3],mark[3] if len(mark)>3 else None,True,*mark[5:]))
               if pose=='turn_left' and name in quiet
               else (name,pose,mark) for name,pose,mark in marks]
    if camera in ('BG01','BG13','BG14','BG96','BG228') and {name for name,_,_ in marks}=={'Илья','Никита'}:
        marks=[
            (name,pose,(mark[0],.173 if name=='Илья' else .193,
                        .68 if name=='Илья' else .66,None,len(mark)>4 and mark[4],
                        (.65,.86)))
            for name,pose,mark in marks
        ]
    # Decide the physical setup from everyone present, never from who speaks.
    cast={name for name,_,_ in marks}
    if camera=='BG13' and cast=={'Илья','Вера'}:
        marks=[(name,pose,((-.144 if name=='Илья' else .142),*mark[1:]))
               for name,pose,mark in marks]
    if camera in GALLERY_VIEWS:
        if label in ('gallery_evening','gallery_morning'):
            evening=label=='gallery_evening'
            if cast=={'Илья','Вера'}:camera='BG223' if evening else 'BG219'
            elif cast=={'Никита','Софья'}:camera='BG18' if evening else 'BG220'
            else:camera='BG16' if evening else 'BG21'
        elif label=='gallery_final':camera='BG219'
        elif cast=={'Илья','Никита'}:camera='BG18'
        elif cast=={'Илья','Софья'}:camera='BG30'
        projection='threshold' if camera=='BG24' else 'nikita_private' if cast=={'Илья','Никита'} else 'measure' if cast=={'Илья','Софья'} else 'common'
        return gallery_group(asset,camera,marks,label,projection)
    if len(marks)==1 or label=='hall':
        for name,pose,mark in marks:
            if name==speaker:
                reverse=reverse_portrait(asset,camera,pose,label,len(mark)>4 and mark[4])
                if reverse: return reverse
    if label.startswith('gallery_') and cast in ({'Илья','Вера'},{'Никита','Софья'}):
        evening=label=='gallery_evening'
        if 'Вера' in cast:
            camera='BG223' if evening else 'BG219'
            center,height,spacing=0.,.57,.091
        else:
            # The opposite end is the identifiable Bereg wall, not a newly
            # invented blank wall with paintings moved around its corner.
            camera='BG18' if evening else 'BG220'
            center,height,spacing=0.,.58,.105
        marks=[(person,pose,(center+side*spacing,.80-height*STANDING_HEIGHT[person],
                              height*STANDING_HEIGHT[person],None,side>0))
               for (person,pose,_),side in zip(marks,(-1,1))]
    if camera in ('BG219','BG223') and label in ('gallery_evening','gallery_morning') and cast=={'Илья','Вера'}:
        # The portrait is immediately beyond the right edge. Its owner
        # stays there while the window pair talks.
        marks.insert(0,('Аркадий','A01',(.292,.270,.50,None,True)))
    if camera=='BG24' and len(marks)==2:
        marks=marks[::-1]  # Vera stands one step farther into the gallery.
    layers=[]; changes=[]
    x_by_name={name:mark[0] for name,_,mark in marks}
    for name, pose, mark in marks:
        emotion = asset['emotion'] if name == speaker else 'normal'
        directed = beat_pose(asset, name, pose, emotion, camera)
        old_mirror = len(mark)>4 and mark[4]
        fallback_mirror = not old_mirror if pose == 'turn_left' and directed != pose else old_mirror
        mirrored=face_partner(asset,name,directed,x_by_name,fallback_mirror,camera)
        if pose == 'V04' and emotion != 'normal':
            mirrored=True   # the expressive original faces the opposite way to the seated neutral
        pocket=name=='Илья' and directed in ('I04','I05') and asset.get('book_away')
        expression=directed_emotion(asset,name,directed,emotion)
        if directed != pose or mirrored != old_mirror or pocket or expression != emotion:
            changes.append(directed+('L' if mirrored else 'R')+('Pocket' if pocket else '')+
                           (expression.capitalize() if expression != emotion else ''))
        mark=(*mark[:3],mark[3] if len(mark)>3 else None,mirrored,*mark[5:])
        layers.append(actor_layer(name,directed,expression,camera,*mark,book_away=pocket))
    return register_table_portrait(asset,camera,beat_label(label,changes),layers)


EXTRA_PAIRS = {
    **{(bg,scene):'Никита' for bg in ('BG01','BG15') for scene in ('03','03B','03_after')},
    **{('BG13',scene):'Софья' for scene in ('11','11A','11_after')},
    ('BG36','20B'):'Софья',
    **{('BG58',scene):'Тамара' for scene in ('r10A','r10B')},
}

def conversation_group(asset, bg, party):
    name = asset['character']
    if bg in GALLERY_VIEWS and party=='E5' and name=='Софья':
        return gallery_group(asset,'BG220',[(name,'S03',())],'gallery_solo')
    if party=='table_return' and bg=='BG75' and name in ('Илья','Софья'):
        seated=resolve_asset(name,DINERS[name],asset['emotion'],'waist')
        return group_portrait(seated,bg,party)
    if (bg=='BG76' or (bg=='BG78' and party=='s27_vera_plan')) and name in ('Илья','Вера'):
        return group_portrait(asset,bg,'private')
    if party=='library_return' and bg=='BG36':
        # Vera and Arkady share the window side. Ilya replies from across the room.
        if name=='Илья':
            return staged_portrait(asset,'BG233')
        return room_group(asset,bg,[
            ('Аркадий','A01',(.024,0,.50,None,False,(.48,.802))),
            ('Вера','V03',(.188,0,.47,None,True,(.48,.800)))],'return_with_host')
    if bg=='BG04' and name in ('Илья','Вера'):
        return room_group(asset,bg,[
            ('Илья','I01',(-.126,0,.61,None,False,(.61,.87))),
            ('Вера','V03',(.122,0,.61,None,True,(.61,.87)))],'night_vera')
    if bg=='BG30' and name in ('Вера','Илья'):
        return room_group(asset,'BG30',[('Илья','I02',()),('Вера','V03',())],'gallery_final')
    if party in ('gallery_evening','gallery_morning') and bg in ('BG15','BG16','BG19','BG21'):
        # Keep the household in three clusters around the portrait. The same
        # marks persist through the cut to the empty hooks and back.
        clusters = [
            (-.080,'Илья','Вера'),
            (.080,'Никита','Софья'),
            (0.,'Тамара' if party=='gallery_morning' else None,'Аркадий'),
        ]
        for center,left,right in clusters:
            if name not in (left,right): continue
            marks=[]
            for who,sign in ((left,-1),(right,1)):
                if not who: continue
                pose={'Илья':'I02','Вера':'V03','Софья':'S03','Никита':'N03','Тамара':'T04','Аркадий':'A01'}[who]
                size=.44*STANDING_HEIGHT[who]
                marks.append((who,pose,(center+sign*(.069 if left else .034),.785-size,size,None,sign>0)))
            return room_group(asset,bg,marks,party)
    guest=FLOOR_CAST.get((party,bg))
    # Tamara's library conversation uses the clear-floor view requested by
    # the user, instead of the armchair foreground and its silhouette mask.
    if bg=='BG31' and guest=='Тамара' and name in ('Илья','Тамара'):
        return room_group(asset,'BG35',[
            ('Илья','I02',(-.113,.198,.626)),
            ('Тамара','T05_to_ilya',(.111,.219,.600,None,True))],'pair_tamara_clear')
    if party=='library_vera' and bg in ('BG31','BG36'): guest='Вера'
    if party=='public' and bg=='BG19': guest='Софья'
    if bg=='BG43' and guest=='Никита' and name in ('Илья','Никита'):
        # Reverse view from the bookcase: Nikita stays by the door, Ilya
        # gestures from the desk. Use the empty handed pose for the reverse.
        return room_group(asset,bg,[
            ('Никита','N03',(-.120,.247,.537)),
            ('Илья','I05',(.105,.152,.675,None,True))],'replay_door')
    if bg=='BG24' and party=='11_after': bg,guest='BG19','Софья'
    if bg=='BG24' and party=='private': guest='Вера'
    if bg=='BG24' and party=='threshold_tamara': guest='Тамара'
    if not guest:
        guest = EXTRA_PAIRS.get((bg,party))
    if guest and name in ('Илья',guest):
        left_pose=asset['pose'] if name=='Илья' and asset['pose'] not in SEATED_POSES else 'I03'
        if left_pose=='I03':
            left_pose='I01'
        other_pose='turn_left'
        if bg in STUDY_FORWARD_VIEWS:
            is_ilya = name == 'Илья'
            camera = ('BG235' if bg == 'BG57' else 'BG234') if is_ilya else bg
            pose = 'I02' if is_ilya else other_pose
            directed = beat_pose(asset, name, pose, asset['emotion'])
            layer = actor_layer(name, directed, directed_emotion(asset,name,directed,asset['emotion']),
                                camera, -.056 if is_ilya else .056,0,.54,mirrored=not is_ilya and directed != pose,
                                book_away=asset.get('book_away',False))
            return register_table_portrait(asset,camera,beat_label('study_conversation',
                                           [directed] if directed != pose else []),[layer])
        if bg=='BG24':
            left_pose = 'I01'
            # Both stand inside the opening; the far actor must not land on
            # the near jamb of the oblique doorway.
            marks=[('Илья',left_pose,(-.080,.389,.398)),(guest,other_pose,(.006,.418,.350))]
        elif bg=='BG36':
            marks=[('Илья',left_pose,(-.061,.234,.583)),(guest,other_pose,(.121,.253,.560))]
        elif bg in ('BG31','BG42'):
            marks=[('Илья',left_pose,(-.095,.205,.600)),(guest,other_pose,(.108,.228,.575))]
        elif (bg,guest) in (('BG47','Тамара'),('BG87','Никита')):
            # Move the pair onto the open floor between the bed and the desk.
            marks=[('Илья',left_pose,(-.145,.255,.650,None,False,(.65,.905))),
                   (guest,other_pose,(.146,.281,.620,None,False,(.65,.905)))]
        elif bg in ('BG47','BG87'):
            marks=[('Илья',left_pose,(-.105,.255,.81)),(guest,other_pose,(HALL_X.get(guest,.105),.281,.76))]
        else:
            marks=[('Илья',left_pose,(-.113,.198,.626)),(guest,other_pose,(HALL_X[guest] if bg=='BG13' else .111,.219,.600))]
        return room_group(asset,bg,marks,'pair_'+PEOPLE[guest][0]+'_'+left_pose.lower())
    if party in ('night_walk','tamara_walk','nikita_walk') and bg=='BG13':
        guest = 'Тамара' if party=='tamara_walk' else 'Никита'
        if name in ('Илья',guest):
            marks=[('Илья','I02',(-.113,.198,.626)),(guest,'turn_left',(HALL_X[guest],.219,.600))]
            return room_group(asset,bg,marks,party)
    if party == 'hall' and bg == 'BG01':
        pairs = (
            (('Вера','V01'),('Аркадий','turn_left')),
            (('Илья','I01'),('Тамара','turn_left')),
            (('Никита','N03'),('Софья','turn_left')),
        )
        pair = next(pair for pair in pairs if any(person == name for person,_ in pair))
        camera = {'Вера':'BG95','Илья':'BG01','Никита':'BG96'}[pair[0][0]]
        if camera=='BG96':
            # Looking past Tamara at the landing. The entrance stays to camera left.
            marks=[('Никита','N03',(-.015,.200,.575,False)),
                   ('Софья','S03',(.171,.216,.558,True)),
                   ('Тамара','T04',(-.217,.177,.66,False))]
            return room_group(asset,'BG96',[
                (person,pose,(x,top,h,None,mirror)) for person,pose,(x,top,h,mirror) in marks
            ],'landing')
        return room_group(asset,camera,[(person,pose,(x,.215,.61)) for (person,pose),x in zip(pair,(-.107,.108))],'hall')
    if party == 'private' and bg == 'BG31':
        return room_group(asset,'BG93',[('Илья','I04',(-.094,.399,.445)),
                                        ('Вера','V04',(.120,.431,.398))],'library')
    if bg=='BG68' and party and party.startswith('guest_'):
        other=party.removeprefix('guest_')
        marks = {
            'Вера': (.149,.297,.384),
            'Никита': (.132,.282,.400),
            'Софья': (.121,.299,.397),
            'Тамара': (.122,.200,.485),
        }
        guest_pose = {'Никита':'listen','Тамара':'T04'}.get(other,DINERS.get(other,'T01'))
        if other in ('Софья','Никита','Тамара'):
            marks[other]=(*marks[other],None,True)
        return room_group(asset,'BG68',[('Илья','I04',(-.117,.263,.419)),
                                        (other,guest_pose,marks[other])],
                          'guest_'+PEOPLE[other][0])
    if bg == 'BG68' and party in ('office','public') and name in ('Илья','Аркадий'):
        return room_group(asset,'BG97',[('Илья','I04',(-.117,.263,.419)),
                                        ('Аркадий','A04',(.106,.286,.413))],'office')
    if bg == 'BG24':
        pose = 'I03' if name == 'Илья' else asset['pose']
        if pose in SEATED_POSES:
            pose = 'base'
        return room_group(asset,'BG24',[(name,pose,(THRESHOLD_X[name],.347,.467,None,name!='Илья'))],'threshold_'+pose.lower())
    if bg in ('BG74','BG79') and party in ('s27_vera_plan','s27A','s27B') and name in ('Вера','Илья','Аркадий'):
        return group_portrait(asset,'BG74','breakfast')
    if bg in PARTY_BACKGROUNDS.get(party, ()):
        return group_portrait(asset,bg,party)
    if bg in GALLERY_VIEWS:
        evening=bg in ('BG15','BG16','BG18','BG223')
        camera=bg if bg=='BG24' else ('BG16' if evening else 'BG21') if name in ('Аркадий','Тамара') else ('BG223' if evening else 'BG219') if name in ('Илья','Вера') else ('BG18' if evening else 'BG220')
        return gallery_group(asset,camera,[(name,asset['pose'],())],'gallery_solo','threshold' if bg=='BG24' else 'common')
    return staged_portrait(asset,bg)


def seated_layer(key, native_camera, camera):
    asset = ASSETS[key]
    seat = table_seat(asset['pose'], native_camera)
    crop = asset['seating']
    proportion = DINING_SPRITE_SCALE.get(asset['character'], 1.) if native_camera in DINING_VIEWS else 1.
    gain = .765*seat.zoom*proportion/1536
    x = seat.x + DINING_FOCUS.get(native_camera, .5) - DINING_FOCUS.get(camera, .5)
    top = seat.rim_y-gain*(crop['row']-crop['top'])
    settle = asset['pose'] in ('N04','S04') and native_camera in ('BG89','BG90')
    if settle: top += .014
    if asset['pose']=='N04' and camera in ('BG89','BG90'):
        x=-.113
    return {'character': asset['character'], 'path': asset['path'], 'x': x,
            'top': top, 'gain': gain, 'bottom': seat.rim_y if settle else None}


def register_table_portrait(asset, camera, party, layers, **metadata):
    speaker = asset['character']
    cid = PEOPLE[speaker][0]
    folder = Path(asset['path']).parent
    key = f'{cid}_{camera.lower()}_{party}_{asset["emotion"]}'
    path = (folder/(key+'.png')).as_posix()
    entry = {'key': key, 'destination': path, 'speaker': speaker, 'camera': camera, 'layers': layers, **metadata}
    assert GROUP_ASSETS.setdefault(key, entry) == entry, key
    return camera, key, GROUP_POSITION


@lru_cache(maxsize=None)
def glass_foreground(filename):
    path = DEV/'foreground'/filename
    with Image.open(path) as image:
        return image.convert('RGBA'), hashlib.sha256(path.read_bytes()).hexdigest()


# Traces of the furniture in the existing backgrounds. Pixel coordinates use
# the indicated reference width and height, before camera focus is applied.
FURNITURE_OCCLUSION = {
    # BG31: the armchair is in front of the people by the bookcase. Its
    # complete silhouette must occlude them, including the cushion and legs.
    'BG31': (992,1586,(
        ((208,1000),(213,970),(230,948),(260,936),(304,928),(356,925),
         (406,930),(443,947),(466,972),(475,1008),(478,1068),
         (520,1078),(566,1094),(601,1116),(617,1134),(620,1165),
         (629,1200),(631,1297),(623,1322),(624,1440),(615,1458),
         (600,1459),(598,1331),(376,1352),(374,1495),(367,1509),
         (354,1508),(348,1489),(347,1350),(266,1320),(255,1300),
         (235,1264),(225,1220),(220,1160),(211,1104)),
    )),
    **{camera: (992,1586,()) for camera in ('BG57','BG58','BG60','BG66')},
    'BG36': (992,1586,()),
    'BG91': (1254, 1254, (
        ((0,1056),(1254,1056),(1254,1254),(0,1254)),
    )),
    'BG92': (1254, 1254, (
        ((0,1056),(1254,1056),(1254,1254),(0,1254)),
    )),
    'BG93': (992, 1586, (
        # The near arms include the entire upholstered sides down to the
        # wooden frame. Stop along the cushion seam, before the free legs.
        ((171,970),(175,963),(186,959),(206,963),(229,975),(247,984),
         (259,995),(266,1014),(270,1044),(274,1065),(275,1085),
         (275,1107),(274,1127),(272,1142),(254,1144),
         (234,1132),(215,1119),(193,1105),(187,1079),(183,1050),
         (180,1021),(175,995),(170,982)),
        ((855,968),(850,962),(838,960),(824,963),(804,971),(783,981),
         (765,990),(753,1003),(747,1024),(743,1046),(740,1067),
         (739,1089),(740,1115),(744,1139),(756,1144),
         (772,1141),(795,1128),(819,1114),(835,1103),(840,1071),
         (843,1043),(849,1010),(856,989),(857,977)),
    )),
}


@lru_cache(maxsize=None)
def furniture_mask(camera):
    width, height, polygons = FURNITURE_OCCLUSION[camera]
    scale = GROUP_HEIGHT * 3 / height
    offset = .5 - (width / height) * DINING_FOCUS.get(camera, .5)
    matte = Image.new('L', (GROUP_HEIGHT * 3, GROUP_HEIGHT * 3))
    draw = ImageDraw.Draw(matte)
    for polygon in polygons:
        draw.polygon([(round(x*scale + offset*matte.width), round(y*scale))
                      for x,y in polygon], fill=255)
    return ImageChops.invert(matte.resize((GROUP_HEIGHT, GROUP_HEIGHT),Image.Resampling.LANCZOS))


def render_native_gallery():
    dependencies=[GALLERY_DEV/'gallery_atlas_scene.html',GALLERY_DEV/'render_characters.cjs',
                  GALLERY_DEV/'geometry/projections.json',GALLERY_DEV/'gallery_hook_sightline.png',GALLERY_DEV/'geometry/foliage.png']
    dependencies+=sorted((GALLERY_DEV/'atlas').glob('*.png'))+sorted((GALLERY_DEV/'geometry/reference').glob('*.png'))
    scene_hash=hashlib.sha256(b''.join(p.name.encode()+hashlib.sha256(p.read_bytes()).digest() for p in dependencies)).hexdigest()
    jobs=[]
    for group in GROUP_ASSETS.values():
        if 'gallery_view' not in group:continue
        layers=[]
        for layer in group['layers']:
            source=Path(layer['native_source'])
            shadow_anchors=[]
            if layer['character']=='Илья' and group['camera'] in ('BG219','BG223'):
                with Image.open(ROOT/source) as portrait:
                    alpha=opaque_shape(portrait)
                    for profile in shoe_profiles(alpha,layer['sourceFeet']):
                        if profile:
                            left,right=profile[0][0],profile[-1][0]
                            shadow_anchors.append(((left+right)/2,max(y for _,y in profile)))
            layers.append(dict(character=layer['character'],source=source.as_posix(),sourceSha256=hashlib.sha256((ROOT/source).read_bytes()).hexdigest(),
                               world=layer['world'],metres=layer['metres'],referenceHead=layer['referenceHead'],
                               referenceFeet=layer['referenceFeet'],sourceFeet=layer['sourceFeet'],mirrored=layer['native_mirrored'],
                               shadowAnchors=shadow_anchors))
        jobs.append(dict(destination=group['destination'],size=GROUP_HEIGHT,view=group['gallery_view'],
                         morning=group['camera'] not in ('BG15','BG16','BG18','BG223'),tableMoved=group.get('gallery_table_moved',group['camera']=='BG230'),layers=layers))
    job_file=GALLERY_DEV/'atlas_render/character_jobs.json'
    job_file.write_text(json.dumps(dict(sceneHash=scene_hash,jobs=jobs),ensure_ascii=False,indent=2),'utf8')
    completed=subprocess.run(['node',str(GALLERY_DEV/'render_characters.cjs'),str(job_file)],cwd=ROOT,capture_output=True,text=True,encoding='utf8')
    assert completed.returncode==0,(completed.stdout,completed.stderr)
    print(completed.stdout.strip())
    return scene_hash


def is_hall_closeup(group):
    return bool(group and len(group['layers']) == 1
                and HALL_CLOSEUP_SPEAKERS.get(group['camera']) == group['speaker'])


def write_group_portraits(previous, copies, copied, header):
    gallery_scene_hash=render_native_gallery()
    hashes = {item['destination']: item['sha256'] for item in copies}
    for key, group in sorted(GROUP_ASSETS.items()):
        path = GAME/group['destination']
        layer_hashes = [hashes[layer['path']] for layer in group['layers']]
        # Render the close-up directly from the lit source at display resolution.
        canvas_height = HALL_CLOSEUP_HEIGHT if is_hall_closeup(group) else GROUP_HEIGHT
        entry = dict(group, layer_hashes=layer_hashes, canvas_height=canvas_height)
        camera = group['camera']
        if 'gallery_view' in group:
            entry['native_gallery_scene_sha256']=gallery_scene_hash
            entry['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
            copies.append(entry);copied.add(group['destination'])
            name=group['speaker'];cid,_,color=PEOPLE[name]
            header.append(f'{cid} emotion={key} file={group["destination"]} name="{name}" color={color}')
            continue
        if camera in ('BG68','BG97'):
            support=DEV/'study_model_2026_12_16/chairs_both.png'
            support_mode='left' if camera=='BG97' or '_guest_tamara_' in key else 'both'
            entry['study_seat_support']={'source':str(support.relative_to(ROOT)),
                'sha256':hashlib.sha256(support.read_bytes()).hexdigest(),'mode':support_mode}
        if camera in FURNITURE_OCCLUSION:
            mask = furniture_mask(camera)
            entry['furniture_mask_sha256'] = hashlib.sha256(mask.tobytes()).hexdigest()
        if camera in GLASS_FOREGROUNDS:
            filename, (x, y) = GLASS_FOREGROUNDS[camera]
            glass, glass_hash = glass_foreground(filename)
            x += round((.5 - DINING_FOCUS.get(camera, .5))*GROUP_HEIGHT)
            glass_box = (x, y, x + glass.width, y + glass.height)
            entry['foreground_glass'] = {'sha256': glass_hash, 'box': list(glass_box)}
        if any(layer.get('behind_window_chair') for layer in group['layers']):
            chair_path=DEV/'foreground/BG81-chair-mask.png'
            entry['chair_mask_sha256']=hashlib.sha256(chair_path.read_bytes()).hexdigest()
        cached = previous.get(group['destination'], {})
        if (any(cached.get(name) != value for name,value in entry.items())
                or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != cached.get('sha256')):
            canvas = Image.new('RGBA', (canvas_height, canvas_height))
            if camera in ('BG68','BG97'):
                with Image.open(support) as seats:
                    seats=seats.convert('RGBA')
                    if support_mode=='left':seats=seats.crop((0,0,500,seats.height))
                    gain=GROUP_HEIGHT/1586
                    seats=seats.resize((round(seats.width*gain),round(seats.height*gain)),Image.Resampling.LANCZOS)
                    canvas.alpha_composite(seats,(round((.5-.5*992/1586)*GROUP_HEIGHT),0))
            for layer in group['layers']:
                with Image.open(GAME/layer['path']) as image:
                    gain = layer['gain'] * canvas_height
                    width, height = (round(dimension*gain) for dimension in image.size)
                    portrait = image.convert('RGBA').resize((width,height),Image.Resampling.LANCZOS)
                if layer.get('mirrored'):
                    portrait = portrait.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if layer['bottom'] is not None:
                    edge = round((layer['bottom']-layer['top'])*canvas_height)
                    portrait = portrait.crop((0,0,width,min(height,edge)))
                left = round((.5+layer['x'])*canvas_height-width/2)
                canvas.alpha_composite(portrait,(left,round(layer['top']*canvas_height)))
                if layer.get('behind_window_chair'):
                    # Let the original wooden rails show through this figure.
                    x = 176 + round((.5-DINING_FOCUS[camera])*GROUP_HEIGHT)
                    with Image.open(chair_path) as mask:
                        canvas.paste((0,0,0,0),(x,770,x+mask.width,770+mask.height),mask)
            if 'furniture_mask_sha256' in entry:
                canvas.putalpha(ImageChops.multiply(canvas.getchannel('A'), mask))
            if 'foreground_glass' in entry:
                # The backdrop already contains both glasses. Bring back their
                # reflections over the figures without changing any sprite alpha.
                figures = canvas.crop(glass_box)
                through_glass = Image.composite(glass.convert('RGB'), figures.convert('RGB'), glass.getchannel('A'))
                through_glass.putalpha(figures.getchannel('A'))
                canvas.paste(through_glass, (x, y))
            path.parent.mkdir(parents=True,exist_ok=True)
            temporary = path.with_suffix('.tmp')
            canvas.save(temporary,format='PNG')
            temporary.replace(path)
        entry['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        copies.append(entry)
        copied.add(group['destination'])
        name = group['speaker']
        cid,_,color = PEOPLE[name]
        header.append(f'{cid} emotion={key} file={group["destination"]} name="{name}" color={color}')


DYNAMIC_SHOTS=[]

# Speaker coverage uses the engine's native media focus and scale. The
# coordinates for two-shots are in stage heights, including the table masks.
THRESHOLD_X={'Илья':-.045,'Вера':.049,'Софья':.043,'Аркадий':.015,'Тамара':.028,'Никита':.056}
HALL_X={'Вера':.099,'Никита':.111,'Тамара':.119,'Софья':.104}
WALK_X={'Илья':-.056,'Вера':.063,'Никита':.018}
SOLO_MARKS = {
    'Илья': (.275,-.048), 'Аркадий': (.744,.046), 'Вера': (.582,.035),
    'Никита': (.462,.025), 'Софья': (.651,.054), 'Тамара': (.388,.018),
}

@lru_cache(None)
def camera_aspect(camera):
    with Image.open(GAME/BG[camera]['path']) as image:
        return image.width/image.height

def speaker_view(asset, result):
    camera,key,position=result
    name=asset['character']
    group=GROUP_ASSETS.get(key)
    start=DINING_FOCUS.get(camera,.5)
    aspect=camera_aspect(camera)
    shared=group and len(group['layers'])>1
    if group:
        layer=next(row for row in group['layers'] if row['character']==name)
        x=layer['x']
        if shared:
            zoom=max(1.045,.625/aspect)
            origin,shift=.53,0.
        elif 'gallery_view' in group:
            if camera in ('BG219','BG223'):
                zoom={'Илья':1.00,'Вера':1.025}.get(name,1.00);origin=.58
            elif camera in ('BG16','BG21'):
                zoom=1.00 if name=='Аркадий' else 1.025;origin=.54
            elif camera=='BG24':
                zoom={'Илья':1.00,'Вера':1.02,'Тамара':1.025,'Аркадий':1.03}.get(name,1.035);origin=.53
            else:
                zoom={'Илья':1.00,'Никита':1.005,'Софья':1.025,'Аркадий':1.03,'Вера':1.025,'Тамара':1.015}.get(name,1.035);origin=.55
            shift=x*.12
        elif camera in STUDY_FORWARD_VIEWS | STUDY_REVERSE_VIEWS | {'BG68','BG97'}:
            zoom,origin,shift=1.08,.57,0.
        elif (camera in REVERSE_VIEWS or '_reverse_' in key) and camera not in DINING_VIEWS:
            zoom,shift=reverse_pan(camera,name)
            origin=.225 if camera in ('BG221','BG224') else .44
        elif '_gallery_' in key:
            zoom,origin=1.68,.54
            shift=x*.155
        elif camera in DINING_VIEWS:
            zoom,origin= (1.07,.59) if name!='Тамара' else (1.12,.38)
            shift=x*.25
        elif camera=='BG24':
            zoom={'Илья':1.56,'Вера':1.58,'Тамара':1.60,'Аркадий':1.62}.get(name,1.64)
            origin,shift=.54,x*.65
        elif camera=='BG13':
            zoom,origin,shift={'Илья':1.16,'Вера':1.21,'Никита':1.18,'Софья':1.24,'Тамара':1.14,'Аркадий':1.12}[name],.53,x*.30
        elif camera in ('BG35','BG36','BG43','BG233'):
            # Stand on the clear floor of the library, with both shoes and
            # their contact shadows above the caption. A large speaker zoom
            # was turning these shared views back into cropped portraits.
            zoom,origin,shift=1.045,.56,x*.13
        elif camera in ('BG31','BG47','BG87','BG42'):
            zoom,origin,shift={'Илья':1.16,'Вера':1.19,'Тамара':1.21,'Аркадий':1.18,'Никита':1.2,'Софья':1.17}[name],.42,x*.24
        else:
            zoom,origin,shift=1.17,.49,x*.23
        # The widest stage is 10:16. Keep the same pan on narrow screens.
        margin=.3125/zoom/aspect
        assert margin<=.5, (camera,margin)
        focus=max(margin,min(1-margin,start+shift/aspect))
        dx=(focus-start)*aspect
        position=f'pos=center focusx={.5+dx:.7f} focusy={(.5+(origin-.5)*(zoom-1))/.85:.7f} scale={zoom/.85:.7f}'
    else:
        source=ASSETS[key]
        if source.get('seating'):
            return result
        focus=SOLO_MARKS[name][0]
        if source['grounded']:
            zoom,origin=1.16,.49
            focus=.5+WALK_X.get(name,0)*.35
        elif camera in ('BG57','BG58','BG60','BG66','BG31','BG47','BG87','BG42','BG49'):
            # Frame the wall above the near desk and chair backs.
            zoom,origin=1.94,.085
        elif camera in ('BG70','BG74','BG75','BG78','BG79','BG80'):
            zoom,origin=1.95,.055
        else:
            zoom,origin=1.85,.30
        margin=.3125/zoom/aspect
        assert margin<=.5, (camera,margin)
        focus=max(margin,min(1-margin,focus))
    if shared:
        tag=camera+'_shared'
    else:
        tag=camera+'_'+PEOPLE[name][0]+('_group' if group else '_walk' if source['grounded'] else '_single')
        if group: tag+=str(round(1000*(x+.5)))
        if group and camera in STUDY_FORWARD_VIEWS:
            tag+='_'+hashlib.sha256(f'{zoom}:{origin}:{focus}'.encode()).hexdigest()[:8]
    shot=dict(BG[camera],id=tag,base=camera,zoom=zoom,focus=round(focus,7),origin=origin)
    if not shared:
        shot['speaker']=name
    if is_hall_closeup(group):
        focus,origin,zoom,actor_zoom,actor_x,head_y = (
            (.335,.30,1.67,3.2,.53,.142) if camera=='BG225'
            else (.64,.316,1.64,3.02,.565,.152)
        )
        layer=group['layers'][0]
        source_asset=next(item for item in ASSETS.values() if item['path']==layer['path'])
        with Image.open(ROOT/source_asset['source_file']) as portrait:
            left,top,right,_=portrait.getchannel('A').point(lambda a: 255 if a>170 else 0).getbbox()
            head=layer['top']+top*layer['gain']
            head_x=.5+layer['x']+((left+right-portrait.width)/2)*layer['gain']
        focus_x=head_x-(actor_x-.5)*.625/actor_zoom
        focus_y=(1+actor_zoom*(head-.5)-head_y)/.85
        position=f'pos=center focusx={focus_x:.7f} focusy={focus_y:.7f} scale={actor_zoom/.85:.7f}'
        tag=camera+'_'+PEOPLE[name][0]+'_waist'
        shot.update(id=tag,zoom=zoom,origin=origin,focus=focus,hall_closeup=True)
    assert BG.setdefault(tag,shot)==shot,tag
    return tag,key,position

def gallery_table_variant(camera,key):
    target={'BG220':'BG230','BG24':'BG232'}.get(BG[camera].get('base'))
    if not target or key not in GROUP_ASSETS:return None
    variant=camera+'_table_moved'
    shot=dict(BG[camera],id=variant,path=BG[target]['path'])
    assert BG.setdefault(variant,shot)==shot,variant
    original=GROUP_ASSETS[key];newkey=key+'_table_moved'
    group=dict(original,key=newkey,destination=str(Path(original['destination']).with_stem(Path(original['destination']).stem+'_table_moved')).replace('\\','/'),gallery_table_moved=True)
    assert GROUP_ASSETS.setdefault(newkey,group)==group,newkey
    return variant,newkey


def staged_show(cid, asset, known_bg=None, party=None, possible=None):
    if not known_bg and possible is None:
        DYNAMIC_SHOTS.append((cid,asset,party))
        return [f'@shot {len(DYNAMIC_SHOTS)-1}']
    def portrait(bg):
        return speaker_view(asset,conversation_group(asset,bg,party))
    if known_bg:
        camera,key,position=portrait(known_bg)
        group=GROUP_ASSETS.get(key)
        if known_bg=='BG24' and cid=='ilya' and group and len(group['layers'])==1:
            return ['hide all',*sets('background_slot="BG24"'), 'if written',*sets('background_slot="BG232"'),'bg BG232','else','bg BG24','end']
        variant=gallery_table_variant(camera,key)
        if variant:
            moved,moved_key=variant
            def activate(view,image):
                return ['if background_slot != '+quote(view),*sets('background_slot='+quote(view)),'bg '+view,'end',f'show {cid} {image} {position}']
            return ['if written',*activate(moved,moved_key),'else',*activate(camera,key),'end']
        return ['if background_slot != '+quote(camera),*sets('background_slot='+quote(camera)),
                'bg '+camera,'end',f'show {cid} {key} {position}']
    views={bg:portrait(bg) for bg in sorted(possible)}
    variants={camera:variant for camera,key,_ in views.values() if (variant:=gallery_table_variant(camera,key))}
    out=sets('portrait_camera=conversation_slot')
    cameras={}
    for bg,(camera,_,_) in views.items():
        if camera!=bg:cameras.setdefault(camera,[]).append(bg)
    for camera,backgrounds in cameras.items():
        out+=['if '+' || '.join('conversation_slot == '+quote(bg) for bg in backgrounds),
              *sets('portrait_camera='+quote(camera)),'end']
    if variants:
        out+=['if written']
        for camera,(moved,_) in variants.items():out+=['if portrait_camera == '+quote(camera),*sets('portrait_camera='+quote(moved)),'end']
        out+=['end']
    out+=['if background_slot != portrait_camera',*sets('background_slot=portrait_camera')]
    for i,camera in enumerate(dict.fromkeys([view[0] for view in views.values()]+[v[0] for v in variants.values()])):
        out+=[('if ' if i==0 else 'elif ')+'portrait_camera == '+quote(camera),'bg '+camera]
    out+=['end','end']
    groups={}
    # A solo and a group portrait can share the same camera.
    by_slot=True
    for bg,(camera,key,position) in views.items():
        group=groups.setdefault((key,position),[])
        shot=bg if by_slot else camera
        if shot not in group:
            group.append(shot)
    variable='conversation_slot' if by_slot else 'portrait_camera'
    for i,((key,position),backgrounds) in enumerate(groups.items()):
        condition=' || '.join(variable+' == '+quote(bg) for bg in backgrounds)
        out+=['if '+condition if i==0 else 'elif '+condition]
        if GROUP_ASSETS.get(key,{}).get('pov'):
            out.append('hide all')
            continue
        moved_key=key+'_table_moved'
        if moved_key in GROUP_ASSETS:
            out+=['if written',f'show {cid} {moved_key} {position}','else',f'show {cid} {key} {position}','end']
        else:out+=[f'show {cid} {key} {position}']
    return out+['end']

def inherited_values(body, assignments, first):
    """Propagate possible room IDs across choices, jumps and conditional blocks."""
    from collections import deque
    scenes={line[6:]:i for i,line in enumerate(body) if line.startswith('scene ')}
    edges=[set() for _ in body]
    blocks=[]
    for i,line in enumerate(body):
        if i+1<len(body) and not body[i+1].startswith('scene '):
            edges[i].add(i+1)
        if line.startswith('goto '):
            edges[i]={scenes[line[5:]]}
        elif line.startswith(('if ','choice ')) and ' -> ' in line:
            edges[i].add(scenes[line.rsplit(' -> ',1)[1]])
        elif line.startswith(('if ','menu ')):
            blocks.append([i])
        elif line.startswith(('elif ','else')):
            edges[blocks[-1][0]].add(i+1)
            blocks[-1].append(i)
        elif line=='end':
            for branch in blocks.pop():
                edges[branch].add(i+1)
    assert not blocks
    reached=[set() for _ in body]
    start=scenes['s01']
    reached[start].add(first)
    pending=deque([start])
    while pending:
        i=pending.popleft()
        rooms={assignments[body[i]]} if body[i] in assignments else reached[i]
        for j in edges[i]:
            if j<len(body) and not rooms.issubset(reached[j]):
                reached[j].update(rooms)
                pending.append(j)
    return reached

def resolve_inherited_rooms(body):
    changes={line:match[1] for line in body
             if (match:=re.fullmatch(r'set conversation_slot = "(BG[0-9]+)"',line))}
    reached=inherited_values(body,changes,'BG01')
    result=[]
    for i,line in enumerate(body):
        if line.startswith('@shot '):
            cid,asset,party=DYNAMIC_SHOTS[int(line.split()[1])]
            rooms=reached[i] or set(original_view_ids())
            known=next(iter(rooms)) if len(rooms)==1 else None
            result+=staged_show(cid,asset,known,party,rooms)
        else:
            result.append(line)
    return result

def expr(s):
    s = s.replace('`','').replace(' или ', ' or ').replace(' и ', ' and ')
    s = re.sub(r'(?<![<>=!])=(?!=)', '==', s)
    FLAGS.update(set(re.findall(r'\b[a-z][a-z_]*\b', s)) - {'true','false','and','or'})
    return s.replace(' and ', ' && ').replace(' or ', ' || ')

def sets(spec):
    lines = []
    for item in spec.split(';'):
        if not item.strip(): continue
        key, val = item.strip().split('=', 1)
        FLAGS.add(key.strip())
        lines.append('set ' + key.strip() + ' = ' + val.strip())
    return lines

EFFECTS = {
 '02A':'tact=tact + 1;portrait_story=true', '02B':'corner=true;sofia_help=true',
 '03A':'nikita_help=true;price_request=true', '03B':'nikita_help=false;price_request=false',
 '04A':'plan=true', '04B':'restoration_refusal=true;public_family=true',
 '06A':'time_anchor=true', '06B':'inside_route=true;vera_seen=true',
 '08A':'preserved=true', '08B':'written=true;claim=true;preserved=false;route_stories=true',
 '09A':'key_checked=true;nikita_help=true', '09B':'key_public=true;nikita_help=false',
 '10A':'chest_checked=true;chest_list=true;tamara_help=true',
 '10B':'chest_checked=true;tamara_help=false', '10C':'chest_deferred=true;tamara_help=false',
 '11A':'corner=true', '11B':'night_visit=true',
 '12A':'photo_checked=true;sofia_help=true', '12B':'photo_public=true;sofia_help=false',
 '13A':'note_checked=true', '13B':'vera_help=true;tact=tact + 1',
 '15A':'buyer_checked=true;nikita_help=true', '15B':'claim=true;nikita_night=true',
 '15C':'album_hearsay=true;nikita_night=true;night_replayed=true',
 '16A':'materials_checked=true;restoration_checked=true;sofia_help=true', '16B':'',
 '17A':'vera_route=true;note_location=true', '17B':'plan=true;niche_known=true',
 '17C':'vera_route=true;note_location=true;plan=true;niche_known=true;vera_private=true',
 '18A':'cleaning_seen=true;cloth_scrap=true', '18B':'trace=true;niche_known=true;cover_origin=true',
 '20A':'found=true;niche_known=true',
 '20C':'found=true;finding_preserved=true;finding_recorded=true;claim=true',
 '21A':'cover_origin=true', '21B':'nikita_help=true',
 '22A':'book_checked=true', '22B':'catalog_checked=true;claim=true',
 '23A':'bundle=true;album_hearsay=true;bundle_recorded=true;nikita_help=true',
 '23B':'handover=true;handover_recorded=true;tamara_help=true',
 '23C':'bundle=true;bundle_recorded=true;nikita_help=true',
 '24A':'found=true;finding_preserved=true;finding_recorded=true',
 '24B':'bundle=true;bundle_recorded=true;album_hearsay=true;nikita_help=true',
 '24C':'handover=true;handover_recorded=true;tamara_help=true',
 '24D':'finding_preserved=true;finding_recorded=true',
 '27A':'denial=true', '27B':'claim=true;book_checked=true',
 '28A':'tact=tact + 1;joint_place=true', '28B':'joint_place=false',
}

def conditional(condition, spec):
    return ['if ' + expr(condition), *sets(spec), 'end']

def effects(key):
    out = []
    special = {
      '11B': [('preserved', 'corner=true')],
      '15B': [('nikita_help or price_request', 'bundle=true')],
      '16B': [('sofia_help or corner', 'packing_map=true')],
      '18A': [('tamara_help', 'handover=true')],
      '21A': [('found','cover_match=true')],
      '21B': [('found','finding_public=true;finding_preserved=true'), ('found=false','search_public=true')],
    }
    for condition,spec in special.get(key,[]): out += conditional(condition,spec)
    out += sets(EFFECTS[key])
    return out

BG = {}
for m in re.finditer(r'^\| (BG\d+) \| ([^|]+) \| ([^|]+) \|', (SRC/'00_production.md').read_text('utf8'), re.M):
    BG[m[1]] = {'id':m[1], 'type':m[2].strip(), 'description':m[3].strip(),
                'path':f'assets/backgrounds/{m[1]}.png'}
assert len(BG)==80
for bg,description in {
    'BG81': 'Столовая: дневной разговор, места у окна и во главе стола',
    'BG82': 'Столовая: вечерний разговор, места у окна и во главе стола',
    'BG83': 'Библиотека: разговор через читальный стол у закрытого шкафа',
    'BG84': 'Комната Ильи: дневной ракурс через письменный стол',
    'BG85': 'Кабинет: резервный ID единого дневного вида',
    'BG86': 'Столовая: разговор с Верой через стол, дверь в холл закрыта',
    'BG87': 'Комната Ильи: дневной общий вид от двери',
    'BG88': 'Комната Ильи: дневной крупный план альбома и блокнота на столе',
    'BG93': 'Библиотека: два кресла рядом с читальным столом у окна и закрытой секцией',
    'BG97': 'Кабинет: Илья и Аркадий сидят друг напротив друга',
    'BG89': 'Столовая: дневной встречный ракурс, места со стороны буфета',
    'BG90': 'Столовая: вечерний встречный ракурс, места со стороны буфета',
}.items():
    BG[bg]={'id':bg,'type':'Предметный план' if bg=='BG88' else 'Общий вид',
            'description':description,'path':f'assets/backgrounds/{bg}.png'}

for camera,description in [('BG95','проход к галерее'),('BG96','нижняя ступень лестницы')]:
    BG[camera]=dict(id=camera,type='Общий вид',description='Холл: '+description,path=f'assets/backgrounds/{camera}.png')
BG['BG233']=dict(id='BG233',type='Общий вид',description='Библиотека: встречный ракурс BG43 с закрытой дверью, окном и читальным столом',path='assets/backgrounds/BG233.png')
for camera,time in [('BG234','днём'),('BG235','вечером')]:
    BG[camera]=dict(id=camera,type='Общий вид',description=f'Кабинет: встречный вид на противоположный угол {time}',
                    path=f'assets/backgrounds/{camera}.png')
BG['BG236']=dict(id='BG236',type='Предметный план',description='Холл: хозяйственный список Тамары крупно на консоли',
                path='assets/backgrounds/BG236.png')

for source,camera in DINING_HEAD_SHOTS.items():
    time='днём' if source=='BG81' else 'вечером'
    BG[camera]=dict(BG[source],id=camera,path=f'assets/backgrounds/{camera}.png',description=f'Столовая: отдельный вид вдоль стола на Аркадия у входа {time}')

for camera,(description,_,_) in REVERSE_VIEWS.items():
    BG[camera]=dict(id=camera,type='Общий вид',description=description,path=f'assets/backgrounds/{camera}.png')

DETAIL_CAMERAS = {
    # A close-up must return to the physical set of this conversation.
    'BG03':'BG18', 'BG06':'BG13', 'BG07':'BG13', 'BG08':'BG13', 'BG09':'BG13',
    'BG10':'BG13', 'BG11':'BG13', 'BG12':'BG13', 'BG236':'BG13',
    'BG20':'BG19', 'BG25':'BG19', 'BG27':'BG19', 'BG28':'BG19', 'BG29':'BG19',
    'BG32':'BG31', 'BG33':'BG31', 'BG34':'BG31', 'BG37':'BG36',
    'BG61':'BG60', 'BG62':'BG60','BG63':'BG60','BG64':'BG60','BG72':'BG74',
    'BG39': 'BG36', 'BG40': 'BG36', 'BG45': 'BG36',
    'BG52': 'BG87', 'BG53': 'BG87', 'BG56': 'BG87', 'BG88': 'BG87',
}

@lru_cache(maxsize=1)
def original_view_ids():
    return tuple(b['id'] for b in BG.values() if 'base' not in b and b['type']=='Общий вид'
                 and b['id'] not in REVERSE_VIEWS and b['id'] not in STUDY_REVERSE_VIEWS
                 and b['id'] not in ('BG93','BG95','BG96','BG97','BG233')
                 and b['id'] not in TABLE_VIEWS and (GAME/b['path']).is_file())

def quote(s):
    return json.dumps(s, ensure_ascii=False)

def room_of(bg):
    description=BG[bg]['description']
    return next((room for room in ('Холл','Галерея','Библиотека','Комната Ильи','Кабинет','Столовая') if description.startswith(room)),'')

def item_caption(bg):
    return 'Осмотр · '+ITEM_TITLES[bg]+'.'

ITEM_TITLES = {
    'BG03': 'Телефон и каталог',
    'BG06': 'Сумка Никиты',
    'BG07': 'Ключ и телефон',
    'BG08': 'Сундук в холле',
    'BG09': 'Открытый сундук',
    'BG10': 'Хозяйственный список',
    'BG236': 'Пометка о выключателе',
    'BG11': 'Корзина у консоли',
    'BG12': 'Фрагменты записки',
    'BG17': 'Угол рамы',
    'BG20': 'Настенные крепления',
    'BG22': 'Набросок рамы',
    'BG23': 'Линия обзора',
    'BG25': 'Рабочая фотография',
    'BG26': 'Письмо мастерской',
    'BG27': 'Упаковочные материалы',
    'BG28': 'Бирки и ведомость',
    'BG29': 'Бумажный макет',
    'BG32': 'Пол у шкафа',
    'BG33': 'Край секции',
    'BG34': 'Переплёты и полка',
    'BG37': 'Свёрток в нише',
    'BG38': 'Макет у шкафа',
    'BG39': 'Угол покрывала',
    'BG40': 'Край покрывала',
    'BG44': 'Ручка секции',
    'BG45': 'Открытая ниша',
    'BG48': 'Альбом на столе',
    'BG50': 'Часы и блокнот',
    'BG51': 'Телефон',
    'BG52': 'Переписка',
    'BG53': 'Схема ночного пути',
    'BG54': 'Форзац альбома',
    'BG55': 'Закладка и запись',
    'BG56': 'Страница наблюдений',
    'BG59': 'Лоскут на столе',
    'BG61': 'Пиджак',
    'BG62': 'Фотография кабинета',
    'BG63': 'Книжный каталог',
    'BG64': 'Форзац каталога',
    'BG65': 'Лист показания',
    'BG67': 'Пакет записей',
    'BG71': 'Лист развески',
    'BG72': 'Хронология Ильи',
    'BG73': 'Фотография Софьи',
    'BG77': 'Предложение Веры',
    'BG88': 'Альбом и блокнот',
}

def conversation_after_item(bg):
    room=room_of(bg)
    if not room:return []  # Portable book closeups retain the current room.
    if bg in DETAIL_CAMERAS:
        return sets('conversation_room='+quote(room_of(DETAIL_CAMERAS[bg]))+';conversation_slot='+quote(DETAIL_CAMERAS[bg]))
    candidates=[b for b in original_view_ids() if room_of(b)==room and b not in CONVERSATION_VIEWS]
    if not candidates:return []
    preceding=[b for b in candidates if int(b[2:])<int(bg[2:])]
    # These details belong to a different time of day or show a change in the
    # room (the cabinet is open). Registry order alone cannot pick that view.
    preferred={
        'BG06':'BG13', 'BG07':'BG13', 'BG08':'BG13', 'BG09':'BG13', 'BG10':'BG13',
        'BG44':'BG35', 'BG72':'BG74',
    }.get(bg)
    fallback=preferred if preferred in candidates else (preceding[-1] if preceding else candidates[0])
    update=sets('conversation_room='+quote(room)+';conversation_slot='+quote(fallback))
    return ['if conversation_room != '+quote(room),*update,'end']

def return_to_conversation():
    # staged_show restores the speaker's camera in the same reading step.
    return sets('detail_shot=false')

def compile_body(text, context):
    """Conditions in v9 last until the next condition or an explicit common marker."""
    out=[]; active=False; may_show_detail=True; current_bg=None
    cues={}; previous_speaker=None; previous_pose={}; last_reply=None
    book_away=context[:2]=='05'
    party=party_for_scene(context)
    def close():
        nonlocal active, may_show_detail, current_bg
        if active: out.append('end'); active=False; may_show_detail=True; current_bg=None
    for p in re.split(r'\n\s*\n', text):
        p=p.strip()
        if not p: continue
        c=re.fullmatch(r'\[Если (.*?):\]',p)
        if c:
            close(); out.append('if '+expr(c[1])); active=True; may_show_detail=True; current_bg=None; cues.clear(); previous_speaker=None; last_reply=None; continue
        if p.startswith('[Иначе:'):
            assert active, (context,p)
            out.append('else'); may_show_detail=True; current_bg=None; cues.clear(); previous_speaker=None; last_reply=None; continue
        if p.startswith('ПОЗЫ:'):
            directions=p.removeprefix('ПОЗЫ:').split()
            cues=dict(cue.split('=') for cue in directions)
            assert all(name in PEOPLE for name in cues), (context, p)
            continue
        if p.startswith(('Общ','[ОБЩАЯ','Первый вход','Возвращение после','Оба входа')):
            close(); cues.clear(); previous_speaker=None; last_reply=None; continue
        if p.startswith('КАДР'):
            cues.clear(); previous_speaker=None; last_reply=None
            bg=re.match(r'КАДР (BG\d+)',p)[1]
            bg=CONVERSATION_VIEWS.get(bg,bg)
            if context=='r12' and bg=='BG70': bg='BG75'
            may_show_detail=BG[bg]['type']!='Общий вид'
            out += ['hide all', *sets('background_slot='+quote(bg)+';detail_shot='+str(may_show_detail).lower()), f'// bg {bg} — {BG[bg]["description"]}']
            if BG[bg]['type']=='Общий вид':
                out+=sets('conversation_slot='+quote(bg)+';conversation_room='+quote(room_of(bg)))
                current_bg=bg
            else:
                out+=conversation_after_item(bg)
                if bg in DETAIL_CAMERAS:current_bg=DETAIL_CAMERAS[bg]
                elif room_of(bg) and (not current_bg or room_of(current_bg)!=room_of(bg)):current_bg=None
            if (GAME/BG[bg]['path']).is_file():
                moved={'BG24':'BG232','BG220':'BG230'}.get(bg)
                if moved:
                    out+=['if written',*sets('background_slot='+quote(moved)),'bg '+moved,'else','bg '+bg,'end']
                else:
                    out.append('bg '+bg)
                if BG[bg]['type']!='Общий вид':
                    # A real item image waits for an ordinary reading click.
                    # No empty placeholder or extra black-screen pause while
                    # the author has not supplied this image yet.
                    out.append(quote(item_caption(bg)))
                    COUNTS['item_view_steps']+=1
            COUNTS['background_cues']+=1
        elif p.startswith('Текст:'):
            next_book=book_state(p[6:].strip(),book_away)
            if next_book!=book_away and last_reply and not may_show_detail and current_bg!='BG49':
                cid,pictured,camera,shot_party=last_reply
                out+=staged_show(cid,dict(pictured,book_away=next_book),camera,shot_party)
            book_away=next_book
            if current_bg=='BG49':
                out.append('hide all')
            if context=='20C' and p.startswith('Текст: Пока Вера ходит'):
                party='library_return'
                out+=staged_show('arkady',resolve_asset('Аркадий','A01','normal','full'),'BG36',party)
            if context=='h16' and 'Я убираю со стула' in p:
                out+=staged_show('ilya',resolve_asset('Илья','I04','normal','waist'),'BG78','private')
            if context=='29' and p.startswith('Текст: Я сажусь'):
                out+=staged_show('ilya',resolve_asset('Илья','I04','normal','waist'),'BG74','breakfast')
                out.append(quote('Я сажусь на своё место у окна. Никита отодвигает чашку.'))
                standing=dict(resolve_asset('Илья','I03','normal','full'),speaking=True,book_away=True)
                out+=staged_show('ilya',standing,'BG79','public')
                book_away=True
                p='Текст: Я оставляю блокнот раскрытым перед собой и поворачиваюсь к остальным.'
            if current_bg and party in ('private','hall','approach') and out and out[-1]=='bg '+current_bg:
                first = 'Вера' if party in ('private','approach') else 'Аркадий'
                out+=staged_show(PEOPLE[first][0],resolve_asset(first,'base','normal','full'),current_bg,party)
            out.append(quote(p[6:].strip())); COUNTS['narration']+=1
        elif p.startswith('**') and ':**' in p:
            head,speech=p[2:].split(':**',1)
            bits=head.split(' · ')
            name=bits[0].split(',')[0].split(' (')[0]
            cid, folder, _=PEOPLE[name]
            if len(bits)==4:
                emo=EMOTIONS[bits[1]]; crop='full' if bits[3]=='полный рост' else 'waist'
                pose=bits[2]
            else:
                # The user's revised staging rule also replaces old offscreen
                # lines with the approved neutral speaking portrait.
                emo='normal';crop='waist';pose='base'
            asset=resolve_asset(name,pose,emo,crop)
            if may_show_detail:
                out+=return_to_conversation()
                may_show_detail=False
            if context=='E3' and speech.strip().startswith('Вера уходит по собственному решению.'):
                party='public_after_vera'
            reply_camera='BG233' if context=='20_after' and speech.strip().startswith('Подождите немного, пожалуйста.') else current_bg
            speech=speech.strip()
            if name=='Илья':
                book_away=book_state(speech,book_away)
                if WRITING_CUE.search(speech):
                    book_away=False
            picked=cues.pop(name,None)
            if emo!='normal' and pose not in SEATED_POSES and pose!='base':
                picked=pose  # prefer that expression's authored pose
            if not picked or picked in SEATED_POSES:
                picked=next_dialogue_pose(name,speech,previous_pose.get(name))
            if name=='Вера' and context=='01':
                if speech.startswith(('Я предлагаю переместить', 'Разговор никуда не денется.',
                                      'Вот. Запомните')):
                    picked='V03'
                else:
                    picked='V01'
            if name=='Вера' and context=='futureB' and speech.endswith('Вы это тоже должны записать?'):
                picked='V01'
            if context=='01' and name=='Илья' and emo=='normal' and speech.startswith((
                    'Буду.', 'Тогда лучше спросить')):
                picked='I03'
            attentive_vera=name=='Вера' and (
                (context=='07' and speech.startswith('Аркадий, ты уверен'))
                or (context=='futureB' and speech.endswith('Вы это тоже должны записать?')))
            previous_pose[name]=picked
            pictured=dict(asset,speaking=True,spoken_pose=picked,
                          addressee=addressee_for(name,speech,previous_speaker),
                          explicit_address=bool(DIRECT_ADDRESS.search(speech)),book_away=book_away,dialogue_scene=context)
            if attentive_vera:
                pictured['standing_expression']='normal'
            out+=staged_show(cid,pictured,reply_camera,party)
            previous_speaker=name
            last_reply=(cid,pictured,reply_camera,party)
            STAGING.append({'scene':context,'character':name,'requested_pose':pose,'resolved_pose':asset['pose'], 'emotion':emo,'crop':crop,'actual':asset['path'],'resolution':asset['resolution'],'pose_override':asset.get('pose_override') or ''})
            out.append(f'{cid}: '+quote(speech.strip())); COUNTS['dialogue']+=1
        elif p=='Здесь исполнить блок P.':
            close(); out+=proof_block(); may_show_detail=True; current_bg=None
        elif p.startswith(('Титр:','Затемнение:')):
            close(); out+=['hide all',quote(re.search('«(.*?)»',p)[1])]
    close()
    return out

ENDINGS=(SRC/'04_endings.md').read_text('utf8')
def proof_block():
    common=ENDINGS.split('Общее начало:',1)[1].split('Далее выбрать',1)[0]
    book=ENDINGS.split('### P-книга:',1)[1].split('\n',1)[1].split('### P-покрывало:',1)[0]
    cover=ENDINGS.split('### P-покрывало:',1)[1].split('\n',1)[1].split('## E1.',1)[0]
    book=book.replace('bundle=true','take_bundle=true').replace('bundle=false','take_bundle=false').replace('handover=true','take_handover=true')
    book=book.replace('Но это независимая связь с переносимой домашней вещью, а не вывод из одной книги.', 'Форма заплаты и шов на фотографии совпадают с тканью вокруг портрета.')
    book=book.replace(' Пыль на пиджаке я в это основание не включаю.','')
    cover=cover.replace('Поэтому я проверил другой источник.', 'Заплата и шов связывают переданное покрывало с тканью вокруг найденного портрета. Теперь нужен ещё один источник.')
    return compile_body(common,'P')+['if take_book_checked',*compile_body(book,'P_book'),'else',*compile_body(cover,'P_cover'),'end']

def sections():
    joined='\n'.join((SRC/f).read_text('utf8') for f in ['01_evening_morning.md','02_investigation.md','03_search_final_choice.md'])
    hubs={}
    def hub(m):
        mapping={'H1':'10','H2':'14','H3':'21'}
        for p in re.split(r'(?=^(?:Первый вход[^\n]*:|Возвращение после \d\d:))',m[2],flags=re.M):
            if p.startswith('Первый вход'): hubs[mapping[m[1]]]=p
            elif p.startswith('Возвращение после'): hubs[re.match(r'Возвращение после (\d\d)',p)[1]]=p
        return ''
    joined=re.sub(r'^### Возврат (H[123])[^\n]*\n(.*?)(?=^## \d\d\.|\Z)',hub,joined,flags=re.M|re.S)
    scenes={m[1]:m[0] for m in re.finditer(r'^## (\d\d)\. (.*?)(?=^## \d\d\.|\Z)',joined,re.M|re.S)}
    return scenes,hubs

HIDDEN_CONDITIONS = {
    '15C': 'time_anchor and key_checked and nikita_help',
    '17C': 'vera_seen and vera_help',
    '20C': 'vera_private',
    '23C': 'night_replayed',
    '24D': 'photo_checked and packing_map and found',
}

def hidden_scenes():
    text=(SRC/'09_hidden_scenes.md').read_text('utf8')
    return {m[1]:(m[2],m[3]) for m in re.finditer(r'^## (\d\d[A-Z])\. «(.*?)»\n(.*?)(?=^## |\Z)',text,re.M|re.S)}

def branch_chunks(scenes):
    chunks={}
    for text in scenes.values():
        matches=list(re.finditer(r'^### (\d\d)([АБВ])\. «(.*?)»',text,re.M))
        for i,m in enumerate(matches):
            chunk=text[m.end():matches[i+1].start() if i+1<len(matches) else len(text)]
            chunks[m[1]+LETTERS[m[2]]]=re.split(r'\[ОБЩАЯ СЦЕНА ПОСЛЕ ВЫБОРА\]|Общая условная вставка после любой ветви:',chunk,maxsplit=1)[0]
    chunks['23A']=chunks['23A'].replace(
        'Я начал с публичного подозрения и закрыл тебе возможность нормально объяснить. Сейчас прошу отдельное показание, не согласие с моей версией.',
        'Хочу записать твой рассказ отдельно. Скажи, что видел сам.')
    chunks['24B']=chunks['24B'].replace('а не заранее подтвердить моё обвинение','и отделить его от моих догадок')
    chunks['27B']=chunks['27B'].replace(
        'Но объяснение визита не совпадает с тем, что вы знали о книге вечером. Я отмечу это вместе с остальными фактами, не вместо них.',
        'Запишу оба ответа: про передачу вечером и про то, за чем вы пошли ночью.')
    chunks['21A']=chunks['21A'].split('КАДР BG58. Возврат в кабинет к ответу владельца.',1)[0]
    chunks['24A']=chunks['24A'].split('**Илья · обычный · I03 · по пояс:** Оставим.',1)[0]
    chunks['22A']=chunks['22A'].replace(
        'Это не сходится с записанной причиной ночного визита за этим альбомом. Ошибку памяти ещё следует дать объяснить самому Аркадию. Но несовпадение уже основано на конкретных источниках.',
        'Теперь в блокноте отдельно лежат слова о ночном визите и запись о самом экземпляре.')
    return chunks

def choices(options, title=None):
    header='menu plain' if title is None else 'menu plain title='+quote(title)
    return [header,*[f'choice {quote(label)} -> {target}' for label,target in options],'end']

def conditional_choices(always, optional):
    if not optional:
        return choices(always)
    condition,label,target=optional[0]
    rest=optional[1:]
    return ['if '+expr(condition),*conditional_choices(always+[(label,target)],rest),
            'else',*conditional_choices(always,rest),'end']

def journal_link(target, end):
    return [f'scene {target}',*sets(f'journal_return={quote(end)};journal_presenting=false;journal_back=false'),'goto journal_0']

SUSPECTS = {'arkady':'Аркадий','vera':'Вера','nikita':'Никита','sofya':'Софья','tamara':'Тамара'}

# The guards are set only after the observation or report is shown in a scene.
# One fact can have several sources, but only one card in an argument.
CARDS = (
    ('found','found','Портрет в нише','Я увидел и опознал портрет Елены в библиотечной нише. По находке нельзя установить, кто его туда положил.'),
    ('claim','claim','Объяснение ночного визита','В записанном объяснении Аркадий назвал «Сады старой усадьбы» целью ночного визита в библиотеку.'),
    ('album_hearsay','album_hearsay','Пересказ Никиты об альбоме','По словам Никиты, Аркадий сказал, что зашёл за альбомом. В этом рассказе названия нет.'),
    ('book_checked','book_checked','Сверенный экземпляр альбома','Я сверил посвящение и свою вечернюю запись. Это тот экземпляр, который Аркадий передал мне в 22:10.'),
    ('handover','handover','Показание Тамары о покрывале','Тамара сказала, что ночью у кабинета передала покрывало Аркадию лично. Куда он понёс его дальше, она не видела.'),
    ('denial','denial','Ответ Аркадия о передаче','Аркадий ответил, что Тамара ночью не передавала покрывало ему в руки.'),
    ('bundle','bundle','Показание Никиты о свёртке','Никита узнал Аркадия у библиотеки и видел плоский свёрток. Он не видел содержимого.'),
    ('cover_match','cover_match','Заплата на покрывале','Я сопоставил заплату и шов найденной ткани с фотографией покрывала из кабинета.'),
    ('key_seen','key_seen','Запасной ключ','Я видел у Никиты запасной ключ. Сам ключ не показывает, когда им пользовались.'),
    ('photo_seen','photo_seen','Рабочий снимок Софьи','Я видел рабочую фотографию оборота рамы. Снимок показывает размер и крепления.'),
    ('note_checked','note_checked','Восстановленное письмо Веры','Мы восстановили фрагменты. В записке было извинение. Время её появления из текста неизвестно.'),
    ('chest_checked','chest_checked','Осмотр сундука','При осмотре я не нашёл портрет в сундуке. Содержимое до осмотра мне неизвестно.'),
    ('dust_seen','dust_seen','Пыль на пиджаке','Я видел светлую пыль на пиджаке и на старых поверхностях. Её источник не установлен.'),
    ('time_anchor','time_anchor','Щелчок в 00:40','Я услышал щелчок двери и записал время. Кто был у двери, я не видел.'),
    ('vera_seen','vera_seen','Встреча с Верой ночью','Я встретил Веру в холле. Из какой комнаты она вышла, я не видел.'),
    ('buyer_checked','buyer_checked','Переписка с покупателем','По переписке и ответу покупателя речь шла о пейзаже «Берег».'),
    ('restoration_checked','restoration_checked','Ответ мастерской','Я сверил документы. В них был предварительный расчёт без согласованного вывоза.'),
    ('tamara_route','tamara_route','Порядок дел Тамары','Тамара сказала, что сначала отнесла чашки, а затем занялась бельём. Время между этими действиями неизвестно.'),
    ('vera_route','vera_route','Путь Веры к консоли','Я проверил, что к консоли можно подойти с разных сторон. Одно положение Веры в холле не показывает, откуда она пришла.'),
    ('door_view','door_view','Вид из дверей галереи','Я видел из дверей край стены. Место у самой рамы видно только частично.'),
    ('niche_access','niche_access','Устройство секции','Я осмотрел ручку. Открыть секцию можно со стороны стола или ближних полок.'),
    ('cloth_scrap','cloth_scrap','Лоскут из корзины','Тамара показала лоскут, который убрала у галереи. Я не установил его происхождение.'),
)
BOOK_IDS = {key:f'BG{101+i}' for i,(key,*_) in enumerate(CARDS)}
for key,bg,title in [('index','BG100','Разделы блокнота')]+[(key,BOOK_IDS[key],title) for key,_,title,_ in CARDS]:
    BG[bg]=dict(id=bg,type='Страница блокнота',description=title,path=f'assets/backgrounds/{bg}.png')

BOOK_MARKED = {key:f'BG{151+i}' for i,(key,*_) in enumerate(CARDS)}
for key,bg in BOOK_MARKED.items():
    BG[bg]=dict(BG[BOOK_IDS[key]], id=bg, path=f'assets/backgrounds/{bg}.png',description=BG[BOOK_IDS[key]]['description']+' · отмечено')

def open_page(bg):
    return ['if book_open == false',*sets('book_room=background_slot;book_open=true'),'end',
            '@book_hide',*sets('background_slot='+quote(bg)), 'bg '+bg]

def journal_camera(body):
    # Save the exact projected pose before an entry to the notebook.
    poses = {line:hashlib.sha256(line.encode()).hexdigest()[:16] for line in body if line.startswith('show ')}
    visible_backgrounds = {line[3:] for line in body if line.startswith('bg ')}
    restore = ['if book_open',*sets('book_open=false;background_slot=book_room')]
    for bg in BG:
        # A reserved painting cannot become the current room. Do not make it
        # look used merely by registering a never-reached notebook restore.
        if bg in visible_backgrounds and (GAME/BG[bg]['path']).is_file() and BG[bg]['type']=='Общий вид':
            restore += ['if book_room == '+quote(bg),'bg '+bg,'end']
    restore+=['end']
    result=[]
    targets={'s14_menu','s21_menu','s26_after','s27_menu','final_menu','submit_argument'}
    previous=inherited_values(body,dict(poses, **{'hide all':''}),'')
    commands={token:line for line,token in poses.items()}
    for i,line in enumerate(body):
        if line.startswith('show '):
            result+=sets('last_pose='+quote(poses[line]))
        if line=='hide all':
            result+=sets('last_pose=""')
        result.append('hide all' if line=='@book_hide' else line)
        if not line.startswith('scene '): continue
        name=line[6:]
        if name in targets:
            result+=restore
        elif not name.startswith(('s','h','E','r','accuse_','original_','future','discrepancy','reconstruction','private_bridge')):
            continue
        elif name.startswith(('review_','submit_')): continue
        first=next((x for x in body[i+1:] if x and not x.startswith('//')), '')
        if first.startswith(('hide all','goto ','scene ')): continue
        for token in sorted(previous[i]-{''}):
            result+=['if last_pose == '+quote(token),commands[token],'end']
    return result

ARGUMENTS = (
    {'found','claim','book_checked','bundle'},
    {'found','claim','book_checked','handover','cover_match'},
    {'found','handover','denial','cover_match','bundle'},
)

def evidence_scenes():
    keys=[row[0] for row in CARDS]
    groups=[['found','book_checked','cover_match','key_seen','photo_seen','chest_checked','dust_seen','niche_access','cloth_scrap'],
            ['claim','album_hearsay','handover','denial','bundle','tamara_route','buyer_checked','restoration_checked'],
            ['time_anchor','vera_seen','vera_route','door_view','note_checked']]
    assert sorted(keys)==sorted(k for group in groups for k in group)
    labels=['Предметы и следы','Показания и документы','Ночь и маршруты']
    card_data={k:(guard,title,detail) for k,guard,title,detail in CARDS}
    out=['scene journal_0', *open_page('BG100'),
         'if journal_presenting -> evidence_home',
         quote('Блокнот Ильи. Здесь только записи этого прохождения.'),
         *choices([(label,f'journal_open_{i}') for i,label in enumerate(labels)]+[('Закрыть блокнот','journal_exit')]),
         'scene evidence_home',*open_page('BG100'),
         quote('Выберите одну доказательную цепочку. Отметки можно менять до подтверждения.'),
         *choices([(label,f'journal_open_{i}') for i,label in enumerate(labels)]+[
             ('Проверить отмеченные записи','review_argument'),('Сменить подозреваемого','final_menu')]),
         'scene journal_exit']
    for target in ('s14_menu','s21_menu','s26_after','s27_menu','final_menu'):
        out += [f'if journal_return == {quote(target)} -> {target}']
    out+=['goto final_menu']
    for group_index,group in enumerate(groups):
        first=f'card_{group[0]}'
        out += [f'scene journal_open_{group_index}',*sets('journal_back=false'),f'goto {first}']
        for i,key in enumerate(group):
            guard,title,detail=card_data[key]
            card=f'card_{key}'
            prev=f'card_{group[i-1]}' if i else 'journal_0'
            nxt=f'card_{group[i+1]}' if i+1<len(group) else 'journal_0'
            back=f'back_{key}'
            forward=f'next_{key}'
            out += [f'scene {card}',f'if {expr(guard)} == false',f'if journal_back -> {prev}',f'goto {nxt}','end',
                    f'if journal_presenting && take_{key}',*open_page(BOOK_MARKED[key]),'else',*open_page(BOOK_IDS[key]),'end',quote(f'{title}. {detail}'),
                    'if journal_presenting',
                    f'if take_{key}',
                    *choices([('Снять отметку',f'unpick_{key}'),('Следующая запись',forward),('Предыдущая запись',back),('К разделам','journal_0')],title+' · отмечено'),
                    'else',
                    *choices([('Отметить для предъявления',f'pick_{key}'),('Следующая запись',forward),('Предыдущая запись',back),('К разделам','journal_0')],title),
                    'end','else',
                    *choices([('Следующая запись',forward),('Предыдущая запись',back),('К разделам','journal_0'),('Закрыть блокнот','journal_exit')],title),'end',
                    f'scene {forward}',*sets('journal_back=false'),f'goto {nxt}',
                    f'scene {back}',*sets('journal_back=true'),f'goto {prev}',
                    f'scene pick_{key}',f'if {expr(guard)} == false -> {card}',*sets(f'take_{key}=true'),f'goto {card}',
                    f'scene unpick_{key}',*sets(f'take_{key}=false'),f'goto {card}']
    out+=['scene review_argument',*sets('argument_summary=""')]
    for key,guard,title,_ in CARDS:
        out += ['if '+expr(f'take_{key} and {guard}'),
                'if argument_summary != ""',*sets('argument_summary=argument_summary + " · "'),'end',
                *sets('argument_summary=argument_summary + '+quote(title)),'end']
    out+=['if argument_summary == ""',*sets('argument_summary="Записи не отмечены"'),'end']
    out+=choices([('Выбрать, как предъявить записи','accusation_format'),('Вернуться к выбору записей','evidence_home'),('Сменить подозреваемого','final_menu')],'{argument_summary}')
    out+=['scene accusation_format',*choices([('Предъявить сперва наедине','submit_private'),
                                              ('Предъявить при всех','submit_public'),
                                              ('Вернуться к отмеченным записям','review_argument')],'{argument_summary}'),
          'scene submit_private',*sets('private_accusation=true'),'goto submit_argument',
          'scene submit_public',*sets('private_accusation=false'),'goto submit_argument']
    exact=[]; sufficient=[]
    for valid in ARGUMENTS:
        required=[f'take_{key} && ({guard})' for key,guard,_,_ in CARDS if key in valid]
        omitted=[f'take_{key} == false' for key in keys if key not in valid]
        sufficient.append('('+' && '.join(required)+')')
        exact.append('('+' && '.join(required+omitted)+')')
    out+=['scene submit_argument',*sets('proof='+' || '.join(exact)+';argument_extra='+' || '.join(sufficient)),
          'set journal_presenting = false']
    out+=['if suspect == "arkady"', 'if private_accusation -> accuse_private','goto accuse_public','end']
    for name in ('vera','nikita','sofya','tamara'):
        out+=[f'if suspect == {quote(name)} -> accuse_{name}']
    out+=['goto final_menu']
    return out

def route_scenes(chunks, hidden):
    source='\n'.join((SRC/file).read_text('utf8') for file in ('10_investigation_routes.md','11_followups.md'))
    authored={}
    for m in re.finditer(r'^## (\w+)\n(.*?)(?=^## |\Z)',source,re.M|re.S):
        parts=re.split(r'^### ([AB])\. «(.*?)»\s*\n',m[2],flags=re.M)
        authored[m[1]]=(parts[0],dict(zip(parts[1::3],zip(parts[2::3],parts[3::3]))))
    out=[]

    def start(name):
        out.extend([f'scene {name}',*compile_body(authored[name][0],name)])

    def add(name, text, target, changes='', original=None):
        out.extend([f'scene {name}',*compile_body(text,name)])
        if original:
            out.extend(effects(original))
        out.extend([*sets(changes),f'goto {target}'])

    def local(name, letter, target, changes=''):
        label,text=authored[name][1][letter]
        add(name+letter,text,target,changes)
        return label,name+letter

    def authored_choices(name, target, changes):
        start(name)
        options=[(label,name+letter) for letter,(label,_) in authored[name][1].items()]
        out.extend(choices(options))
        for letter in authored[name][1]:
            local(name,letter,target,changes.get(letter,''))

    authored_choices('r09','s10',{'A':'key_seen=true;nikita_help=true;key_checked=true'})
    authored_choices('r10','s11',{'A':'tamara_help=true;tamara_route=true','B':'tamara_help=true'})
    authored_choices('r11','s12',{'A':'door_view=true','B':'night_visit=true'})
    authored_choices('r12','s13',{'A':'sofia_help=true','B':'sofia_help=true'})
    authored_choices('r13','s14',{'A':'vera_route=true','B':'vera_help=true;tact=tact + 1'})

    start('r16')
    out+=choices([('Восстановить, откуда Никита видел лицо','r16A'),
                  ('Сверить, о какой картине говорил покупатель','r16B')])
    out+=['scene r16A','if night_replayed',*compile_body(hidden['23C'][1],'r16C'),*effects('23C'),
          'else',*compile_body(chunks['23A'],'r16A'),*effects('23A'),'end','goto s17']
    add('r16B',chunks['15A'],'s17',original='15A')
    start('r17')
    out+=conditional_choices([('Пройти с Верой от лестницы до консоли','r17A'),
                              (authored['r17'][1]['B'][0],'r17B')],
                             [(HIDDEN_CONDITIONS['17C'],hidden['17C'][0],'s17C')])
    add('r17A',chunks['17A'],'s18',original='17A')
    local('r17','B','s18','vera_route=true')
    start('r18')
    out+=choices([('Уточнить рассказ Тамары о покрывале','r18A'),(authored['r18'][1]['B'][0],'r18B')])
    add('r18A',chunks['18A'],'s19',original='18A')
    local('r18','B','s19')
    out+=['scene r19','goto reconstruction']
    authored_choices('reconstruction','r19_notes',{'A':'tested_view=true','B':'tested_sound=true'})
    out+=['scene r19_notes',*compile_body(authored['r19'][0],'r19_notes'),'if tested_view',
          quote('Никита сам заштриховывает ступеньку. Я сохраняю ширину полосы, когда переношу её на чистый лист.'),
          'else',quote('Я прошу Никиту повторить паузу у двери. В схеме остаются две отдельные строки для звука и движения.'),'end','goto s20']

    out+=['scene s23_objects',*compile_body(authored['s23'][0],'s23_objects')]
    out+=choices([('Сверить покрывало с фотографией кабинета','s23_patch'),
                  (authored['s23'][1]['B'][0],'s23_access')])
    add('s23_patch',chunks['21A'],'s24',original='21A')
    add('s23_access',authored['s23'][1]['B'][1],'s24','niche_access=true')

    start('r22')
    out+=conditional_choices([(label,'r22'+letter) for letter,(label,_) in authored['r22'][1].items()],
                             [('bundle_recorded=false','Записать наблюдение Никиты','r22_n'),
                              ('handover_recorded=false','Записать рассказ Тамары о передаче','r22_t')])
    local('r22','A','discrepancy')
    local('r22','B','discrepancy')
    add('r22_n',chunks['23A'],'discrepancy',original='23A')
    add('r22_t',chunks['23B'],'discrepancy',original='23B')
    authored_choices('discrepancy','discrepancy_readback',{'A':'read_tamara=true','B':'read_nikita=true'})
    out+=['scene discrepancy_readback','if read_tamara',
          quote('Тамара просит зачитать строку с самого начала. Я читаю ей только её слова. Она кивает и возвращается к подносу.'),
          'else',quote('Никита перечитывает свой исправленный глагол и сам отдаёт мне блокнот.'),'end','goto s23']
    authored_choices('future','future_return',{'A':'light_note=true','B':'vera_confidence=true'})
    out+=['scene future_return','if light_note',quote('Я оставляю Софье датированный лист у лампы. Раму мы не трогали.'),
          'else',quote('У двери Вера просит позволить ей первой заговорить о будущем портрета. Я пропускаю её вперёд.'),'end','goto original_s28']
    start('r23')
    out+=conditional_choices([('Уточнить, какой участок холла был виден','r23_view'),
                              ('Сверить порядок дел со слов Тамары','r23_order')],
                             [('bundle_recorded=false and night_replayed=false','Записать наблюдение Никиты','r23_n'),
                              ('bundle_recorded=false and night_replayed',hidden['23C'][0],'r23_secret'),
                              ('handover_recorded=false','Записать передачу покрывала','r23_t')])
    add('r23_view',authored['r11'][0]+authored['r11'][1]['A'][1],'s24','door_view=true')
    add('r23_order',authored['r22'][1]['B'][1],'s24')
    add('r23_n',chunks['23A'],'s24',original='23A')
    add('r23_t',chunks['23B'],'s24',original='23B')
    add('r23_secret',hidden['23C'][1],'s24',original='23C')

    out+=['scene s24','if route_witnesses -> r24',
          quote('Я успею ещё одну проверку. Можно закончить предметный осмотр или обратиться за недостающим показанием.')]
    out+=conditional_choices([('Осмотреть и зафиксировать положение рамы','s24A'),
                              ('Сверить устройство секции','s24_access')],
                             [('bundle_recorded=false and night_replayed=false','Записать наблюдение Никиты','s24B'),
                              ('bundle_recorded=false and night_replayed',hidden['23C'][0],'s24_secret'),
                              ('handover_recorded=false','Записать передачу покрывала','s24C'),
                              (HIDDEN_CONDITIONS['24D'],hidden['24D'][0],'s24D')])
    start('r24')
    out+=conditional_choices([('Осмотреть и зафиксировать положение рамы','s24A'),
                              ('Сверить устройство секции','s24_access')],
                             [('found and cover_match=false','Сверить заплату с фотографией','r24_patch'),
                              ('bundle_recorded=false and night_replayed=false','Записать наблюдение Никиты','s24B'),
                              ('bundle_recorded=false and night_replayed',hidden['23C'][0],'s24_secret'),
                              ('handover_recorded=false','Записать передачу покрывала','s24C')])
    for key in ('24A','24B','24C'):
        add('s'+key,chunks[key],'s25',original=key)
    add('s24D',hidden['24D'][1].split('Текст: Аркадий входит, когда мы заканчиваем.',1)[0],'s25',original='24D')
    add('s24_secret',hidden['23C'][1],'s25',original='23C')
    add('s24_access',authored['s23'][1]['B'][1],'s25','niche_access=true')
    add('r24_patch',chunks['21A'],'s25',original='21A')
    return out

def last_question(chunks):
    photo='''КАДР BG25.

Текст: На рабочем снимке виден оборот рамы с размерами и креплениями.

**Софья · обычный · S02 · по пояс:** Я сфотографировала раму с этого ракурса, чтобы сохранить расположение креплений. Время, когда портрет сняли со стены, по фотографии установить нельзя.'''
    scrap='''КАДР BG59.

Текст: Тамара показывает лоскут, который убрала утром у галереи. На нём нет признаков, по которым его можно было бы уверенно связать с покрывалом.

**Тамара · обычный · T04 · по пояс:** Я положила его в корзину до разговора о пропаже. Откуда он взялся, сказать не могу.'''
    topics={
        'arkady': [('Уточнить, о каком альбоме шла речь','s27B',chunks['27B'],'27B',''),
                   ('Спросить о личной передаче покрывала','s27A',chunks['27A'],'27A','')],
        'vera': [('Пройти от лестницы до консоли','s27_vera_path',chunks['17A'],'17A',''),
                 ('Уточнить, какое место было на плане','s27_vera_plan',chunks['17B'],'17B','')],
        'nikita': [('Сверить переписку о цене','s27_nikita_buyer',chunks['15A'],'15A',''),
                   ('Уточнить, что он видел у библиотеки','s27_nikita_night',chunks['24B'],'24B','')],
        'sofya': [('Посмотреть исходный рабочий снимок','s27_sofya_photo',photo,None,'photo_seen=true'),
                  ('Сверить, что ответила мастерская','s27_sofya_reply',chunks['16A'],'16A','')],
        'tamara': [('Посмотреть лоскут из корзины','s27_tamara_cloth',scrap,None,'cloth_scrap=true'),
                   ('Записать, кому она передала покрывало','s27_tamara_cover',chunks['23B'],'23B','')],
    }
    out=compile_body('КАДР BG78.\n\n**Илья · обычный · I04 · по пояс:** До общего разговора могу уточнить ещё одну деталь. Остальное останется в блокноте таким, каким я это услышал.', '27')
    out+=['goto s27_menu','scene s27_menu',
          *choices([(name,'s27_'+key) for key,name in SUSPECTS.items()]+[('Открыть блокнот','review_s27')], 'С кем поговорить?'),
          *journal_link('review_s27','s27_menu')]
    for key,entries in topics.items():
        out += ['scene s27_'+key,*choices([(label,target) for label,target,*_ in entries]
                       +[('Выбрать другого собеседника','s27_menu')], 'Какую деталь уточнить?')]
        for _,target,text,original,changes in entries:
            out += ['scene '+target,*compile_body(text,target),*(effects(original) if original else []),
                    *sets(changes),'goto s28']
    return out

def build():
    previous=json.loads((DEV/'build_manifest.json').read_text('utf8')) if (DEV/'build_manifest.json').is_file() else {}
    scenes,hubs=sections(); body=[]; menus={}; scene_labels={}
    hidden=hidden_scenes()
    assert hidden.keys()==HIDDEN_CONDITIONS.keys()
    chunks=branch_chunks(scenes)
    for num,text in scenes.items():
        if num=='24':
            continue
        scene_labels['s'+num]=text.splitlines()[0][3:]
        body += ['','scene s'+num, '// '+scene_labels['s'+num]]
        if num=='28':
            body+=['if found && (route_stories || route_night || route_witnesses) -> future','goto original_s28','scene original_s28']
        if num in ('09','10','11','12','13'):
            body+=['if route_stories -> r'+num]
        if num in ('16','17','18','19'):
            body+=['if route_night -> r'+num]
        if num in ('22','23'):
            body+=['if route_witnesses -> r'+num]
        if num=='23':
            body+=['goto s23_objects']
            continue
        if num=='15':
            body+=compile_body('КАДР BG78.\n\n**Илья · обычный · I04 · по пояс:** До открытия дороги успею проверить либо документы и вещи, либо ночные рассказы. С чего начну?',num)
            body+=conditional_choices([('Продолжить с Софьей и проверить вещи','s15_objects'),
                                      ('Восстановить ночной маршрут с Никитой и Тамарой','s15_night')],
                                     [(HIDDEN_CONDITIONS['15C'],hidden['15C'][0],'s15C')])
            body+=['scene s15_objects','goto s16','scene s15_night',*sets('route_night=true'),'goto s16',
                   'scene s15C',*compile_body(hidden['15C'][1],'15C'),*effects('15C'),*sets('route_night=true'),'goto s16']
            continue
        if num=='21':
            body+=compile_body('КАДР BG78.\n\n**Илья · обычный · I04 · по пояс:** До открытия дороги осталось время ещё на один круг. Можно сверить вещи на месте или отдельно уточнить, что люди видели ночью.',num)
            body+=['goto s21_menu','scene s21_menu',
                   *choices([('Сверить вещи и документы','s22'),('Сопоставить рассказы по отдельности','start_witnesses'),
                             ('Открыть блокнот','review_s21')]),
                   'scene start_witnesses',*sets('route_witnesses=true'),'goto s22',*journal_link('review_s21','s21_menu')]
            continue
        if num=='26':
            body+=compile_body('КАДР BG56.\n\nТекст: Я перечитываю свои записи. Рядом с каждым наблюдением оставляю источник, а догадки держу отдельно.\n\n**Илья · обычный · I04 · по пояс:** Можно свериться с блокнотом и задать ещё один вопрос. Всё, чего я не увидел и не услышал, так и останется за пределами записи.',num)
            body+=['goto s26_after','scene s26_after',*choices([('Задать последний вопрос','s27'),
                    ('Открыть блокнот','review_s26')]),*journal_link('review_s26','s26_after')]
            continue
        if num=='27':
            body+=last_question(chunks)
            continue
        if num=='29':
            prefix=text.split('Пункты меню и точные реплики Ильи:',1)[0]
            body+=compile_body(prefix,num)
            body += [quote('Выбор завершит расследование. Можно вернуться к записи фактов; новые проверки уже закрыты.'),'goto final_menu']
            continue
        nxt='s'+f'{int(num)+1:02}'
        if num in hubs:
            nxt='h'+num
        matches=list(re.finditer(r'^### (\d\d)([АБВ])\. «(.*?)»',text,re.M))
        if not matches:
            body+=compile_body(text,num)
            if num=='05': body+=sets('album_in_room=true')
            if num=='19': body+=sets('dust_seen=true')
            if num=='14':
                body+=['goto s14_menu','scene s14_menu',*choices([('Продолжить расследование','s15'),
                        ('Открыть блокнот','review_s14')]),*journal_link('review_s14','s14_menu')]
                continue
            body+=['goto '+nxt]
        else:
            body+=compile_body(text.split('ВЫБОР:',1)[0],num)
            if num=='09':body+=sets('key_seen=true')
            if num=='12':body+=sets('photo_seen=true')
            opts=[(LETTERS[m[2]],m[3]) for m in matches]
            renamed={
                '09':{'B':'Записать, где лежит ключ'},
                '10':{'B':'Сверить содержимое по общей описи'},
                '12':{'B':'Спросить Софью о подготовке при всех'},
            }
            opts=[(letter,renamed.get(num,{}).get(letter,label)) for letter,label in opts]
            bonus=next(((key,(key[-1],label),chunk) for key,(label,chunk) in hidden.items() if key.startswith(num)),None)
            menus[num]=opts+[bonus[1]] if bonus else opts
            def menu(options):
                links=[(label,'s'+num+key) for key,label in options]
                return choices(links)
            def gated_menu(options):
                if bonus is None:return menu(options)
                key,option,_=bonus
                available=([o for o in options if o[0]!='A'] if num=='23' else options)+[option]
                return ['if '+expr(HIDDEN_CONDITIONS[key]),*menu(available),'else',*menu(options),'end']
            body+=gated_menu(opts)
            common=text.split('[ОБЩАЯ СЦЕНА ПОСЛЕ ВЫБОРА]',1)[1] if '[ОБЩАЯ СЦЕНА ПОСЛЕ ВЫБОРА]' in text else ''
            shared17='Общая условная вставка после любой ветви:'
            for i,m in enumerate(matches):
                key=num+LETTERS[m[2]]
                chunk=chunks[key]
                if key=='09B':
                    chunk='**Илья · обычный · I03 · по пояс:** Отмечу, где лежит ключ. Если понадобится уточнить поручение, спрошу тебя отдельно.\n\n**Никита · обычный · N01 · по пояс:** Хорошо. Пока оставлю его на скамье.'
                if key=='12B':
                    chunk='**Софья · обычный · S02 · по пояс:** Я готовила рабочие материалы. Про сам снимок могу рассказать при всех, а полный ответ мастерской лучше прочитать отдельно.'
                if key=='12A':
                    chunk='КАДР BG25.\n\nТекст: Софья открывает исходный файл. На снимке оборот рамы и размерная карточка. Дата совпадает с её рассказом.\n\n**Софья · обычный · S02 · по пояс:** Это рабочий снимок. Если понадобятся условия мастерской, там есть отдельное письмо.'
                if key=='16B':
                    chunk=chunk.replace('после обвинения','без точных исходных размеров')
                if key=='10B':
                    chunk='КАДР BG09.\n\nТекст: Тамара открывает сундук и при всех вынимает дорожки и лампу. Мы видим стенки и дно. Портрета в сундуке нет.\n\n**Тамара · обычный · T04 · по пояс:** Если нужен список, покажу позже. Здесь мы пока только сверили содержимое.'
                if key=='20B':
                    setup, result=chunk.split('[Если ',1)
                    condition, result=result.split(':]',1)
                    found, incomplete=result.split('[Иначе:]',1)
                    body+=['','scene s20B',*compile_body(setup,key),
                           'if '+expr(condition)+' -> s20B_found','goto s20B_incomplete',
                           '','scene s20B_found',*compile_body(found,key),
                           *sets('found=true;niche_known=true;search_incomplete=false'),'goto s20_after',
                           '','scene s20B_incomplete',*compile_body(incomplete,key),
                           *sets('found=false;search_incomplete=true'),'goto s20_after']
                else:
                    body+=['','scene s'+key]+compile_body(chunk,key)+effects(key)+['goto s'+num+'_after']
            if bonus:
                key,(_,label),chunk=bonus
                scene_labels['s'+key]=label
                target={'15C':'s16','17C':'s18'}.get(key,'s'+num+'_after')
                body+=['','scene s'+key]+compile_body(chunk,key)+effects(key)+['goto '+target]
            body+=['','scene s'+num+'_after']
            if num=='08':
                body+=compile_body('КАДР BG24.', '08_exit')
            if num=='17':
                shared=text.split(shared17,1)[1].split('[ОБЩАЯ',1)[0]
                body+=compile_body(shared,num+'_shared')+conditional('vera_help','claim=true')
            body+=compile_body(common,num+'_after')+['goto '+nxt]
        if num in hubs:
            body+=['','scene h'+num]+compile_body(hubs[num],'h'+num)+['goto s'+f'{int(num)+1:02}']
    body+=route_scenes(chunks,hidden)
    final= scenes['29'].split('Пункты меню и точные реплики Ильи:',1)[1].split('Служебное ветвление:',1)[0]
    actions=['private','public','vera','nikita','sofya','tamara','refuse']
    items=re.findall(r'^- «(.*?)» — (\*\*.*)$',final,re.M)
    assert len(items)==7
    body+=['scene final_menu',*choices([(name,'choose_'+key) for key,name in SUSPECTS.items()]
           +[('Не обвинять','accuse_refuse'),('Открыть блокнот','review_final')],'Кого вы считаете виновным?'),
           *journal_link('review_final','final_menu')]
    for a in SUSPECTS:
        body += [f'scene choose_{a}',*sets(f'suspect={quote(a)};journal_presenting=true;journal_back=false'),
                 *sets(';'.join(f'take_{key}=false' for key,_,_,_ in CARDS)),'goto evidence_home']
    body+=evidence_scenes()
    for (_,speech),action in zip(items,actions):
        body+=['','scene accuse_'+action]
        if action in SUSPECTS:
            body+=['if private_accusation',*compile_body('КАДР BG68.','29_private_other')]
            other=SUSPECTS[action]
            body+=staged_show(action,resolve_asset(other,'base','normal','full'),'BG68','guest_'+other)
            body+=[quote('Сначала мы разговариваем в кабинете.'),*staged_show('ilya',resolve_asset('Илья','I03','normal','waist'),'BG68','guest_'+other),'ilya: '+quote(speech.split(':**',1)[1].strip()),
                   'else',*compile_body('КАДР BG80.','29_public_other'),*compile_body(speech,'29_'+action),'end']
        else:
            body+=compile_body(speech,'29_'+action)
        if action=='private':
            body+=compile_body('КАДР BG68.','29_private')
            body+=staged_show('arkady',resolve_asset('Аркадий','A04','normal','waist'),'BG68','office')
        if action!='refuse':
            for key,guard,title,detail in CARDS:
                body+=['if '+expr(f'take_{key} and {guard}'),quote(f'Илья предъявляет запись «{title}». {detail}'),'end']
        if action in ['private','public']:
            body+=['if proof == false -> E7']
            if action=='private': body+=['if tact >= 2 -> E1','goto private_bridge']
            else: body+=['goto E2']
        else:
            if action in SUSPECTS:
                body+=['if private_accusation',quote('Собеседник просит вернуться в столовую, чтобы ответить при остальных. Мы возвращаемся вместе.'),'end']
            body+=['goto '+dict(vera='E3',nikita='E4',sofya='E5',tamara='E6',refuse='E8')[action]]
    bridge=scenes['29'].split('КАДР BG68.',1)[1]
    body+=['','scene private_bridge']+compile_body('КАДР BG68.\n\n'+bridge,'bridge')+['goto E2']
    for i in range(1,9):
        sid='E'+str(i)
        text=ENDINGS.split('## '+sid+'.',1)[1].split('## E',1)[0]
        # The player's selected cards have just been read. Do not fill in
        # evidence on their behalf in the opening of a mistaken accusation.
        if sid in ('E3','E4','E5','E6'):
            invented = {
                'E3':'У вас был конфликт из-за портрета. И вы сначала скрыли, что ночью были в галерее.',
                'E4':'Долг, фотографии коллекции, запасной ключ и скрытый ночной выход.',
                'E5':'Вы знали крепления, имели рабочий снимок и подготовили материалы до согласия владельца.',
                'E6':'У вас доступ к комнатам, вы знали нишу, выходили ночью и убрали ткань, о которой сначала промолчали.',
            }
            text=text.replace(invented[sid],'Я сделал такой вывод из записей, которые только что предъявил.')
            text=text.replace('Ты перечислил всё, чего я стыдился.', 'Ты назвал моё имя.')
            text=text.replace('Все три пункта относятся к одной профессиональной задаче. Они не превращаются в три независимых наблюдения кражи.',
                              'Это была рабочая подготовка. По ней нельзя установить, кто снял раму.')
        if sid=='E7':
            body+=['','scene E7','if private_accusation',*compile_body('КАДР BG68.','E7_private'),
                   'else',*compile_body('КАДР BG80.','E7_public'),'end']
            text=text.replace('`found=', '`take_found=').replace('`bundle=', '`take_bundle=')
            text=text.replace('`book_lie=true`','`take_claim=true and take_book_checked=true`')
            text=text.replace('`cover_lie=true`','`take_handover=true and take_denial=true`')
            text=text.replace('`book_lie=false` и `cover_lie=false` и `take_bundle=false`',
                              '`take_claim=false and take_handover=false and take_bundle=false`')
            text=text.replace('Местонахождение портрета я в выполненных проверках не установил.','Находку портрета я в предъявление не включил.')
            text=text.replace('Цепочка неполна. Я назвал вывод раньше, чем установил необходимые связи.',
                              'Предъявленные записи не сложились в одну цепочку. Я назвал вывод раньше, чем показал необходимые связи.')
            body+=['if argument_extra',quote('В предъявление попали лишние записи. Полная цепочка смешалась с дополнительными доводами.'),'end']
        else: body+=['','scene '+sid]
        body+=compile_body(text,sid)
    # Endings terminate normally; the engine's own restart button resets all flags.
    body=journal_camera(resolve_inherited_rooms(body))
    # The source registry includes reserved camera IDs. Only a camera used
    # by the compiled story must still have a runtime file after pruning.
    for line in body:
        action=re.fullmatch(r'\s*bg (\w+)\s*',line)
        if action:
            camera=action[1]
            assert (GAME/BG[camera]['path']).is_file(),camera
    # The cast shares one background slot so changing the speaking sprite
    # cannot restart the background transition.
    for view in BG.values():
        if 'base' not in view: continue
        suffix=PEOPLE[view['speaker']][0]+'_' if 'speaker' in view else 'shared'
        assert view['id'].startswith(view['base']+'_'+suffix),view['id']
    flags=set(FLAGS)|{'tact','private_accusation','background_slot'}
    header=['[meta]','title = "Обратная сторона холста"','projectId = propavshaya_kartina_v1','startScene = s01','lang = ru','mode = debug','window = vertical','autosave = true','transition = fade','transitionMs = 250','aboutEnabled = true','aboutTitle = "Обратная сторона холста"','aboutText = "Мария Прохоренко и Дмитрий Сухобаевский.[br]Камерный детектив, 12+.[br]Прототип с тремя развилками и блокнотом Ильи."','','[bg]']
    # Start on the written clue and allow inspection of the rest on narrow screens.
    insert_scroll = {'BG25':'0.76', 'BG52':'right', 'BG54':'left',
                     'BG59':'0.67', 'BG71':'right', 'BG77':'center'}
    for bg in BG.values():
        focus=DINING_FOCUS.get(bg['id'])
        options=f' focusx={focus}' if focus is not None else ''
        if 'base' in bg:
            options=f" focusx={bg['focus']} focusy={bg['origin']} scale={bg['zoom']}"
        if bg['id'] in insert_scroll:
            options += ' scroll=' + insert_scroll[bg['id']]
        header.append(('' if (GAME/bg['path']).is_file() else '// ')+bg['id']+' file='+bg['path']+options)
    header+=['','[char]']
    copies=[];copied=set()
    previous_copies={item['destination']:item for item in previous.get('characters',[])}
    colour_recipe=hashlib.sha256((DEV/'scene_staging.py').read_bytes()).hexdigest()
    for key,asset in sorted(ASSETS.items()):
        if 'lighting' not in asset:continue
        name=asset['character'];cid,_,color=PEOPLE[name];rel=asset['path'];src=ROOT/asset['source_file']
        assert hashlib.sha256(src.read_bytes()).hexdigest()==asset['sha256'],str(src)
        if rel not in copied:
            dst=GAME/rel;dst.parent.mkdir(parents=True,exist_ok=True)
            cached=previous_copies.get(rel,{})
            seating=asset.get('seating')
            if seating:
                seating=dict(seating)
                seating['full_sha256']=hashlib.sha256((ROOT/seating['full']).read_bytes()).hexdigest()
            unchanged=(cached.get('source_sha256')==asset['sha256'] and
                       cached.get('seating')==seating and cached.get('colour_recipe')==colour_recipe and
                       cached.get('lighting')==asset['lighting'] and cached.get('room_light')==asset['room_light'] and dst.is_file() and
                       hashlib.sha256(dst.read_bytes()).hexdigest()==cached.get('sha256'))
            seating_input=(ROOT/seating['full'],seating['top'],seating['row'],
                           seating['slope'],seating['mirrored']) if seating else None
            if not unchanged:
                grade_character(src,dst,name,asset['lighting'],seating_input,asset['grounded'],asset['room_light'],asset.get('reverse',False))
            copies.append({'source':str(src.relative_to(ROOT)),'destination':rel,
                           'source_sha256':asset['sha256'],'lighting':asset.get('lighting','source'),
                           'pose':asset['pose'],
                           'room_light':asset['room_light'],
                           'colour_recipe':colour_recipe,
                           'seating':seating,
                           'grounded':asset['grounded'],'reverse':asset.get('reverse',False),
                           'sha256':hashlib.sha256(dst.read_bytes()).hexdigest()});copied.add(rel)
        header.append(f'{cid} emotion={key} file={rel} name="{name}" color={color}')
    write_group_portraits(previous_copies,copies,copied,header)
    (GAME/'assets/backgrounds').mkdir(parents=True,exist_ok=True)
    header+=['','[var]']+[v+' = '+('0' if v=='tact' else '""' if v in ('resume_to','last_pose','book_room','background_slot','conversation_slot','conversation_room','suspect','journal_return','argument_summary') else 'false') for v in sorted(flags)]+['','[scene]']
    dsl='\n'.join('# '+line[3:] if line.startswith('// ') else line for line in header+body)+'\n'
    escaped=dsl.replace('\\','\\\\').replace('`','\\`').replace('${','\\${')
    (GAME/'story.js').write_text('window.STORY_TEXT = `\n'+escaped+'`;\n',encoding='utf8',newline='\n')
    (DEV/'story.dsl.txt').write_text(dsl,encoding='utf8',newline='\n')
    # Retire only our own prior generated copies, after checksum and absolute
    # workspace-boundary checks. Approved source directories are never touched.
    boundary=(GAME/'assets/characters').resolve()
    for old in previous.get('characters',[]):
        if old['destination'] in copied:continue
        target=(GAME/old['destination']).resolve()
        assert target.is_relative_to(boundary) and target.suffix=='.png'
        if target.is_file():
            assert hashlib.sha256(target.read_bytes()).hexdigest()==old['sha256'],str(target)
            target.unlink()
    report={'engine_version':'v0.6.12','engine_commit':'856ca2391490ef0aa9e096b3ef95589cfc619dcd','scenario':'scenario_v9', 'author_moments':30,'consequential_choices':22,'endings':8,'scene_ready_exports':104,'registered_character_states':sum('lighting' in a for a in ASSETS.values()),'backgrounds_planned':list(BG.values()),'active_backgrounds':sum((GAME/b['path']).is_file() for b in BG.values()),'characters':copies,'staging_fallbacks':STAGING,'text_counts':COUNTS,'menus':menus,'scene_labels':scene_labels}
    report['registered_character_states'] += len(GROUP_ASSETS)
    (DEV/'build_manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({**COUNTS,'character_pngs':len(copies),'background_slots':len(BG),'dsl_bytes':len(dsl.encode())}))

if __name__=='__main__': build()
