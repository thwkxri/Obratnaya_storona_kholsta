"""Remove unused image registrations/files after rebuilding. Reversible on disk.

Uses every parsed branch, ending and notebook action, not the subset traversed
by a browser smoke test. Composite source layers are archived outside game.
"""
import argparse, datetime, hashlib, json, re, subprocess
from pathlib import Path

HERE=Path(__file__).resolve().parent
DEV=HERE.parent
ROOT=DEV.parent
GAME=(ROOT/'game').resolve()
DSL=DEV/'story.dsl.txt'
MANIFEST=DEV/'build_manifest.json'
IMAGE_EXTENSIONS={'.png','.jpg','.jpeg','.webp','.gif','.avif','.bmp','.svg'}

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def parsed():
    subprocess.run(['node',str(DEV/'parse_story.cjs')],cwd=ROOT,check=True)
    return json.loads((DEV/'parsed_story.json').read_text('utf-8'))

def dictionaries(node):
    if isinstance(node,dict):
        yield node
        for value in node.values():yield from dictionaries(value)
    elif isinstance(node,list):
        for item in node:yield from dictionaries(item)

def refs(story):
    backgrounds=story['assets']['backgrounds'];characters=story['assets']['characters']
    bg_ids=set();char_pairs=set();paths=set()
    for action in dictionaries(story['scenes']):
        if action.get('type')=='bg':
            bg=action.get('bgId');src=action.get('src')
            if bg:
                data=backgrounds[bg];bg_ids.add(bg);paths.add(data['file'] if isinstance(data,dict) else data)
            elif src:paths.add(src)
        elif action.get('type')=='char' and action.get('charId'):
            cid,emotion=action['charId'],action['emotion'];src=action.get('src')
            if src:paths.add(src)
            else:
                assert emotion in characters[cid]['images'],action
                char_pairs.add((cid,emotion));paths.add(characters[cid]['images'][emotion])
    for rel in paths:
        target=(GAME/rel).resolve();assert target.is_relative_to(GAME) and target.is_file(),rel
    return bg_ids,char_pairs,paths

def trim_header(source,bg_ids,chars):
    header,body=source.split('\n[scene]\n',1);lines=[];section=''
    for line in header.split('\n'):
        if line.startswith('['):section=line
        if section=='[bg]':
            bg=re.match(r'^(\w+) file=',line)
            if bg and bg[1] not in bg_ids:continue
        elif section=='[char]':
            char=re.match(r'^(\w+) emotion=(\w+) file=',line)
            if char and (char[1],char[2]) not in chars:continue
        lines.append(line)
    return '\n'.join(lines)+'\n[scene]\n'+body

def main():
    cli=argparse.ArgumentParser();cli.add_argument('--apply',action='store_true');args=cli.parse_args()
    story=parsed();bg_ids,chars,used=refs(story)
    managed=[GAME/'assets/backgrounds',GAME/'assets/characters']
    retired=[]
    for base in managed:
        for f in base.rglob('*'):
            if not f.is_file() or f.suffix.lower() not in IMAGE_EXTENSIONS:continue
            assert f.resolve().is_relative_to(base.resolve()),f
            if f.relative_to(GAME).as_posix() not in used:retired.append(f)
    overview={'active_background_ids':len(bg_ids),'used_image_files':len(used),'active_character_states':len(chars),
              'retire_by_kind':{d.name:sum(f.is_relative_to(d) for f in retired) for d in managed},
              'retire_bytes':sum(f.stat().st_size for f in retired)}
    print(json.dumps(overview))
    if not args.apply:return
    stamp=datetime.datetime.now().astimezone().strftime('%Y%m%d_%H%M%S_%f')
    archive=(HERE/'retired_runtime_images'/stamp).resolve()
    assert archive.is_relative_to(HERE) and not archive.is_relative_to(GAME)
    archive.mkdir(parents=True)
    inputs={DSL:DSL.read_bytes(),GAME/'story.js':(GAME/'story.js').read_bytes(),MANIFEST:MANIFEST.read_bytes()}
    for path,data in inputs.items():(archive/(path.name+'.before')).write_bytes(data)
    source=DSL.read_text('utf-8');trimmed=trim_header(source,bg_ids,chars)
    escaped=trimmed.replace('\\','\\\\').replace('`','\\`').replace('${','\\${')
    manifest=json.loads(inputs[MANIFEST]);records=[];moved=[]
    try:
        DSL.write_text(trimmed,encoding='utf-8',newline='\n')
        (GAME/'story.js').write_text('window.STORY_TEXT = `\n'+escaped+'`;\n',encoding='utf-8',newline='\n')
        after=parsed()
        assert story['scenes']==after['scenes'], 'Scene actions changed during header cleanup'
        assert refs(after)==(bg_ids,chars,used)
        assert set(after['assets']['backgrounds'])==bg_ids
        assert {(cid,emo) for cid,info in after['assets']['characters'].items() for emo in info['images']}==chars
        for f in sorted(retired):
            relative=f.relative_to(GAME).as_posix();destination=(archive/relative).resolve()
            assert destination.is_relative_to(archive)
            destination.parent.mkdir(parents=True,exist_ok=True)
            records.append({'path':relative,'outside_game':destination.relative_to(ROOT).as_posix(),'sha256':digest(f)})
            f.replace(destination);moved.append((f,destination))
        index={r['path']:r for r in records}
        for item in manifest['characters']:
            p=item['destination'];item['runtime']=p in used
            if p in index:item['outside_game']=index[p]['outside_game']
            if not item['runtime']:
                assert (ROOT/item['outside_game']).is_file(),p
        manifest.update(active_backgrounds=len(bg_ids),active_background_ids=sorted(bg_ids),
                        registered_character_states=len(chars))
        MANIFEST.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        refs(after)
        for d in managed:
            assert all(f.relative_to(GAME).as_posix() in used for f in d.rglob('*') if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS)
        report={**overview,'archive':archive.relative_to(ROOT).as_posix(),'moved':records,
                'all_parsed_branch_actions_preserved':True,'remaining_managed_images':sorted(used)}
        (HERE/'runtime_image_cleanup.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print('Archived unused runtime images; all parsed scene actions preserved.')
    except BaseException:
        for f,destination in reversed(moved):destination.replace(f)
        for path,data in inputs.items():path.write_bytes(data)
        parsed()
        raise

if __name__=='__main__':main()
