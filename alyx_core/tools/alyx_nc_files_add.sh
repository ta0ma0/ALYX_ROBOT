#!/bin/bash
# Запускать с sudo

# --------------------------
# Настройки
# --------------------------
ALYX_DIR="/home/alyx/alyx-core/data"   # исходные файлы ALYX
NEXTCLOUD_DIR="/var/lib/docker/volumes/alyx_staff_nc_files/_data/alyx/files/art_collections"  # путь Nextcloud
CONTAINER="nextcloud-app"
USER="alyx"
OWNER="33"           # www-data UID
GROUP="alyxdocker"   # группа, где есть alyx и www-data

# --------------------------
# Синхронизация с rsync
# --------------------------
rsync -av --delete \
      --chown=$OWNER:$GROUP \
      --chmod=Du=rwx,Dg=rwx,Do=rx,Fu=rw,Fg=rw,Fo=r \
      "$ALYX_DIR"/ "$NEXTCLOUD_DIR"/

# --------------------------
# Обновление индекса Nextcloud
# --------------------------
docker exec -u www-data "$CONTAINER" php occ files:scan "$USER"

echo "Sync completed."
