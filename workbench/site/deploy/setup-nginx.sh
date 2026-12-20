#!/usr/bin/env bash
# One-time Debian setup. Run with sudo after both names resolve to this host.
set -euo pipefail
domain=fable-mvp.fyi
root=/var/www/$domain
site=/etc/nginx/sites-available/$domain
enabled=/etc/nginx/sites-enabled/$domain
[[ $EUID == 0 && ${SUDO_USER:-} == eric ]] || { echo 'Run as eric using sudo.' >&2; exit 1; }
for name in "$domain" "www.$domain"; do
  [[ $(getent ahostsv4 "$name" | awk '{ print $1 }' | sort -u) == 68.183.63.41 ]] ||
    { echo "Check DNS for $name first." >&2; exit 1; }
done
nginx -t
if [[ -L $root || -L $site || ( -e $enabled && ! -L $enabled ) ]]; then
  echo 'Unexpected site path. Inspect before continuing.' >&2
  exit 1
fi
if [[ ! -d $root ]]; then
  install -d -m 0755 -o eric -g eric "$root"
fi
if [[ ! -e $site ]]; then
  cat > "$site" <<'NGINX'
# Fable MVP static Hugo site
server {
    listen 80;
    listen [::]:80;
    server_name fable-mvp.fyi www.fable-mvp.fyi;
    root /var/www/fable-mvp.fyi;
    index index.html;
    if ($host = www.fable-mvp.fyi) { return 301 https://fable-mvp.fyi$request_uri; }
    location / {
        try_files $uri $uri/ =404;
    }
    error_page 404 /404.html;
    location = /404.html { internal; }
}
NGINX
fi
grep -qx '# Fable MVP static Hugo site' "$site" || { echo "Unexpected existing config $site" >&2; exit 1; }
if [[ ! -L $enabled ]]; then
  ln -s "$site" "$enabled"
  if ! nginx -t; then
    unlink "$enabled"
    exit 1
  fi
fi
[[ $(readlink "$enabled") == "$site" ]]
nginx -t
systemctl reload nginx
if ! grep -q 'ssl_certificate ' "$site"; then
  certbot --nginx --non-interactive --redirect --keep-until-expiring \
    --cert-name "$domain" -d "$domain" -d "www.$domain"
fi
nginx -t
systemctl reload nginx
echo "Ready for static files in $root"
