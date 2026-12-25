"""How the voice sounds in the program itself: whole phrases put together of the recorded pieces, as voice.js does it, on a page
with buttons: python scripts/voice/sample.py [the pack] [the page.html]. Nothing is played here.
--kept: from the pieces recorded so far, before the pack is ready."""
import base64, json, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.stdout.reconfigure(encoding='utf-8')
KEPT = '--kept' in sys.argv; args = [a for a in sys.argv[1:] if a != '--kept']
PACK = Path(args[0]) if args else ROOT / 'site/voice/ladoga-1.bin'; OUT = Path(args[1]) if len(args) > 1 else ROOT / 'voice_sample.html'
T = [('Начало пути', 'Ведём к точке. 1 километр 200 метров'), ('Поворот', 'Через 60 метров налево'), ('По дороге', 'До точки 200 метров, чуть правее'), ('На месте', 'Вы на месте'),
     ('Мелко впереди', 'Внимание! Впереди мелко: полтора метра, через 150 метров. След левее, 40 метров'), ('Опасное место', 'Внимание! Впереди Банка Железница, глубина 1 метр, 400 метров'), ('Мелко под лодкой', 'Под лодкой мелко: меньше полуметра'),
     ('Человек за бортом', 'Человек за бортом! Место отмечено. Ведём назад'), ('До человека', 'До человека 60 метров, сзади, разворачивайтесь'),
     ('Сторож на льду', 'Сторож включён: скажу, если лёд понесёт'), ('Лёд движется', 'Внимание! Похоже, лёд движется. Место сдвинулось на 120 метров к северо-западу. Если вы на льду, звоните 112'),
     ('Опасный лёд', 'Осторожно, опасный лёд. Леднево: отрывы льдин, провалы под лёд, промоины'), ('Запрет', 'Здесь ловить нельзя. Нижне-Свирский заповедник: лов запрещён круглый год, находиться без разрешения заповедника нельзя'),
     ('Пропал GPS', 'Пропал сигнал GPS. Держите телефон перед собой: веду примерно, по шагам и компасу'), ('GPS вернулся', 'GPS снова есть'),
     ('Обратно по следу', 'Вы левее трека на 40 метров. Возьмите правее'), ('Телефон был заблокирован', 'Телефон был заблокирован 21 минуту: сторож в это время не следил. Сверьтесь с берегом')]
# the names of the places: only a person from there knows how they are said
NAMES = [('Банки и рифы', ['Впереди Банка Северная Торпакова', 'Впереди Банка Астречье', 'Впереди Банка Сухская', 'Впереди Риф у мыса Лиговский', 'Впереди Риф к северу от мыса Шурягский Нос', 'Впереди Мель севернее острова Кареджи']),
         ('Мысы и камни', ['Впереди Остатки затонувших судов у мыса Морьин Нос', 'Впереди Каменистая отмель с банками у мыса Габанов', 'Впереди Каменистая гряда напротив мыса Сафоша', 'Впереди Пичин Камень']),
         ('Посёлки', ['Леднево: трещины', 'Кобона: трещины', 'Коккорево: отрывы льдин', 'Креницы — Новая Ладога: трещины', 'Нижняя Шальдиха: трещины', 'Сторожно: трещины', 'Назия: трещины', 'Дубно: трещины', 'Кириково: трещины', 'Свирица: трещины', 'мыс Княжой: трещины'])]
def node(js, data): return json.loads(subprocess.run(['node', '-e', js, str(ROOT / 'site/voice.js'), str(ROOT / 'scripts/voice/phrases.js')], input=json.dumps(data).encode('utf-8'), capture_output=True, check=True).stdout.decode('utf-8'))
if KEPT:
    import hashlib, re
    src = (ROOT / 'scripts/voice/record.py').read_text(encoding='utf-8'); g = {'json': json, 'subprocess': subprocess, 're': re, 'sys': sys, 'ROOT': ROOT}
    exec(src[src.index('P = json.loads'):src.index('CHECK = ')], g)  # the same words with the same stresses
    idx = {}; [idx.setdefault(p['k'], {}).__setitem__(p['v'], i) for i, p in enumerate(g['P'])]
    keep = Path.home() / '.cache/ladoga-voice/v4_xenia-48k-80ms'; clip = lambda i: (keep / (hashlib.md5(g['texts'][i].encode('utf-8')).hexdigest() + '.mp3')).read_bytes()
