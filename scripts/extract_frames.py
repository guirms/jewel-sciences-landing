"""Quebra os clipes do filme em quadros webp e gera o manifesto que o player lê.

Uso (a partir da raiz do projeto):
    python -I scripts/extract_frames.py [pasta_dos_clipes] [--gamma 0.78] [--mp4 saida.mp4]

Os clipes c1.mp4 … cN.mp4 são cenas encadeadas geradas com "primeiro quadro + último
quadro": o último quadro pedido de uma cena é o primeiro da seguinte. Na prática o Veo
só chega PERTO do último quadro (enquadramento, zoom e luz um pouco diferentes; às vezes
um objeto já saiu de quadro), e a cena seguinte começa na imagem exata e refaz um pedaço
do movimento — na emenda o filme pulava e "voltava no tempo" alguns quadros.

Por isso cada emenda é costurada assim:
1. procura-se, entre os últimos --junction quadros de uma cena e os primeiros --junction
   da seguinte, o par que mais se parece (menor diferença de pixels, com uma pequena
   penalidade por quadro descartado, para não cortar à toa);
2. o que vem depois desse quadro na primeira cena e antes dele na segunda é descartado;
3. os --dissolve quadros em volta do ponto de corte são uma fusão entre as duas cenas,
   que esconde a diferença de enquadramento que sobrou.
O índice do centro de cada emenda vira um "key" no manifesto, e é com eles que a página
amarra cada seção a um trecho do filme.

--gamma < 1 clareia sombras e meios-tons sem estourar os brilhos do dourado
(0.78 = "mais claro sem exagerar", escolhido comparando quadros-chave).

--first-clip-start N descarta os N primeiros quadros da primeira cena, para
quando o começo dela saiu com defeito (o filme passa a abrir no quadro N).
--last-clip-end N faz o mesmo no fim: a última cena termina no quadro N (exclusive). O Veo às
vezes "desmancha" o objeto nos últimos quadros (o frasco fica transparente), e é no último
quadro que o filme descansa.

--cut CENA:A,B,D tira de uma cena os quadros A até B-1 e põe no lugar D quadros de fusão do
quadro A-1 (parado) para os quadros B, B+1… em movimento; a cena segue de B+D. Serve para pular
um trecho com defeito no meio de uma cena (um respingo que não faz sentido) sem gastar outra
geração.

--out e --manifest geram um segundo filme sem mexer no primeiro (o vertical, para
celular): os quadros vão para outra pasta dentro de public/ e o manifesto aponta para ela.

--extra-key N acrescenta uma âncora no meio de uma cena, para um filme com menos cenas
do que a página tem seções (o vertical não tem a K1: a primeira cena dele cobre o hero
e "Detalhes premium").

--quality (padrão 80) é a qualidade do webp. O vertical usa 75: na tela do celular não
se nota, e o filme cai de ~41 para ~34 MB (o mesmo peso do horizontal).

--width W reduz os quadros para W pixels de largura (mantendo a proporção) antes de gravar:
os clipes ampliados para 1080p ficam mais nítidos, mas 1920 px por quadro pesa o dobro.

--zoom CENA:A,B,C,D:ESCALA aproxima a imagem de uma cena, ancorada no pé do quadro: sobe de 1
até ESCALA entre os quadros A e B, segura até C e volta a 1 em D. Serve para tirar de quadro
um defeito que fica só na borda de cima (o Veo às vezes põe um dedo encostando na tampa,
mesmo com "sem mãos" no pedido). Os números são quadros da própria cena.

--trim F corta a fração F de cada borda (0.008 = 0,8%) e devolve o quadro ao tamanho original.
As imagens-chave do Nano Banana (1376x768) são um pouco mais largas que 16:9, e o Veo completa
a diferença com 2 ou 3 linhas pretas em cima e embaixo (ou nas laterais, no vertical): na
página elas viravam um fio escuro na borda da tela.

--end-label spec.json reescreve as duas linhas miúdas do rótulo no último quadro (o quadro em
que o filme descansa, atrás do cartão de compra): em plano aberto o Veo embaralha texto
pequeno ("luminatidade"). O spec dá, em frações do quadro, o centro, o ângulo e o tamanho de
cada linha; as letras antigas são apagadas (filtro de mínimo: traço claro fino sobre fundo
escuro some) e o texto certo é desenhado por cima. --end-hold N acrescenta N quadros de fusão
do último quadro original para o corrigido, para a troca não aparecer como um salto.

--mp4 grava também um vídeo (24 fps, H.264, sem áudio) com exatamente os mesmos quadros,
para quem quer o filme fora da página. Com --mp4-only nada é gravado em public/ nem no
manifesto: serve para exportar o vídeo na resolução cheia dos clipes (sem --width). --debug-dir salva uma tira de quadros de cada
emenda, para conferir o corte a olho.
"""

