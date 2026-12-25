"""Record the voice of «Ладога»: python scripts/voice/record.py v4_xenia [out.bin] [--check]
The method and the voice («Ксения», chosen by the owner 26.12.2026) are of «Ау» (scripts/golos/zapisat.py). The phrases come from
the code (phrases.js); the Silero models are on this computer already; nothing is played aloud. The file: the length of the head
(4 bytes), the head {idx: words → {e, m}, clips: [place, length]}, then the mp3 pieces. --check — recognise what was recorded and
compare the words. An unknown word stops the work: its stress goes into stress.txt («+» before the vowel). A new recording after a
release — a new file name (-1 → -2), or people keep the old one. Voices of the v4 model are for free programs only."""
import hashlib, json, os, re, struct, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, torch
ROOT = Path(__file__).resolve().parents[2]; os.environ.setdefault('HF_HUB_OFFLINE', '1')
args = [a for a in sys.argv[1:] if not a.startswith('--')]; NAME = args[0]; OUT = Path(args[1]) if len(args) > 1 else ROOT / 'site/voice/ladoga-1.bin'
VER, SPEAKER = NAME.split('_', 1); SR = 48000; RATE = '48k'
MODELS = Path.home() / '.cache/torch/hub/snakers4_silero-models_master/src/silero/model'
P = json.loads(subprocess.run(['node', str(ROOT / 'scripts/voice/phrases.js')], capture_output=True, check=True).stdout.decode('utf-8'))
ACC = {w.replace('+', ''): w for w in (ROOT / 'scripts/voice/stress.txt').read_text(encoding='utf-8').split()}
VOW = 'аеёиоуыэюя'; wrong = [w for w in ACC.values() if '+' in w and not re.fullmatch(r'[а-я-]*\+[аеёиоуыэюя][а-яё-]*', w)]  # «+» — только перед одной гласной
if wrong: sys.exit('ударение не на гласной: ' + ' '.join(wrong))
CLITIC = {'а', 'и', 'в', 'на', 'до', 'от', 'к', 'с', 'по', 'за', 'из', 'о', 'у', 'не', 'но', 'же', 'бы', 'под', 'со', 'без'}; missing = set()
def stress(m):
    w = m.group(0); l = w.lower()
    if '-' in l and l not in ACC: return re.sub(r'[а-яё]+', stress, w, flags=re.I)
    if l in ACC: a = ACC[l]
    elif 'ё' in l: a = l
    elif l in CLITIC: return w
    elif sum(c in VOW for c in l) == 1: a = re.sub(f'([{VOW}])', r'+\1', l)
    else: missing.add(l); return w
    if 'ё' in a and '+' not in a: a = a.replace('ё', '+ё')
    return a if w[0].islower() else (a[0].upper() + a[1:] if a[0] != '+' else '+' + a[1].upper() + a[2:])
texts = [re.sub(r'[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*', stress, p['t']) for p in P]
if missing: sys.exit('no stress in scripts/voice/stress.txt: ' + ' '.join(sorted(missing)))
CHECK = '--check' in sys.argv; WORKERS, THREADS = int(os.environ.get('W', 3)), int(os.environ.get('T', 2)); sys.stdout.reconfigure(encoding='utf-8')
KEEP = Path.home() / '.cache/ladoga-voice' / f'{NAME}-{RATE}-80ms'  # записанное раньше: поправили фразу — пишется только она
def kept(i): return KEEP / (hashlib.md5(texts[i].encode('utf-8')).hexdigest() + '.mp3')
def trim(a):  # тишина по краям — долой, мягкий край; громкость — ровная, но короткое слово не выкрикивается (правка не больше четверти)
    a = np.asarray(a, dtype=np.float32); w = int(SR * .01); e = np.sqrt(np.convolve(a * a, np.ones(w) / w, 'same')); on = np.nonzero(e > max(.004, e.max() * .03))[0]
    if len(on): a = a[max(0, on[0] - int(SR * .08)):on[-1] + int(SR * .06)].copy()  # 80 ms before the voice: with 25 the quiet «в» of «Впереди» was cut off
    r = np.sqrt(np.mean(a[np.abs(a) > .01] ** 2)) if (np.abs(a) > .01).any() else 1
    a *= min(min(1.25, max(.8, .147 / r)), .95 / max(1e-6, np.abs(a).max())); f = int(SR * .008); a[:f] *= np.linspace(0, 1, f); a[-f:] *= np.linspace(1, 0, f); return a
