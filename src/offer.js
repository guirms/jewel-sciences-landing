// Nome do produto e preço da oferta, lidos da Naxe quando a página abre.
//
// O preço ficava escrito no HTML e, quando o lojista mudava a oferta no painel, a landing
// seguia mostrando o valor antigo enquanto o checkout cobrava o novo. Agora a API da Naxe
// (rota pública GET Client/PublicOffer/{código}, só leitura, aberta a qualquer domínio) é a
// fonte. Enquanto a resposta não chega o preço aparece como um traço animado; se ela não vier,
// o preço some em vez de mostrar um número que pode estar errado (o botão continua levando ao
// checkout, que mostra o valor certo). O nome tem um texto de reserva no HTML porque muda raramente.
import { OFFER_CODE } from "./checkout.js";

const OFFER_API = "https://api-naxe-production-ed29da775ae2.herokuapp.com/Client/PublicOffer/";
const TIMEOUT_MS = 8000;
const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

async function fetchOffer() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(OFFER_API + encodeURIComponent(OFFER_CODE), { signal: controller.signal });
    if (!response.ok) throw new Error(`offer ${response.status}`);
    const { productName, price } = await response.json();
    if (typeof price !== "number" || !(price > 0)) throw new Error("offer without price");
    return { productName: typeof productName === "string" ? productName.trim() : "", price };
  } finally {
    clearTimeout(timer);
  }
}

// O estado vai em <html data-offer="loading|ready|unavailable">; o CSS mostra ou esconde o preço.
export function showLiveOffer() {
  const root = document.documentElement;
  root.dataset.offer = "loading";

  fetchOffer()
    .then(({ productName, price }) => {
      document.querySelectorAll("[data-offer-price]").forEach((el) => {
        el.textContent = brl.format(price);
      });
      if (productName) {
        document.querySelectorAll("[data-offer-name]").forEach((el) => {
          el.textContent = productName;
        });
      }
      root.dataset.offer = "ready";
    })
    .catch(() => {
      root.dataset.offer = "unavailable";
    });
}
