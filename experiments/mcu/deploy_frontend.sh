#!/bin/sh
# Copies what the testbed runs into ~/dhbs on one IoT-LAB site frontend: the serial capture, the radio
# driver and campaign (with the Python sender, delta_hbs.py), the signature files and the radio firmware.
# usage: IOTLAB_USER=login deploy_frontend.sh SITE        (e.g. grenoble, strasbourg)
# The signature files come from ../build_native.sh (LMS / HSS) and radio/dump_sigs.py (XMSS / XMSS^MT).
set -eu
A="$(cd "$(dirname "$0")" && pwd)"; SITE=$1
U=${IOTLAB_USER:?set IOTLAB_USER}; K=${IOTLAB_KEY:-$HOME/.ssh/id_ed25519}
O="-i $K -o IdentitiesOnly=yes -o BatchMode=yes"; H="$U@$SITE.iot-lab.info"
ssh $O "$H" "mkdir -p dhbs/fw dhbs/logs dhbs/radio/sigs dhbs/radio/out"
scp -q $O "$A/serial_capture.py" "$H:dhbs/"
scp -q $O "$A/radio/campaign.py" "$A/radio/radio_driver.py" "$A/radio/light.py" "$A/../delta_hbs.py" "$H:dhbs/radio/"
scp -q $O "$A"/radio/sigs/*.bin "$H:dhbs/radio/sigs/"
scp -q $O "$A"/out/radio/*.elf "$H:dhbs/radio/"
echo "deployed to $SITE"
