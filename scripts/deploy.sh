#!/bin/sh
# Publica dist/ no S3 e invalida o CloudFront (https://jewelscosmetics.com.br). Usado pelo GitHub
# Actions (push na main) e serve para um deploy manual, com credenciais da conta da Naxe no ambiente:
#   S3_BUCKET=jewelscosmetics.com.br DISTRIBUTION_ID=E25ABOJU5MN274 sh scripts/deploy.sh
#
# Content-Type vai explícito por extensão: o CloudFront manda `X-Content-Type-Options: nosniff`
# (política SecurityHeaders), então um .webp/.woff2 adivinhado errado pelo CLI quebraria na tela.
set -eu

: "${S3_BUCKET:?defina S3_BUCKET}"
: "${DISTRIBUTION_ID:?defina DISTRIBUTION_ID}"

# No Git Bash do Windows, o "/*" da invalidação viraria um caminho do disco.
export MSYS_NO_PATHCONV=1

TYPES="
html:text/html; charset=utf-8
css:text/css; charset=utf-8
js:text/javascript; charset=utf-8
webp:image/webp
png:image/png
jpg:image/jpeg
svg:image/svg+xml
ico:image/x-icon
woff2:font/woff2
md:text/markdown; charset=utf-8
txt:text/plain; charset=utf-8
"

# Extensão nova no dist/ precisa entrar na lista acima; senão o arquivo nem subiria.
missing=$(find dist -type f | sed -n 's/.*\.\([^./]*\)$/\1/p' | sort -u | while read -r ext; do
  echo "$TYPES" | grep -q "^$ext:" || echo "$ext"
done)
[ -z "$missing" ] || { echo "extensões sem Content-Type no deploy.sh: $missing" >&2; exit 1; }
if find dist -type f ! -name '*.*' | grep -q .; then
  echo "arquivo sem extensão no dist/ (o deploy não saberia o Content-Type)" >&2
  exit 1
fi

# $1 = Cache-Control, $2 = extensões aceitas ("*" = todas menos html)
upload() {
  echo "$TYPES" | while IFS=: read -r ext type; do
    [ -n "$ext" ] || continue
    case "$2" in
      '*') [ "$ext" = html ] && continue ;;
      *) case " $2 " in *" $ext "*) ;; *) continue ;; esac ;;
    esac
    # O último filtro vence: o exclude de assets vem depois do include para tirar a pasta com hash.
    aws s3 sync dist "s3://$S3_BUCKET" --exclude '*' --include "*.$ext" --exclude 'assets/*' \
      --content-type "$type" --cache-control "$1" --only-show-errors
  done
}

# 1) JS/CSS do Vite (hash no nome): imutáveis. Sobem PRIMEIRO e sem apagar os antigos — quem está
#    com o HTML velho aberto ainda acha o que ele referencia.
echo "$TYPES" | while IFS=: read -r ext type; do
  [ -n "$ext" ] || continue
  aws s3 sync dist/assets "s3://$S3_BUCKET/assets" --exclude '*' --include "*.$ext" \
    --content-type "$type" --cache-control 'public, max-age=31536000, immutable' --only-show-errors
done

# 2) Quadros do filme, fontes, imagens e ícones: SEM hash no nome. Uma hora de cache no navegador
#    poupa ~900 requisições na volta do visitante; depois revalida (304). Quando o filme muda, quem
#    voltou dentro dessa hora pode ver quadros velhos e novos misturados — aceitável.
upload 'public, max-age=3600' '*'

# 3) HTML por ÚLTIMO e sem cache de navegador: é ele que aponta para os arquivos novos.
upload 'no-cache' 'html'

# 4) Limpeza: apaga do bucket o que saiu do dist/ (ex.: quadros a mais de um filme mais longo).
#    Os assets antigos ficam (acima). Só apaga — um sync aqui reenviaria sem Content-Type.
aws s3api list-objects-v2 --bucket "$S3_BUCKET" --query 'Contents[].Key' --output text | tr '\t' '\n' |
  while read -r key; do
    case "$key" in '' | None | assets/*) continue ;; esac
    [ -f "dist/$key" ] || aws s3 rm "s3://$S3_BUCKET/$key" --only-show-errors
  done

# 5) A invalidação limpa a borda do CloudFront; os headers acima governam o cache do navegador.
aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION_ID" --paths '/*' \
  --query 'Invalidation.Id' --output text
