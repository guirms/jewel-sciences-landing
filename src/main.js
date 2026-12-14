import Lenis from "lenis";
import "lenis/dist/lenis.css";
import "./style.css";
import landscapeManifest from "./film-manifest.json";
import portraitManifest from "./film-manifest-portrait.json";
import { Film } from "./film.js";
import { checkoutUrl, MAX_QUANTITY } from "./checkout.js";
import { showLiveOffer } from "./offer.js";

// Preço e nome vêm da Naxe: a chamada sai antes do filme, enquanto o véu de carregamento cobre a tela.
showLiveOffer();

const canvas = document.getElementById("film");
const veil = document.getElementById("veil");
const veilBar = document.getElementById("veil-bar");
const progress = document.getElementById("progress");
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
let veilGone = false;

// A cor do scrim, quase igual ao fundo da página e já no formato "r, g, b". Lida de novo em
// relayout(): o Safari roda o módulo sem esperar o CSS (WebKit 261655) e aí a variável ainda
// não existe — sem o fallback a faixa embaixo do quadro sairia preta.
const FALLBACK_SCRIM = "243, 245, 247";
function scrimColor() {
  return getComputedStyle(document.documentElement).getPropertyValue("--scrim").trim() || FALLBACK_SCRIM;
}

// Tela em pé (celular) usa o filme vertical; o resto, o horizontal — mesmo corte do layout de
// celular no CSS. A escolha é feita ao abrir: trocar ao girar o aparelho baixaria o outro filme
// inteiro de novo.
const portrait = matchMedia("(max-aspect-ratio: 85/100)").matches;
const manifest = portrait ? portraitManifest : landscapeManifest;

// No celular o texto fica no pé da tela e o frasco precisa ficar acima dele. No hero a subida
// cresce conforme a tela visível encolhe (Safari com as barras), até o conta-gotas encostar na
// barra de navegação. Frasco medido em f_0000 do filme vertical (fração da altura do quadro):
// topo do conta-gotas e base do vidro.
const BASE_LIFT = 0;
const PORTRAIT_BOTTLE = { top: 0.125, bottom: 0.52 };
const LIFT_GAP = 12;

const LANDSCAPE_FOCUS = [0.67, 0.69, 0.64, 0.68, 0.63, 0.63];
const PORTRAIT_FOCUS = [0.5, 0.5, 0.47, 0.6, 0.5, 0.57];
// "Como usar" e o cartão de compra são os blocos mais altos: ali o quadro sobe um pouco para a
// amostra e o rótulo do frasco não ficarem atrás do texto.
const PORTRAIT_LIFT = [BASE_LIFT, BASE_LIFT, BASE_LIFT, 0, 0.06, 0.05];

function heroLift() {
  const rect = canvas.getBoundingClientRect();
  const scale = Math.max(rect.width / manifest.width, rect.height / manifest.height);
  const drawn = manifest.height * scale;
  const y0 = (rect.height - drawn) / 2;
  const bottleTop = y0 + PORTRAIT_BOTTLE.top * drawn;
  const bottleBottom = y0 + PORTRAIT_BOTTLE.bottom * drawn;
  const navBottom = document.querySelector(".nav").getBoundingClientRect().bottom;
  // offsetTop é relativo ao .stage (sticky), que gruda no topo da tela enquanto a cena roda.
  const textTop = document.querySelector(".hero .col").offsetTop;
  const max = Math.max(BASE_LIFT, (bottleTop - navBottom - LIFT_GAP) / rect.height);
  const need = (bottleBottom - textTop + LIFT_GAP) / rect.height;
  return Math.min(max, Math.max(BASE_LIFT, need));
}

const film = new Film(canvas, manifest, {
  // Centro do produto em cada imagem-chave, medido nos quadros.
  focus: portrait ? PORTRAIT_FOCUS : LANDSCAPE_FOCUS,
  // No vertical, o quadro sobe nas cenas em que o frasco inteiro aparece (ver heroLift).
  lift: portrait ? PORTRAIT_LIFT : undefined,
  background: scrimColor(),
  onProgress: (loaded, total) => {
    if (!veilGone) veilBar.style.transform = `scaleX(${Math.min(1, loaded / Math.min(total, 90))})`;
  },
});
film.start();

// Cada elemento com data-key="k" chega à imagem-chave k do filme quando o topo dele encosta
// no topo da tela. Entre duas âncoras o quadro anda linear com o scroll: a altura de cada
// seção é o que dá o ritmo (seção mais alta = cena mais lenta).
let anchors = [];
function measureAnchors() {
  anchors = [...document.querySelectorAll("[data-key]")]
    .map((el) => ({
      scroll: el.getBoundingClientRect().top + window.scrollY,
      frame: manifest.keys[Number(el.dataset.key)],
    }))
    .sort((a, b) => a.scroll - b.scroll);
}

function frameAt(scroll) {
  if (!anchors.length) return 0;
  if (scroll <= anchors[0].scroll) return anchors[0].frame;
  for (let k = 0; k < anchors.length - 1; k++) {
    const a = anchors[k];
    const b = anchors[k + 1];
    if (scroll <= b.scroll) return a.frame + ((b.frame - a.frame) * (scroll - a.scroll)) / Math.max(1, b.scroll - a.scroll);
  }
  return anchors[anchors.length - 1].frame;
}