import argparse
import json
import subprocess
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CLIPS = ROOT.parent.parent / "scopes" / "serum-ghk-cu-scroll-landing" / "clips"
OUT_DIR = ROOT / "public" / "frames"
MANIFEST = ROOT / "src" / "film-manifest.json"
QUALITY = 80
FPS = 24
TRIM_PENALTY = 0.05  # custo, em níveis de cinza, de cada quadro descartado na emenda


def smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def zoom_scale(i: int, ramp: tuple[int, int, int, int, float]) -> float:
    a, b, c, d, scale = ramp
    if i <= a or i >= d:
        return 1.0
    if i < b:
        return 1 + (scale - 1) * smooth((i - a) / max(1, b - a))
    if i <= c:
        return scale
    return 1 + (scale - 1) * smooth((d - i) / max(1, d - c))


def zoomed(image: Image.Image, scale: float) -> Image.Image:
    """Aproxima mantendo o pé e o centro horizontal do quadro: o que sai é a faixa de cima."""
    if scale <= 1.0005:
        return image
    w, h = image.size
    cw, ch = w / scale, h / scale
    box = ((w - cw) / 2, h - ch, (w + cw) / 2, h)
    return image.resize((w, h), Image.LANCZOS, box=box)


def trimmed(image: Image.Image, fraction: float) -> Image.Image:
    w, h = image.size
    dx, dy = w * fraction, h * fraction
    return image.resize((w, h), Image.LANCZOS, box=(dx, dy, w - dx, h - dy))


def cut(frames: list[Image.Image], spec: tuple[int, int, int]) -> list[Image.Image]:
    """Troca frames[a:b] por d quadros de fusão de frames[a-1] (parado) para frames[b:b+d]."""
    a, b, d = spec
    if not (0 < a < b and b + d <= len(frames)):
        raise SystemExit(f"--cut {a},{b},{d} fora da cena ({len(frames)} quadros)")
    held = frames[a - 1]
    fused = [blend(held, frames[b + t], (t + 1) / (d + 1)) for t in range(d)]
    return frames[:a] + fused + frames[b + d :]


def decode(path: Path, curve, width: int | None, ramp, trim: float, cut_spec=None) -> list[Image.Image]:
    with av.open(str(path)) as container:
        frames = [frame.to_image() for frame in container.decode(container.streams.video[0])]
    if cut_spec:
        frames = cut(frames, cut_spec)
    if trim:
        frames = [trimmed(image, trim) for image in frames]
    if ramp:
        frames = [zoomed(image, zoom_scale(i, ramp)) for i, image in enumerate(frames)]
    if width and frames and frames[0].width != width:
        height = round(width * frames[0].height / frames[0].width / 2) * 2
        frames = [image.resize((width, height), Image.LANCZOS) for image in frames]
    return [image.point(curve) for image in frames] if curve else frames


def thumb(image: Image.Image) -> np.ndarray:
    """Versão pequena em cinza, só para comparar quadros."""
    width = 160
    return np.asarray(image.convert("L").resize((width, max(1, round(width * image.height / image.width)))), dtype=np.float32)


def find_junction(tail: list[Image.Image], head: list[Image.Image]) -> tuple[int, int, float]:
    """(i, j, diferença): corta a primeira cena depois de tail[i] e a segunda antes de head[j]."""
    tails = [thumb(image) for image in tail]
    heads = [thumb(image) for image in head]
    best = None
    for i, a in enumerate(tails):
        dropped_tail = len(tails) - 1 - i
        for j, b in enumerate(heads):
            diff = float(np.abs(a - b).mean())
            cost = diff + TRIM_PENALTY * (dropped_tail + j)
            if best is None or cost < best[0]:
                best = (cost, i, j, diff)
    return best[1], best[2], best[3]


