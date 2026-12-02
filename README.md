# jewel-sciences-landing

Scroll-driven product landing for **Jewel Sciences Sérum Facial GHK-Cu** (30 ml): an AI-generated film split into
frames and drawn on a fixed `<canvas>` according to the scroll position. Same mould as the DIVINE landing
(`../../divine-landing`), new film. Planning notes, keyframes, clips and prompts live in
`../../scopes/serum-ghk-cu-scroll-landing/`.

## Run

```bash
npm install
npm run dev
```

Opens on http://localhost:5173 (the harness preview config `jewel-landing-dev` uses port 5181).

## Frames

`public/frames/f_0000.webp …`, `public/frames-portrait/…` and the two manifests in `src/` are generated from the clips:

```bash
npm run frames            # 16:9 film (desktop), from ../../scopes/…/clips-1080
npm run frames:portrait   # 9:16 film (phones), from ../../scopes/…/clips-vertical-1080
```

`scripts/extract_frames.py` reads `c1.mp4 … cN.mp4`, stitches the clips and writes the index of every seam as a
keyframe (`keys`). Needs Python with PyAV, Pillow, NumPy and imageio-ffmpeg. Options used here:

- `--trim 0.008` — the Nano Banana keyframes (1376×768) are slightly wider than 16:9 and Veo fills the difference with
  2–3 black lines at the top and bottom (left and right in the vertical film). They showed as a dark hairline at the
  edge of the screen, so 0.8% is cut from every edge.
- `--width` — the clips are Flow's 1080p upscale of a 720p generation; frames are stored a bit smaller to keep each
  film around 30 MB.
- `--zoom 2:6,20,44,64:1.07` (16:9 only) — in clip 2 a fingertip touches the cap at the very top of the frame for about
  half a second, despite "no hands" in the prompt. A 7% zoom anchored at the bottom of the frame takes it out of view
  while the camera is pulling back anyway.
- `--last-clip-end 179` (16:9 only) — in the last clip Veo turns the bottle transparent over its final frames, and the
  film rests on the last frame, so the clip ends at frame 179.
- `--cut 5:5,76,20` (9:16 only) — the vertical clip 5 has a splash with no cause between frames 5 and 75. The cut holds
  frame 4 and dissolves over 20 frames into frame 76 onwards, instead of paying for another generation.
- `--end-label scripts/end-label-*.json` — the label's fine print ("Ativo que auxilia na / luminosidade da pele") comes
  out scrambled at this size; the script redraws those two lines on a copy of the last frame and appends `--end-hold`
  (10) frames dissolving into it, with the angle, size and centres measured on that frame. Re-measure when the last
  clip changes.
- `--mp4 path` also writes the same frames as a silent 24 fps H.264 video (into `../../scopes/…/export/`), so the
  standalone videos and the page always share one sequence.
- `--debug-dir` saves a strip of every seam to check by eye.

**Seams.** Veo only lands *near* the requested last frame and the next clip replays part of the motion, so for each
seam the script searches the last/first `--junction` frames (48) for the most similar pair, drops what lies beyond it
and dissolves `--dissolve` frames (8) around the cut. Never cut on the keyframe image.