let scrollY = window.scrollY;
function onScroll(y) {
  scrollY = y;
  film.setTarget(frameAt(y));
  document.body.classList.toggle("scrolled", y > 24);
}

// Véu de carregamento: sai quando o esqueleto do filme chegou (ou depois de 10 s, para nunca
// prender o visitante).
function hideVeil() {
  if (veilGone) return;
  veilGone = true;
  veil.classList.add("gone");
  document.body.classList.add("ready");
}
setTimeout(hideVeil, 10000);

const lenis = reduced ? null : new Lenis({ lerp: 0.12, smoothWheel: true });
lenis?.on("scroll", ({ scroll }) => onScroll(scroll));
if (!lenis) window.addEventListener("scroll", () => onScroll(window.scrollY), { passive: true });

document.querySelectorAll('a[href^="#"]').forEach((a) => {
  a.addEventListener("click", (e) => {
    const target = document.querySelector(a.getAttribute("href"));
    if (!target) return;
    e.preventDefault();
    if (lenis) lenis.scrollTo(target, { duration: 1.6 });
    else target.scrollIntoView({ behavior: reduced ? "auto" : "smooth" });
  });
});

let last = performance.now();
function step(now) {
  const dt = now - last;
  last = now;
  lenis?.raf(now);
  film.tick(dt);
  progress.style.transform = `scaleX(${(film.cursor / Math.max(1, film.count - 1)).toFixed(4)})`;
  if (!veilGone && film.isSkeletonReady()) hideVeil();
}
function loop(now) {
  step(now);
  requestAnimationFrame(loop);
}

// Só em dev: permite inspecionar e avançar o loop à mão (aba em segundo plano congela o rAF).
if (import.meta.env.DEV) {
  // go(id) leva a página até uma seção e roda o loop até o filme chegar no quadro dela — é o
  // que se usa para conferir cada cena num painel de preview que não está visível.
  const go = async (id, extra = 0) => {
    const y = document.getElementById(id).getBoundingClientRect().top + window.scrollY + extra;
    if (lenis) lenis.scrollTo(y, { immediate: true, force: true });
    else window.scrollTo(0, y);
    onScroll(y);
    let t = performance.now();
    for (let i = 0; i < 460; i++) {
      t += 16;
      step(t);
      if (i % 40 === 0) await new Promise((resolve) => setTimeout(resolve, 60));
    }
    document.querySelectorAll(".reveal").forEach((el) => el.classList.add("in"));
    return { scroll: Math.round(window.scrollY), frame: Math.round(film.cursor), lift: film.lift };
  };
  window.__film = { film, lenis, frameAt, onScroll, step, go };
}

// Links de compra: os do topo levam 1 unidade; o do cartão segue o seletor de quantidade.
// O href já vem pronto no HTML (1 unidade) para funcionar mesmo sem JS.
const buyLink = document.getElementById("buy-link");
const qtyOutput = document.getElementById("qty");
let quantity = 1;

function refreshCheckoutLinks() {
  document.querySelectorAll("[data-checkout]").forEach((link) => {
    link.href = checkoutUrl(link === buyLink ? quantity : 1);
  });
  qtyOutput.textContent = String(quantity);
  document.querySelectorAll("[data-qty-step]").forEach((button) => {
    const step = Number(button.dataset.qtyStep);
    button.disabled = (step < 0 && quantity <= 1) || (step > 0 && quantity >= MAX_QUANTITY);
  });
}

document.querySelectorAll("[data-qty-step]").forEach((button) => {
  button.addEventListener("click", () => {
    quantity = Math.min(MAX_QUANTITY, Math.max(1, quantity + Number(button.dataset.qtyStep)));
    refreshCheckoutLinks();
  });
});
refreshCheckoutLinks();

const reveal = new IntersectionObserver(
  (entries) =>
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add("in");
        reveal.unobserve(entry.target);
      }
    }),
  // No celular o texto fica parado no pé da tela (o .stage é sticky): com a margem de baixo
  // negativa, um parágrafo curto nunca passava do limite e ficava invisível a cena inteira.
  { threshold: 0.15, rootMargin: portrait ? "0px" : "0px 0px -10% 0px" },
);
document.querySelectorAll(".reveal").forEach((el) => reveal.observe(el));

// Remede o canvas e as âncoras sempre que a caixa do canvas muda: ao girar o aparelho, ao
// redimensionar a janela e — no Safari — quando o CSS chega depois do script (o WebKit não
// espera a folha de estilo para rodar type="module", bug 261655). Sem isso, no iPhone o canvas
// ficava com a caixa padrão de 300×150 e o filme aparecia esticado na tela inteira.
function relayout() {
  film.background = scrimColor();
  if (portrait) film.lift = [heroLift(), ...PORTRAIT_LIFT.slice(1)];
  film.resize();
  measureAnchors();
  onScroll(scrollY);
}
new ResizeObserver(relayout).observe(canvas);

document.fonts?.ready.then(relayout);
window.addEventListener("load", relayout);
relayout();
film.cursor = film.target;
requestAnimationFrame(loop);
