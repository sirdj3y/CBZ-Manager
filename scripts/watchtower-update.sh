#!/bin/sh
# Déclenche Watchtower sur le NAS (réseau local) : il télécharge les nouvelles images
# :latest / :preprod et redémarre les conteneurs concernés. À lancer une fois l'image
# publiée par la CI (push sur main ou develop terminé et vert).
#
# Jeton : ~/.config/cbz-manager/watchtower-token (hors du dépôt), le même que
# WATCHTOWER_HTTP_API_TOKEN dans le projet Container Manager.
# Adresse : WATCHTOWER_URL, par défaut http://192.168.1.15:18080
set -eu

TOKEN_FILE="${WATCHTOWER_TOKEN_FILE:-$HOME/.config/cbz-manager/watchtower-token}"
URL="${WATCHTOWER_URL:-http://192.168.1.15:18080}"

if [ ! -r "$TOKEN_FILE" ]; then
  echo "Jeton introuvable : $TOKEN_FILE" >&2
  exit 1
fi

# L'appel attend la fin de la mise à jour (téléchargement compris) : délai large.
status=$(curl -s -o /dev/null -w '%{http_code}' --max-time 600 \
  -H "Authorization: Bearer $(cat "$TOKEN_FILE")" "$URL/v1/update")

case "$status" in
  200) echo "Watchtower : mise à jour effectuée." ;;
  401) echo "Watchtower : jeton refusé (vérifier WATCHTOWER_HTTP_API_TOKEN)." >&2; exit 1 ;;
  000) echo "Watchtower injoignable à $URL (réseau local ? port publié ?)." >&2; exit 1 ;;
  *)   echo "Watchtower : réponse HTTP $status." >&2; exit 1 ;;
esac
