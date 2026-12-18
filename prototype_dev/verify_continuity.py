"""Regression checks for the house sets, run after verify_prototype.py."""
from pathlib import Path
import json
from functools import lru_cache
from PIL import Image
ROOT=Path(__file__).parent
def read(name):
    return json.loads((ROOT/name).read_text('utf8'))

placements=read('scene_placements.json')
frames=read('visual_states.json')
assets={row['destination']:row for row in read('build_manifest.json')['characters']}
story=read('parsed_story.json')
def check(scenes,speakers,background,cast):
    matched=set()
    for scene in scenes.split():
        for key in placements[scene]:
            person,view,group=key.split(' ')
            if person in speakers:
                assert (view,group)==(background,cast),(scene,key)
                matched.add(person)
    assert matched==set(speakers),matched

check('s03 s03A s03B s03_after',('nikita','ilya'),'BG18','ИН')
check('s02 s02A s02B s02_after',('nikita','sofya'),'BG18','НС')
check('s02 s02A s02B s02_after',('ilya','vera'),'BG223','ИВ')
check('s07 s08 s08A',('nikita','sofya'),'BG220','НС')
check('s07 s08 s08A',('ilya','vera'),'BG219','ИВ')
check('s11 s11A s11_after s12 s12A s12B s16 s16A s16B s16_after',('ilya','sofya'),'BG30','ИС')
check('s13 s13A s13B',('vera','ilya'),'BG13','ИВ')
check('s01',('nikita','sofya'),'BG96','НСТ')
check('future futureA futureB',('vera','ilya'),'BG35','ИВ')
check('s27_nikita_buyer s27_nikita_night s24B r16B',('ilya','nikita'),'BG87','ИН')
check('s22B',('ilya',),'BG234','И')
check('s22B',('arkady',),'BG60','А')

# A cut may move the camera, but never a chair or a floor mark.
marks={}
@lru_cache(maxsize=None)
def silhouette_rows(source):
    with Image.open(ROOT.parent/source) as image:
        _,head,_,feet=image.getchannel('A').point(lambda a:255 if a>=128 else 0).getbbox()
    return head,feet

for frame in frames:
    show=frame['show']
    image=assets[story['assets']['characters'][show['charId']]['images'][show['emotion']]]
    if image.get('camera')=='BG60' and image.get('speaker')=='Аркадий':
        assert 'shirt' in image['layers'][0]['path']
    if len(image.get('layers',[]))<2: continue
    bg=image['camera']
    layers=image['layers']
    if bg=='BG43': assert layers[0]['character']=='Никита' and layers[0]['x']<0
    if bg in ('BG81','BG82','BG86','BG89','BG90','BG91','BG92'):continue
    key=('stairs' if bg in ('BG96','BG227') else bg,tuple(row['character'] for row in layers))
    if bg in ('BG04','BG13','BG14','BG35','BG36','BG43'):
        # Height-normalized actors can have a slightly different gain when
        # the approved drawing has different transparent padding. Compare
        # the projected visible head/sole positions, not that padding.
        coords=[]
        for row in layers:
            head,feet=silhouette_rows(assets[row['path']]['source'])
            coords.append((row['x'],row['top']+feet*row['gain'],(feet-head)*row['gain']))
        expected=marks.setdefault(key,coords)
        assert all(abs(x-a)<.001 and abs(y-b)<.012 and abs(h-c)<.018
                   for (x,y,h),(a,b,c) in zip(coords,expected)),(key,coords,expected)
    else:
        coords=[(row['x'],row['top'],row['gain']) for row in layers]
        assert marks.setdefault(key,coords)==coords,(key,coords,marks[key])
print(len(placements),'scenes,',len(marks),'fixed group layouts')