def blend(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    return Image.blend(a, b, t)


def save_strip(images: list[Image.Image], labels: list[str], path: Path) -> None:
    width = 180
    height = round(width * images[0].height / images[0].width)
    per_row = 12
    rows = -(-len(images) // per_row)
    sheet = Image.new("RGB", (width * per_row, height * rows), "black")
    for k, (image, label) in enumerate(zip(images, labels)):
        tile = image.resize((width, height))
        ImageDraw.Draw(tile).text((5, 5), label, fill="yellow")
        sheet.paste(tile, ((k % per_row) * width, (k // per_row) * height))
    sheet.save(path, quality=85)


def patch_label(image: Image.Image, spec: dict) -> Image.Image:
    """Apaga as linhas miúdas do rótulo e escreve o texto certo no lugar (ver --end-label)."""
    w, h = image.size
    angle = spec["angle"]
    size = spec["size"] * w
    font = ImageFont.truetype(spec["font"], round(size * 4))
    scale = 4

    # 1. texto novo, em 4x, girado e reduzido: uma camada por linha
    layers = []
    for line in spec["lines"]:
        box = font.getbbox(line["text"])
        tw, th = box[2] - box[0], box[3] - box[1]
        pad = round(size * scale)
        layer = Image.new("L", (tw + 2 * pad, th + 2 * pad), 0)
        ImageDraw.Draw(layer).text((pad - box[0], pad - box[1]), line["text"], font=font, fill=255)
        layer = layer.rotate(-angle, resample=Image.BICUBIC, expand=True)
        layer = layer.resize((max(1, layer.width // scale), max(1, layer.height // scale)), Image.LANCZOS)
        cx, cy = line["center"][0] * w, line["center"][1] * h
        layers.append((layer, round(cx - layer.width / 2), round(cy - layer.height / 2)))

    # 2. apaga o texto antigo: só na área (alargada) das linhas novas
    area = Image.new("L", (w, h), 0)
    for layer, x, y in layers:
        area.paste(255, (x, y), layer.point(lambda v: 255 if v > 8 else 0))
    grow = max(3, round(size * 1.3) | 1)
    area = area.filter(ImageFilter.MaxFilter(grow)).filter(ImageFilter.GaussianBlur(size * 0.35))
    kernel = max(3, round(size * 0.9) | 1)
    erased = image.filter(ImageFilter.MinFilter(kernel)).filter(ImageFilter.GaussianBlur(size * 0.25))
    out = Image.composite(erased, image, area)

    # 3. desenha o texto novo, um pouco macio como o resto do quadro
    ink = Image.new("RGB", (w, h), tuple(spec.get("color", (214, 214, 214))))
    alpha = Image.new("L", (w, h), 0)
    for layer, x, y in layers:
        alpha.paste(ImageChops.lighter(alpha.crop((x, y, x + layer.width, y + layer.height)), layer), (x, y))
    alpha = alpha.filter(ImageFilter.GaussianBlur(spec.get("soften", 0.35) * size / 13)).point(lambda v: round(v * spec.get("opacity", 0.9)))
    return Image.composite(ink, out, alpha)


class Mp4Writer:
    """Encoda os quadros num H.264 via o ffmpeg que vem com o imageio_ffmpeg."""

    def __init__(self, path: Path, size: tuple[int, int]):
        import imageio_ffmpeg

        path.parent.mkdir(parents=True, exist_ok=True)
        self.process = subprocess.Popen(
            [
                imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "-",
                "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-profile:v", "high",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(path),
            ],
            stdin=subprocess.PIPE,
        )

    def write(self, image: Image.Image) -> None:
        self.process.stdin.write(image.convert("RGB").tobytes())

    def close(self) -> None:
        self.process.stdin.close()
        if self.process.wait() != 0:
            raise SystemExit("ffmpeg falhou ao gravar o mp4")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("clips_dir", nargs="?", type=Path, default=DEFAULT_CLIPS)
    parser.add_argument("--gamma", type=float, default=1.0)
    parser.add_argument("--first-clip-start", type=int, default=0)
    parser.add_argument("--last-clip-end", type=int, help="a última cena termina neste quadro (exclusive)")
    parser.add_argument("--cut", action="append", default=[], metavar="CENA:A,B,D")
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--extra-key", type=int, action="append", default=[])
    parser.add_argument("--quality", type=int, default=QUALITY)
    parser.add_argument("--junction", type=int, default=48, help="quadros de cada lado onde procurar o corte")
    parser.add_argument("--dissolve", type=int, default=8, help="quadros de fusão em volta de cada corte")
    parser.add_argument("--width", type=int, help="largura final dos quadros (padrão: a do clipe)")
    parser.add_argument("--trim", type=float, default=0.0, help="fração cortada de cada borda")
    parser.add_argument("--zoom", action="append", default=[], metavar="CENA:A,B,C,D:ESCALA")
    parser.add_argument("--end-label", type=Path, help="spec JSON das linhas do rótulo no último quadro")
    parser.add_argument("--end-hold", type=int, default=10, help="quadros de fusão até o quadro corrigido")
    parser.add_argument("--mp4", type=Path)
    parser.add_argument("--mp4-only", action="store_true")
    parser.add_argument("--debug-dir", type=Path)
    args = parser.parse_args()

    clips = sorted(args.clips_dir.glob("c[0-9]*.mp4"), key=lambda p: int(p.stem[1:]))
    if not clips:
        parser.exit(1, f"nenhum clipe c*.mp4 em {args.clips_dir}\n")
    ramps = {}
    for spec in args.zoom:
        clip_number, points, scale = spec.split(":")
        a, b, c, d = (int(v) for v in points.split(","))
        ramps[int(clip_number)] = (a, b, c, d, float(scale))
    cuts = {}
    for spec in args.cut:
        clip_number, points = spec.split(":")
        a, b, d = (int(v) for v in points.split(","))
        cuts[int(clip_number)] = (a, b, d)
    curve = None
    if args.gamma != 1.0:
        curve = [round(255 * (i / 255) ** args.gamma) for i in range(256)] * 3

    out_dir = args.out.resolve()
    public = (ROOT / "public").resolve()
    if not out_dir.is_relative_to(public):
        parser.exit(1, f"--out precisa ficar dentro de {public}\n")
    if args.mp4_only and not args.mp4:
        parser.exit(1, "--mp4-only precisa de --mp4" + chr(10))
    if not args.mp4_only:
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.glob("f_*.webp"):
            old.unlink()
    if args.debug_dir:
        args.debug_dir.mkdir(parents=True, exist_ok=True)

    index = 0
    keys = [0]
    size = None
    mp4 = None

    def emit(image: Image.Image) -> None:
        nonlocal index, size, mp4
        size = image.size
        if args.mp4 and mp4 is None:
            mp4 = Mp4Writer(args.mp4, size)
        if not args.mp4_only:
            image.save(out_dir / f"f_{index:04d}.webp", "WEBP", quality=args.quality, method=4)
        if mp4:
            mp4.write(image)
        index += 1

    # A cauda da cena anterior fica pendente até a emenda com a seguinte ser decidida.
    pending: list[Image.Image] = []
    hold = args.junction + args.dissolve
    for n, clip in enumerate(clips):
        number = int(clip.stem[1:])
        frames = decode(clip, curve, args.width, ramps.get(number), args.trim, cuts.get(number))
        if n == len(clips) - 1 and args.last_clip_end:
            frames = frames[: args.last_clip_end]
        if n == 0:
            frames = frames[args.first_clip_start :]
        else:
            i, j, diff = find_junction(pending[-args.junction :], frames[: args.junction])
            i += len(pending) - args.junction  # índice em pending
            # Fusão centrada no corte, mantendo o alinhamento pending[i+1] <-> frames[j]. Ela
            # só pode usar quadros descartados (depois de i e antes de j): se sobrou pouco,
            # encolhe; sem nada descartado, vira corte seco.
            dropped_tail = len(pending) - 1 - i
            k = min(args.dissolve, dropped_tail + j)
            offset = max(-j, min(-(k // 2), dropped_tail - k))
            a0, b0 = i + 1 + offset, j + offset
            junction_index = index + a0 + k // 2
            for image in pending[:a0]:
                emit(image)
            for t in range(k):
                emit(blend(pending[a0 + t], frames[b0 + t], (t + 1) / (k + 1)))
            print(
                f"{clips[n - 1].name} -> {clip.name}: corta {dropped_tail} quadros do fim e {j} do começo "
                f"(diferença {diff:.1f}), fusão de {k} quadros; key {junction_index}"
            )
            if args.debug_dir:
                before = pending[max(0, a0 - 8) : a0]
                after = frames[b0 + k : b0 + k + 8]
                fused = [blend(pending[a0 + t], frames[b0 + t], (t + 1) / (k + 1)) for t in range(k)]
                labels = [f"{clips[n - 1].stem}" for _ in before] + [f"fusão {t + 1}/{k}" for t in range(k)] + [f"{clip.stem}" for _ in after]
                save_strip(before + fused + after, labels, args.debug_dir / f"junction-{clips[n - 1].stem}-{clip.stem}.jpg")
            keys.append(junction_index)
            frames = frames[b0 + k :]
        for image in frames[:-hold]:
            emit(image)
        pending = frames[-hold:]
    for image in pending:
        emit(image)
    if args.end_label:
        patched = patch_label(pending[-1], json.loads(args.end_label.read_text(encoding="utf-8")))
        for t in range(1, args.end_hold + 1):
            emit(blend(pending[-1], patched, t / args.end_hold))
    keys.append(index - 1)
    if mp4:
        mp4.close()

    if any(not 0 < k < index - 1 for k in args.extra_key):
        parser.exit(1, f"--extra-key precisa ficar entre 1 e {index - 2}\n")
    keys = sorted(set(keys + args.extra_key))

    if args.mp4_only:
        print(f"{index} quadros em {args.mp4} ({size[0]}x{size[1]}), keys {keys}")
        return

    manifest = {
        "count": index,
        "width": size[0],
        "height": size[1],
        "keys": keys,
        "path": out_dir.relative_to(public).as_posix() + "/f_",
        "ext": ".webp",
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    total = sum(p.stat().st_size for p in out_dir.glob("f_*.webp"))
    print(f"{index} quadros, {total / 1048576:.1f} MB, keys {keys}")


if __name__ == "__main__":
    main()
