"""Typeset the notebook and object inserts on the painted scenery."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

DEV = Path(__file__).parent
ART = DEV / 'december_art'
BACKGROUNDS = DEV.parent / 'game/assets/backgrounds'
SOURCES = {
    'found':'Осмотр ниши','claim':'Записанное объяснение','album_hearsay':'Рассказ Никиты',
    'book_checked':'Альбом и вечерняя запись','handover':'Слова Тамары','denial':'Ответ Аркадия',
    'bundle':'Слова Никиты','cover_match':'Ткань и фотография','key_seen':'Личный осмотр',
    'photo_seen':'Снимок Софьи','note_checked':'Фрагменты письма','chest_checked':'Личный осмотр',
    'dust_seen':'Личное наблюдение','time_anchor':'Часы Ильи','vera_seen':'Личная встреча',
    'buyer_checked':'Ответ покупателя','restoration_checked':'Письмо мастерской','tamara_route':'Слова Тамары',
    'vera_route':'Осмотр холла','door_view':'Осмотр порога','niche_access':'Осмотр шкафа','cloth_scrap':'Осмотр лоскута',
}

def put(draw, x, y, width, text, size, colour='#34281f', bold=False):
    candidates = ['georgiab.ttf','DejaVuSerif-Bold.ttf'] if bold else ['georgia.ttf','DejaVuSerif.ttf']
    for name in candidates:
        try:
            font = ImageFont.truetype(name,size)
            break
        except OSError:
            continue
    else:
        raise RuntimeError('Install Georgia or DejaVu Serif for Cyrillic typesetting')
    words = text.split()
    # Keep long words on their own leaf. Scale the whole heading uniformly.
    while any(draw.textlength(word, font=font) > width for word in words):
        size -= 1
        if size < 19:
            raise ValueError(f'Cannot fit readable text in {width}px: {text}')
        font = font.font_variant(size=size)
    line = ''
    for word in words:
        trial = (line+' '+word).strip()
        if line and draw.textlength(trial,font=font)>width:
            draw.text((x,y),line,font=font,fill=colour)
            y += int(size*1.35)
            line = word
        else:
            line = trial
    draw.text((x,y),line,font=font,fill=colour)
    return y+int(size*1.35)

def generate(cards):
    base = Image.open(ART/'book.png').convert('RGB').resize((760,1350),Image.Resampling.LANCZOS)
    for i,(key,guard,title,detail) in enumerate([('index','','Блокнот Ильи','Выберите закладку внизу разворота.'),*cards]):
        page=base.copy()
        draw=ImageDraw.Draw(page)
        put(draw,104,298,238,'БЛОКНОТ ИЛЬИ',19,'#705a49')
        y=put(draw,104,374,244,title,32,bold=True)
        if i:
            put(draw,104,y+48,244,'Источник',23,'#875748')
            put(draw,104,y+91,244,SOURCES[key],28)
        put(draw,403,301,248,'ПОЛЕВЫЕ ЗАПИСИ',20,'#705a49')
        if i:
            put(draw,403,379,249,detail,27)
        else:
            for j,(label,colour) in enumerate([('Предметы и следы','#795642'),('Показания и документы','#36545a'),('Ночь и маршруты','#654153')]):
                y=382+119*j
                draw.rectangle((407,y+4,418,y+60),fill=colour)
                put(draw,432,y,220,label,29,colour)
        page.save(BACKGROUNDS/f'BG{100+i}.png')
        if i:
            draw.rectangle((105,806,652,858),fill='#74413a')
            put(draw,125,813,513,'Отмечено для предъявления',26,'#fff9ed')
            page.save(BACKGROUNDS/f'BG{150+i}.png')
    page=Image.open(ART/'chron.png').resize((760,1350))
    draw=ImageDraw.Draw(page)
    put(draw,134,281,510,'Хронология',49,bold=True)
    y=382
    for time,event,source in [('22:10','Альбом у меня в комнате.','Илья · запись по часам'),('Утро','На стене осталось пустое место.','Илья · осмотр галереи')]:
        y=put(draw,129,y,508,time,39,'#874935',True)+6
        y=put(draw,129,y,500,event,35)+6
        y=put(draw,129,y,514,source,25)+63
    page.save(BACKGROUNDS/'BG72.png')
    generate_plan()


def generate_plan():
    page = Image.open(ART/'plan_unlabelled.png').convert('RGB').resize((760,1350), Image.Resampling.LANCZOS)
    page.save(BACKGROUNDS/'BG77.png')

if __name__=='__main__':
    from build_prototype import CARDS
    generate(CARDS)