**Liquid serum (02/12/2026).** The first film showed the serum as a thick gel on the floor in clips 4 and 5; the real
product is thinner, and the gel looked off. Both clips were regenerated in each orientation from new keyframes with a
thin puddle (Veo 3.1 Lite, first + last frame, then Flow's 1080p upscale). The gel clips are kept next to the new ones
in `../../scopes/…/clips-1080/gel-2026-11-27/` and `clips-vertical-1080/gel-2026-11-27/`; prompts and rejected takes
are in the scope notes.

## How the scroll maps to the film

- Every scene in `index.html` has `data-key="k"`: when its top reaches the top of the viewport, the film is at
  keyframe `k`. Between two scenes the frame advances linearly, so a scene's height sets the pace of the next stretch
  of film (`.scene` = 170svh, `.scene.tall` = 220svh — the slow-motion drop).
- `.stage` is sticky, so a scene's text stays on screen while its part of the film plays.
- Scenes: hero K0 (closed bottle) → O frasco K1 (close-up) → O ativo K2 (dropper out, drop forming) → Textura K3 (the
  bead on the floor) → Como usar K4 (the serum spread into a thin puddle) → Comprar K5 (flat lay, rest frame).
- Screens taller than wide (`max-aspect-ratio: 85/100`, the same cut as the phone layout in the CSS) load the vertical
  film; the rest load the horizontal one. The choice is made once, on load.
- `LANDSCAPE_FOCUS` / `PORTRAIT_FOCUS` in `src/main.js` are the product's horizontal centre in each keyframe, measured on
  the frames; when the screen crops the sides of the frame the player keeps the product in view.
- Phones put the text at the bottom. The vertical keyframes were composed with the product in the upper half, so most
  scenes need no lift; `PORTRAIT_LIFT` raises the frame a little under the two tallest text blocks ("Como usar" and the
  buy card), and `heroLift()` raises the hero only if the bottle (measured in `PORTRAIT_BOTTLE`) would still sit behind
  the text, capped where the dropper would hit the nav. On phones every `.col` has a pearl veil behind it that travels
  with the text.
- The canvas buffer and the scene anchors are measured again whenever the canvas box changes (a `ResizeObserver`), not
  only on `resize`: Safari runs `type="module"` scripts without waiting for the stylesheet
  ([WebKit 261655](https://bugs.webkit.org/show_bug.cgi?id=261655)), and the first measurement can see the default
  300×150 canvas.
- In dev only, `window.__film.go("uso")` scrolls to a section and steps the loop until the film reaches its frame —
  handy in a preview pane that is not visible (rAF frozen).

## Deploy

GitHub Pages, via `.github/workflows/deploy.yml`: every push to `main` builds with Vite and publishes `dist/` at
**https://serumfacial.vonsher.com.br/** — a `CNAME serumfacial → guirms.github.io` record in the `vonsher.com.br` zone
(Hostinger) plus the custom domain in the repo's Pages settings (`public/CNAME` documents it; workflow builds read the
setting, not the file). `base: "./"` in `vite.config.js` keeps every path relative, so the same build works in a
subfolder or at a domain root.

## Checkout

Buy buttons go to the Naxe checkout (`src/checkout.js`): `https://checkout.naxe.com.br/checkout?offers=Jdgx8s-N`,
where `N` is the quantity. The hero button takes 1 unit; the buy card has a 1–5 quantity selector. Campaign params
(`utm_*`, `gclid`, `fbclid`) and `affiliate` on the landing URL are forwarded, so the checkout records the sale's origin
and credits affiliates. The price on the page (R$ 119,90) is static copy — the checkout/API is the source of truth for
what is charged; update the page when the offer price changes (hero button, buy card, `og:description`).

## Look (redesign of 01/12/2026)

The first version (pearl + Cormorant serif) was judged too plain and delicate by the client's side; the redesign takes
the colours of the client's own campaign art (deep petrol blue, the serum's aqua glow, the logo's gold) and stays on the
same film:

- Type (since 02/12/2026): **Tenor Sans** 400 for titles, numbers and prices and **Manrope** 400/500 for text — a
  second reviewer found the first redesign's Unbounded 900 too heavy; the choice came from a catalog of six fine faces
  (see the scope notes). No bold anywhere: labels and buttons are 500 and `font-synthesis: none` stops the browser from
  faking weights the files don't have. Fonts are self-hosted in `public/fonts/` as **static** files (Manrope weights
  cut from the Google Fonts variable font with fontTools `instancer`): Playwright's WebKit build ignored variation axes,
  so nothing on the page relies on variable-font support. OFL notes in `public/fonts/LICENSE.md`. Tenor Sans has no
  `✦` or `−`; those fall back to the text font.
- Strong blocks over the light film: dark nav pill with the brand wordmark, a dark brand band (`.manifesto`) with an aqua
  marquee and the client's three campaign images (`public/campaign/`, 4:5 crops of the catalog art), a dark buy card with
  an aqua button and a dark footer with the full logo.
- The band works like DIVINE's notes band: `data-key="3"` repeats the next scene's key, so the film holds K3 under it.
  On phones the three images become a swipe carousel (`scroll-snap`).
- `#film` gets `filter: saturate(1.22)` for a stronger blue/aqua without touching the whites (so the pearl still matches
  the page background).
- Brand files in `public/brand/` come from the client's logo PDF (`page.get_svg_image()` in PyMuPDF): the gold drop is a
  raster clipped by a path in the PDF, redrawn here as the same path with a gold gradient.

## Icons

`public/favicon.svg` is the tab icon (the brand's gold drop on the bottle's black); `favicon.ico` (32 + 16 px) and
`apple-touch-icon.png` (180 px) are drawn with the same geometry by a short Pillow script (see the scope notes).
`public/og-image.jpg` (1200×630) is a crop of the film's last frame.

## Copy

All text is pt-BR and lives in `index.html`. Claims are limited to what the label says ("ativo que auxilia na
luminosidade da pele") plus the catalog tagline; the texture and how-to-use lines still need the owner's confirmation
against the back label.
