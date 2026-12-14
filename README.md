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

**https://jewelscosmetics.com.br/** — S3 + CloudFront in the Naxe AWS account (`us-east-1`), the same setup as the
Naxe landing (`app.naxe.com.br`). Every push to `main` runs `.github/workflows/deploy.yml`:

- **`aws` job** — builds with Vite and runs `scripts/deploy.sh`, which uploads `dist/` to the private bucket
  `jewelscosmetics.com.br` and invalidates distribution `E25ABOJU5MN274` (`d3vdco23e28sdi.cloudfront.net`). No AWS key
  is stored in GitHub: the job trades GitHub's OIDC token for the role `jewelscosmetics-deploy`, which only trusts
  this repo's `production` environment (the environment only accepts deployments from `main`) and can only write to
  this bucket and invalidate this distribution. The repo uses GitHub's immutable OIDC subject, so the trusted `sub` is
  `repo:guirms@85650237/jewel-sciences-landing@1474955012:environment:production` (owner and repo IDs, not just names;
  `gh api repos/guirms/jewel-sciences-landing/actions/oidc/customization/sub` shows the prefix). Renaming the
  environment or dropping it from the job breaks the trust.
- **`pages-redirect` job** — the site lived on GitHub Pages (`guirms.github.io/jewel-sciences-landing`) from 27/11 to
  04/12/2026 and that link was shared, so Pages now serves only `redirect/index.html` (also as `404.html`), which sends
  visitors to the domain with their query string (UTMs, affiliate).

`scripts/deploy.sh` sets the Content-Type by extension (the response headers policy sends `nosniff`, and the CLI's
guesses are not reliable on every OS) and fails if `dist/` has an extension it doesn't know. Cache: Vite's hashed
`assets/` are `immutable` and go first; frames, fonts and images get one hour (they have no hash in the name, so a
visitor who comes back within the hour after a new film may see old and new frames mixed); `index.html` is `no-cache`
and goes last; objects no longer in `dist/` are deleted, except old `assets/`. Manual deploy, with credentials for the
Naxe account in the environment: `S3_BUCKET=jewelscosmetics.com.br DISTRIBUTION_ID=E25ABOJU5MN274 sh scripts/deploy.sh`.

The rest of the setup was made by hand with the AWS CLI (commands and IDs in `../../scopes/…/aws/`):

- DNS: the domain is registered at Registro.br with its name servers pointing to a Route 53 hosted zone
  (`Z07623983AEO7UZOTFODL`, US$ 0.50/month); apex and `www` are `A`/`AAAA` alias records to the distribution.
- Certificate: ACM in `us-east-1` for the apex and `www`, validated by DNS (renews by itself while the validation
  CNAMEs stay in the zone).
- The distribution reads the bucket through Origin Access Control (the bucket is not public), uses the managed
  `CachingOptimized` and `SecurityHeadersPolicy` policies, `PriceClass_All` (so Brazil is served from São Paulo/Rio) and
  answers unknown paths with the page itself and status 404. A CloudFront Function (`jewelscosmetics-www-redirect`)
  sends `www` to the apex with a 301, keeping the query string.
- Cost: the film is ~900 files and ~22 MB per visit, so requests dominate. The account's always-free CloudFront tier
  (1 TB and 10 million requests a month) is shared with the Naxe panel, checkout and landing; past it, South America
  costs about US$ 0.022 per 10,000 requests plus about US$ 0.11/GB, roughly US$ 4–5 per 1,000 full visits.

`base: "./"` in `vite.config.js` keeps every path relative, so the same build works in a subfolder or at a domain root.

## Checkout

Buy buttons go to the Naxe checkout (`src/checkout.js`): `https://checkout.naxe.com.br/checkout?offers=ywhoEl-N`,
where `N` is the quantity. The hero button takes 1 unit; the buy card has a 1–5 quantity selector. Campaign params
(`utm_*`, `gclid`, `fbclid`) and `affiliate` on the landing URL are forwarded, so the checkout records the sale's origin
and credits affiliates.

### Live price and name (since 14/12/2026)

The price and the product name come from the Naxe API when the page opens (`src/offer.js`): the anonymous
`GET https://api-naxe-production-ed29da775ae2.herokuapp.com/Client/PublicOffer/<OFFER_CODE>` returns
`{ productName, price }` for an active, standard, non-deleted offer, with any-origin CORS (GET only) and a 60 s cache.
So a price change in the Naxe panel shows up here without republishing. Elements with `data-offer-price` get the price
(`R$ 289,90`), elements with `data-offer-name` the product name. `<html data-offer>` is `loading` → `ready` or
`unavailable`: while loading the card shows an animated placeholder; if the call fails (or takes over 8 s) the price is
hidden — never a possibly stale number — and the buttons still go to the checkout, which shows the real value. The name
keeps a fallback text in the HTML. `og:description` has no price on purpose: link previews don't run JS.

Before 14/12 the price was static copy (R$ 279,90) and went stale when the offer changed to R$ 289,90 on 11/12.

## Gift (since 14/12/2026)

The store ships a derma roller (540 microneedles, in its own case) with every order. It has its own light band between
"Como usar" and the buy card (`#brinde`, an opaque band like the brand manifesto: its `data-key="5"` repeats the buy
card's key, so the film holds still while it passes) and a line in the buy card. The art
(`public/campaign/brinde-derma-roller.webp`) is the roller cut out of the store's product photo — no pink boxes or
case, black and silver — on the page's pearl with the aqua glow and the logo's gold orbit. Scripts and the original photo
are in `scopes/serum-ghk-cu-scroll-landing/gift/` (`cutout.py`, then `make_gift.py`).

On 04/12/2026 the offer changed from `Jdgx8s` (R$ 119,90), which had stopped loading (empty cart, R$ 0,00), to
`ywhoEl` (R$ 279,90). Before switching offers, open `?offers=CODE-1` and `?offers=CODE-5` in the checkout: the API
refuses to load a cart larger than the product's stock, so the selector's maximum must fit in it.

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