def mp3(a): return subprocess.run(['ffmpeg', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', '-ar', '32000', '-b:a', RATE, '-write_xing', '1', '-f', 'mp3', '-'], input=a.astype(np.float32).tobytes(), capture_output=True, check=True).stdout
# Two stages, each with its own processes: both models at once in every process took twice the memory. What is recorded and
# what is recognised stays in KEEP: stopped half way, it goes on from there; a mended phrase costs only itself.
def put(f, b): f.parent.mkdir(parents=True, exist_ok=True); t = f.with_suffix(f'.{os.getpid()}.part'); t.write_bytes(b); t.replace(f)
def heard(i): return kept(i).with_suffix('.txt')
def work(part):
    torch.set_num_threads(THREADS)
    model = torch.package.PackageImporter(open(MODELS / ('v4_ru.pt' if VER == 'v4' else 'v5_cis_base.pt'), 'rb')).load_pickle('tts_models', 'model'); model.to(torch.device('cpu'))
    for i in part: put(kept(i), mp3(trim(model.apply_tts(text=texts[i], speaker=SPEAKER, sample_rate=SR).numpy())))
def hear(part):  # the mp3 itself is listened to, not the sound before it
    import onnx_asr, onnxruntime as ort
    so = ort.SessionOptions(); so.intra_op_num_threads = THREADS; asr = onnx_asr.load_model('gigaam-v3-e2e-rnnt', quantization='int8', sess_options=so, providers=['CPUExecutionProvider'])
    for i in part:
        a = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', str(kept(i)), '-f', 'f32le', '-ar', '16000', '-ac', '1', '-'], capture_output=True, check=True).stdout, np.float32)
        q = np.zeros(3200, np.float32); put(heard(i), asr.recognize(np.concatenate([q, a, q]), sample_rate=16000).encode('utf-8'))
def share(f, todo, what):  # small lots, so that no process ends long before the others
    if not todo: return
    t = time.time(); lots = [todo[k:k + 25] for k in range(0, len(todo), 25)]; mine = [lots[k::WORKERS] for k in range(WORKERS)]
    with ProcessPoolExecutor(WORKERS) as ex: list(ex.map(f, [[i for lot in m for i in lot] for m in mine if m]))
    print(f'{what}: {len(todo)}, {time.time() - t:.0f} s', flush=True)
def main():
    t0 = time.time(); order = sorted(range(len(P)), key=lambda i: -len(P[i]['t']))
    if '--first' in sys.argv: first = json.loads(Path(sys.argv[sys.argv.index('--first') + 1]).read_text(encoding='utf-8')); order = [i for i in order if P[i]['k'] in first]
    share(work, [i for i in order if not kept(i).exists()], 'recorded')
    if '--first' in sys.argv: return
    if CHECK: share(hear, [i for i in order if len(P[i]['k'].split()) >= 2 and not heard(i).exists()], 'recognised')
    done = []
    for i in range(len(P)): b = kept(i).read_bytes(); done.append((i, len(b) * 8 // int(RATE[:-1]) * SR // 1000, b, heard(i).read_text(encoding='utf-8') if CHECK and heard(i).exists() else None))
    idx, at, table = {}, 0, []
    for (i, _, b, _), p in zip(done, P): idx.setdefault(p['k'], {})[p['v']] = i; table.append([at, len(b)]); at += len(b)
    head = json.dumps({'voice': NAME, 'idx': idx, 'clips': table}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    OUT.parent.mkdir(parents=True, exist_ok=True); OUT.write_bytes(struct.pack('<I', len(head)) + head + b''.join(x[2] for x in done))
    print(f'{NAME}: {len(P)} кусков, {sum(x[1] for x in done) / SR / 60:.1f} мин речи, {OUT.stat().st_size / 1e6:.1f} МБ, за {time.time() - t0:.0f} с → {OUT}', flush=True)
    if CHECK:  # цифры распознавателя («720 м», «на 8:00») — в слова той же рукой, что и в Ау
        pairs = [[P[i]['t'], got] for i, _, _, got in done if got is not None]
        js = "const V=require(process.argv[1]),n=(s)=>V.sentences(s.replace(/(\\d+):00/g,'$1 часов')).map(x=>x.w.join('')).join('').replace(/час(а|ов)?/g,'час');const p=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(p.filter(([a,b])=>n(a)!==n(b))))"
        bad = json.loads(subprocess.run(['node', '-e', js, str(ROOT / 'site/voice.js')], input=json.dumps(pairs).encode('utf-8'), capture_output=True, check=True).stdout.decode('utf-8'))
        ask = [p for p in pairs if '?' in p[1] and '?' not in p[0]]; print('звучит вопросом:', len(ask)); [print('  ?', a, '→', b) for a, b in ask]
        print(f'распознано слово в слово {len(pairs) - len(bad)} из {len(pairs)}, за {time.time() - t0:.0f} с'); [print('  ', a, '→', b) for a, b in bad]
if __name__ == '__main__': main()