else:
    b = PACK.read_bytes(); n = struct.unpack('<I', b[:4])[0]; head = json.loads(b[4:4 + n]); idx = head['idx']
    clip = lambda i: b[4 + n + head['clips'][i][0]:4 + n + sum(head['clips'][i])]
plans = node("const V=require(process.argv[1]),x=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(x.t.map(t=>V.plan(t,x.idx))))", {'t': [t for _, t in T] + [t for _, l in NAMES for t in l], 'idx': idx})
# of the names only the name itself: without «Впереди» and what is wrong with the ice there
flat = iter(plans[len(T):]); rows_n = [(name, '; '.join(t.replace('Впереди ', '').split(':')[0] for t in l), sum(([{**q, 'gap': .45} for q in next(flat)[:1]] for _ in l), [])) for name, l in NAMES]
def one(x):
    (name, text), p = x; pcm = b''
    for q in p: pcm += subprocess.run(['ffmpeg', '-v', 'error', '-i', '-', '-f', 's16le', '-ar', '32000', '-ac', '1', '-'], input=clip(q['c']), capture_output=True, check=True).stdout + b'\0\0' * int(32000 * q['gap'])
    m = subprocess.run(['ffmpeg', '-v', 'error', '-f', 's16le', '-ar', '32000', '-ac', '1', '-i', '-', '-b:a', '64k', '-f', 'mp3', '-'], input=pcm, capture_output=True, check=True).stdout
    return f'<div class="r"><button aria-label="Слушать: {name}" data-a="data:audio/mpeg;base64,{base64.b64encode(m).decode()}">▶</button><div><b>{name}</b><p>{text}</p></div></div>', len(pcm) / 64000
with ThreadPoolExecutor(3) as ex: rows = list(ex.map(one, [*zip(T, plans), *[((n, t), p) for n, t, p in rows_n]]))
OUT.write_text('''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Голос «Ладоги»</title><style>
body{margin:0;background:#eaf1f5;color:#12303f;font:19px/1.45 system-ui,sans-serif}main{max-width:820px;margin:0 auto;padding:28px 18px 60px}h1{font-size:30px;margin:0 0 6px}h2{margin:34px 0 0}.r{display:flex;gap:16px;align-items:center;background:#fff;border-radius:14px;padding:14px 18px;margin:12px 0}
.r p{margin:2px 0 0;color:#46606d}button{flex:none;width:62px;height:62px;border:0;border-radius:50%;background:#0f5c7d;color:#fff;font-size:22px;cursor:pointer}button.on{background:#b4461f}</style></head><body><main><h1>Голос «Ладоги»</h1><p>Так программа будет говорить на воде и на льду. Нажмите на кнопку слева, повторное нажатие останавливает.</p>'''
    + ''.join(r for r, _ in rows[:len(T)]) + '<h2>Названия мест</h2><p>Послушайте, верно ли стоят ударения.</p>' + ''.join(r for r, _ in rows[len(T):]) + '''</main><script>
let a=null,b=null;const off=()=>{if(a)a.pause();if(b){b.textContent='▶';b.classList.remove('on')}a=b=null};document.querySelectorAll('button').forEach(x=>x.onclick=()=>{const same=x===b;off();if(same)return;b=x;x.textContent='■';x.classList.add('on');a=new Audio(x.dataset.a);a.onended=off;a.play()});
</script></body></html>''', encoding='utf-8')
print(OUT, round(OUT.stat().st_size / 1e6, 1), 'MB, pieces', [len(p) for p in plans], 'seconds', [round(s, 1) for _, s in rows])
